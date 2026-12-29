"""
Rice Yield Forecasting API
FastAPI backend serving predictions from satellite data, weather, and soil features.

Run: uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""
import os
import sys
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime, date
from typing import Literal
import json
from pathlib import Path
import asyncio
import time
import re
from collections import deque
from threading import Lock

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from utils.geometry import validate_field
from utils.field_records import in_state
from services import roorkee
from services.harvest import router as harvest_router
from services.provider_http import stats

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan: startup / shutdown
# ---------------------------------------------------------------------------

async def _retry_earth_engine():
    """Retry startup authentication periodically; never block the health endpoint."""
    from services import gee_service
    while gee_service.GEE_AVAILABLE and not gee_service.GEE_ACTIVE:
        await asyncio.sleep(60)
        await asyncio.to_thread(gee_service.retry_gee_authentication)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load or train the model when the server starts."""
    logger.info("Starting Rice Yield Forecasting API...")
    try:
        from services.prediction_service import initialize_model
        initialize_model()
    except Exception as e:
        logger.error(f"Model init failed at startup: {e}")
    retry_task = asyncio.create_task(_retry_earth_engine())
    try:
        yield
    finally:
        retry_task.cancel()
        with suppress(asyncio.CancelledError):
            await retry_task
        logger.info("API shutting down.")


app = FastAPI(
    title="Rice Yield Forecasting API",
    description="Retrospective rice yield estimation prototype with explicit data provenance.",
    version="3.4.0",
    lifespan=lifespan,
)

# Allow React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Bound public observed-data traffic per worker to protect Earth Engine and provider quotas.
_observed_calls = deque()
_observed_lock = Lock()

def allow_observed_request():
    limit = max(1, int(os.getenv("OBSERVED_REQUESTS_PER_MINUTE", "4")))
    now = time.monotonic()
    with _observed_lock:
        while _observed_calls and now - _observed_calls[0] >= 60:
            _observed_calls.popleft()
        if len(_observed_calls) >= limit:
            return False
        _observed_calls.append(now)
        return True

# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class PredictionRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90, description="Latitude of the field")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude of the field")
    start_date: str = Field(..., description="Growing season start date (YYYY-MM-DD)")
    end_date: str = Field(..., description="Growing season end date (YYYY-MM-DD)")

    mode: Literal["demo", "observed"] = "demo"
    field: list[tuple[float, float]] | None = None
    rice_confirmed: bool = False

    class Config:
        json_schema_extra = {
            "example": {
                "latitude": 30.73,
                "longitude": 76.78,
                "start_date": "2024-06-01",
                "end_date": "2024-10-31",
            }
        }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def validate_dates(start, end, mode="observed"):
    try:
        sd, ed = date.fromisoformat(start), date.fromisoformat(end)
        if not 30 <= (ed - sd).days <= 240:
            raise ValueError("Season must be 30–240 days")
        if mode == "observed" and (sd < date(2017, 3, 28) or ed >= date.today()):
            raise ValueError("Observed mode requires a completed historical Sentinel-2 season")
        return sd, ed
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/", tags=["System"])
async def api_index():
    return {"service": "RiceSense Yield API", "health": "/health", "documentation": "/docs",
            "portal": "https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/"}


app.include_router(harvest_router)


@app.get("/health", tags=["System"])
async def health_check():
    from services.prediction_service import model_status, field_ready
    from fastapi.responses import JSONResponse
    metadata = model_status()
    from services import gee_service
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    release = commit[:12] if re.fullmatch(r"[0-9a-fA-F]{40}", commit) else None
    return JSONResponse(status_code=200 if metadata else 503, content={
        "status": "ok" if metadata else "model_unavailable",
        "version": app.version,
        "roorkee_satellite": {"endpoint":"/satellite/roorkee","scope":roorkee.MODEL["scope"],"fields":15,"research_only":True},
        "measured_models": ["district", "30", "60", "90","roorkee_satellite"] + (["satellite_field"] if field_ready(metadata) else []),
        "satellite_field_ready":field_ready(metadata),
        "provider_http": stats,
        "deployment_commit": release,
        "training_source": metadata["training_source"] if metadata else None,
        "earth_engine_authenticated": gee_service.GEE_ACTIVE,
        "earth_engine_status": gee_service.GEE_AUTH_STATUS,
        "earth_engine_auth_stage": gee_service.GEE_AUTH_STAGE,
        "earth_engine_credential_source": gee_service.GEE_CREDENTIAL_SOURCE,
        "earth_engine_error_type": gee_service.GEE_AUTH_ERROR_TYPE,
        "observed_provider_note": "Earth Engine authentication is not proof that every upstream data request will succeed.",
    })


@app.post("/predict", tags=["Prediction"])
async def predict_yield(request: PredictionRequest):
    from services.gee_service import fetch_vegetation_indices, _simulate_vegetation_indices
    from services.weather_service import fetch_weather_data, _simulate_weather
    from services.soil_service import fetch_soil_data, _simulate_soil_data
    from services.prediction_service import predict_yield as run_prediction, model_status
    lat, lon = request.latitude, request.longitude
    start, end = request.start_date, request.end_date
    sd, ed = validate_dates(start, end, request.mode)
    try:
        field = validate_field(request.field, lat, lon)
        if field:
            lat = sum(point[1] for point in field) / len(field)
            lon = sum(point[0] for point in field) / len(field)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not model_status():
        raise HTTPException(status_code=503, detail="Model is not ready. Check backend logs.")
    if request.mode == "observed":
        if not field or not request.rice_confirmed:
            raise HTTPException(status_code=400, detail="Draw a field boundary and confirm it is a rice field.")
        if not allow_observed_request():
            raise HTTPException(status_code=429, detail="Observed-data request quota reached. Please try again in one minute.")
        try:
            vegetation, weather, soil = await asyncio.wait_for(asyncio.gather(
                asyncio.to_thread(fetch_vegetation_indices, lat, lon, start, end, field),
                fetch_weather_data(lat, lon, start, end),
                fetch_soil_data(lat, lon)), timeout=75)
        except TimeoutError as exc:
            raise HTTPException(status_code=504, detail="Data providers timed out. Try again later.") from exc
        if vegetation.get("source") != "GEE" or weather.get("source") != "open-meteo" or soil.get("source") != "soilgrids":
            raise HTTPException(status_code=503, detail="One or more observed data providers are unavailable: " + ", ".join(key for key, actual, expected in (("satellite", vegetation.get("source"), "GEE"), ("weather", weather.get("source"), "open-meteo"), ("soil", soil.get("source"), "soilgrids")) if actual != expected) + ". No simulated values were used.")
        probability = vegetation.get("crop_probability")
        if probability is None or not 0 <= probability <= 1:
            raise HTTPException(status_code=422, detail="Insufficient satellite land-cover evidence to screen this field.")
        if probability < 0.35:
            raise HTTPException(status_code=422, detail="Low estimated cropland probability. Verify the boundary and season.")
        if len(weather.get("daily", {}).get("precipitation_sum", [])) != (ed-sd).days + 1:
            raise HTTPException(status_code=422, detail="Incomplete historical weather coverage.")
    else:
        vegetation = _simulate_vegetation_indices(lat, lon, start, end)
        weather = _simulate_weather(lat, lon, start, end)
        soil = _simulate_soil_data(lat, lon)
    try:
        result = await asyncio.to_thread(run_prediction, vegetation, weather, soil, lat, lon, request.mode, request.mode=="observed" and in_state(field))
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid or incomplete input data: " + str(exc)) from exc
    except RuntimeError as exc:
        logger.exception("Prediction failed")
        raise HTTPException(status_code=503, detail="Prediction model unavailable.") from exc
    if request.mode == "observed":
        signal = vegetation.get("paddy_signal","insufficient evidence")
        result["warnings"].append(f"Sentinel-1/2 paddy screen: {signal}. Experimental only. Verify crop on site.")
    result.update(ndvi_time_series=vegetation.get("time_series", []),
                  location={"latitude": lat, "longitude": lon},
                  season={"start": start, "end": end},
                  field=field, cropland_probability=vegetation.get("crop_probability"),
                  soil_provider=soil.get("provider", soil.get("source")))
    return result


@app.get("/vegetation", tags=["Data"])
async def get_vegetation_data(
    lat: float = Query(..., ge=-90, le=90, description="Latitude"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude"),
    start_date: str = Query(..., description="Start date YYYY-MM-DD"),
    end_date: str = Query(..., description="End date YYYY-MM-DD"),
):
    """Fetch vegetation index time series (NDVI, EVI, LSWI) from GEE."""
    validate_dates(start_date, end_date)
    from services.gee_service import fetch_vegetation_indices

    data = await asyncio.get_event_loop().run_in_executor(
        None, fetch_vegetation_indices, lat, lon, start_date, end_date
    )
    return data


@app.get("/weather", tags=["Data"])
async def get_weather_data(
    lat: float = Query(..., ge=-90, le=90, description="Latitude"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude"),
    start_date: str = Query(..., description="Start date YYYY-MM-DD"),
    end_date: str = Query(..., description="End date YYYY-MM-DD"),
):
    """Fetch historical weather data from Open-Meteo."""
    validate_dates(start_date, end_date)
    from services.weather_service import fetch_weather_data, get_weather_summary
    raw = await fetch_weather_data(lat, lon, start_date, end_date)
    return get_weather_summary(raw)


@app.get("/soil", tags=["Data"])
async def get_soil_data(
    lat: float = Query(..., ge=-90, le=90, description="Latitude"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude"),
):
    """Fetch soil properties from SoilGrids."""
    from services.soil_service import fetch_soil_data, get_soil_description
    data = await fetch_soil_data(lat, lon)
    data["texture_class"] = get_soil_description(data)
    return data


@app.get("/ndvi-tile", tags=["Visualization"])
async def get_ndvi_tile(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    start_date: str = Query(...),
    end_date: str = Query(...),
):
    """Get GEE NDVI tile URL for map overlay visualization."""
    from services.gee_service import get_ndvi_tile_url
    validate_dates(start_date, end_date)
    url = await asyncio.to_thread(get_ndvi_tile_url, lat, lon, start_date, end_date)
    if url:
        return {"tile_url": url, "source": "GEE"}
    return {"tile_url": None, "source": "unavailable", "message": "GEE not authenticated"}


@app.get("/research/benchmark", tags=["Reference"])
async def regional_benchmark():
    """Published district-level evaluation, separate from individual-field estimates."""
    return json.loads((Path(__file__).parent / "data/regional_metrics.json").read_text(encoding="utf-8"))


@app.get("/example-locations", tags=["Reference"])
async def get_example_locations():
    """Return example Indian rice-growing locations for demo."""
    return {
        "locations": [
            {"name": "Telangana (Karimnagar)", "lat": 18.44, "lon": 79.13, "avg_yield_q_acre": 13.6},
            {"name": "West Bengal (Hooghly)", "lat": 22.90, "lon": 88.39, "avg_yield_q_acre": 28.0},
            {"name": "Andhra Pradesh (Krishna)", "lat": 16.57, "lon": 80.36, "avg_yield_q_acre": 32.0},
            {"name": "Odisha (Cuttack)", "lat": 20.46, "lon": 85.88, "avg_yield_q_acre": 16.0},
            {"name": "Tamil Nadu (Thanjavur)", "lat": 10.79, "lon": 79.14, "avg_yield_q_acre": 36.0},
            {"name": "Haryana (Karnal)", "lat": 29.69, "lon": 76.98, "avg_yield_q_acre": 38.0},
            {"name": "Bihar (Patna)", "lat": 25.59, "lon": 85.13, "avg_yield_q_acre": 20.0},
            {"name": "Uttar Pradesh (Varanasi)", "lat": 25.32, "lon": 82.97, "avg_yield_q_acre": 24.0},
        ]
    }


@app.post("/satellite/roorkee",tags=["Measured yield"])
async def roorkee_yield(request: roorkee.SatelliteInput):
    """Kharif 2024 only. Supply nine dated field NDVIs or one confirmed rice polygon."""
    if (request.observations is None)==(request.field is None):
        raise HTTPException(422,"Supply either a field polygon or dated observations.")
    data=request.observations
    if request.field is not None:
        if not request.rice_confirmed:
            raise HTTPException(422,"Confirm that this polygon grew rice in Kharif 2024.")
        try:
            field=roorkee.check_polygon(request.field)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        if not allow_observed_request():
            raise HTTPException(429,"Observation quota reached. Retry in one minute.")
        try:
            data=await asyncio.wait_for(asyncio.to_thread(roorkee.satellite_series,field),timeout=70)
        except Exception as exc:
            raise HTTPException(503,"Satellite imagery unavailable. No substitute data used.") from exc
    try:
        return {**roorkee.predict(data),"input_source":"Earth Engine" if request.field else "supplied NDVI"}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
