"""
Google Earth Engine Service
Fetches Sentinel-2 satellite imagery and computes vegetation indices
(NDVI, EVI, LSWI) for a given location and date range.

Falls back to realistic simulated data if GEE is not authenticated.
"""
import os
import math
import random
import logging
import json
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)

# Try to import GEE — gracefully degrade if not installed/authenticated
try:
    import ee
    GEE_AVAILABLE = True
except ImportError:
    GEE_AVAILABLE = False
    logger.warning("earthengine-api not installed. Running in simulation mode.")


GEE_AUTH_STATUS = "not_initialized"
GEE_AUTH_STAGE = "not_initialized"
GEE_CREDENTIAL_SOURCE = "unknown"
GEE_AUTH_ERROR_TYPE = None
_AUTH_LOCK = threading.Lock()



def _decode_service_account(raw, project):
    """Validate the full key document; never echo its contents."""
    info = json.loads(raw.strip().lstrip("\ufeff"))
    if not isinstance(info, dict) or info.get("type") != "service_account" or not all(
        isinstance(info.get(name), str) and info[name].strip()
        for name in ("project_id", "client_email", "private_key", "token_uri")
    ):
        raise ValueError("Incomplete service account JSON")
    # A user may accidentally supply their project number instead of project ID.
    # When omitted or numeric, use the actual ID embedded in the dedicated key.
    configured = (project or "").strip()
    return info, info["project_id"] if not configured or configured.isdecimal() else configured


# Render makes service-specific secret files available here at runtime.
RENDER_SERVICE_ACCOUNT_FILE = "/etc/secrets/service-account.json"


def _load_service_account_document():
    """Read a private key from the configured file, Render secret file, or env."""
    key_path = os.getenv("GEE_SERVICE_ACCOUNT_KEY")
    if not key_path and os.path.isfile(RENDER_SERVICE_ACCOUNT_FILE):
        key_path = RENDER_SERVICE_ACCOUNT_FILE
    project = os.getenv("GEE_PROJECT")
    if key_path:
        # File precedence lets operators migrate away from invalid pasted JSON.
        with open(key_path, encoding="utf-8-sig") as key_file:
            return _decode_service_account(key_file.read(), project)
    key_json = os.getenv("GEE_SERVICE_ACCOUNT_JSON")
    return _decode_service_account(key_json, project) if key_json else (None, project)


def _classify_auth_failure(exc, stage):
    """Expose only fixed diagnostic codes; never return Google error text or key data."""
    # Google errors can carry identifiers or raw request context. Inspect them
    # locally, then map recognizable conditions to non-sensitive fixed codes.
    message = str(exc).lower()
    kind = type(exc).__name__.lower()
    if stage == "load":
        if isinstance(exc, (json.JSONDecodeError, UnicodeError)):
            return "invalid_service_account_json"
        if isinstance(exc, OSError):
            return "credential_file_unreadable"
        if isinstance(exc, ValueError):
            return "invalid_service_account_document"
    if stage == "credential":
        return "invalid_service_account_key"
    if any(term in message for term in ("serviceusage.services.use", "service_usage_consumer", "user_project_denied", "service usage consumer")):
        return "service_usage_permission_missing"
    if any(term in message for term in ("not registered", "register your project", "not been registered", "registration required", "not enabled for earth engine")):
        return "earth_engine_project_not_registered"
    if any(term in message for term in ("service_disabled", "api has not been used", "api is disabled", "api has been disabled", "enable the earth engine api")):
        return "earth_engine_api_disabled"
    if any(term in message for term in ("invalid_grant", "invalid jwt", "invalid signature", "account not found", "account has been disabled", "invalid credentials")) or "refresherror" in kind:
        return "service_account_token_rejected"
    if any(term in message for term in ("project not found", "invalid project", "project does not exist", "unknown project", "invalid consumer")):
        return "cloud_project_invalid"
    if any(term in message for term in ("permission_denied", "permission denied", "does not have permission", "not authorized", "forbidden", "403")):
        return "earth_engine_permission_denied"
    if any(term in message for term in ("timed out", "timeout", "connection", "temporarily unavailable")) or "transporterror" in kind:
        return "earth_engine_connection_failed"
    return "authentication_failed"

def initialize_gee() -> bool:
    """Initialize using a server-side secret, a key file or managed default credentials."""
    global GEE_AUTH_STATUS, GEE_AUTH_STAGE, GEE_AUTH_ERROR_TYPE, GEE_CREDENTIAL_SOURCE
    GEE_AUTH_STAGE = "library"
    GEE_AUTH_ERROR_TYPE = None
    if not GEE_AVAILABLE:
        GEE_AUTH_STATUS = "earth_engine_library_unavailable"
        return False
    stage = "load"
    GEE_CREDENTIAL_SOURCE = ("file" if os.getenv("GEE_SERVICE_ACCOUNT_KEY") or os.path.isfile(RENDER_SERVICE_ACCOUNT_FILE)
                             else "environment" if os.getenv("GEE_SERVICE_ACCOUNT_JSON") else "default_credentials")
    try:
        info, project = _load_service_account_document()
        stage = "credential"
        if info:
            from google.oauth2 import service_account
            credentials = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/earthengine",
                              "https://www.googleapis.com/auth/cloud-platform"])
            stage = "initialize"
            ee.Initialize(credentials, project=project)
        else:
            stage = "initialize"
            ee.Initialize(project=project or None)
        # Deadline configuration is optional and should not misreport valid authentication.
        try:
            if hasattr(ee.data, "setDeadline"):
                ee.data.setDeadline(65000)
        except Exception:
            logger.warning("Earth Engine initialized, but optional deadline configuration failed.")
        GEE_AUTH_STATUS = "authenticated"
        GEE_AUTH_STAGE = "complete"
        logger.info("Google Earth Engine initialized successfully.")
        return True
    except Exception as exc:
        GEE_AUTH_STATUS = _classify_auth_failure(exc, stage)
        GEE_AUTH_STAGE = stage
        # Fixed class names only: never publish exception messages or credential values.
        known = {"EEException", "HttpError", "RefreshError", "DefaultCredentialsError",
                 "TransportError", "ValueError", "TypeError", "AttributeError", "ImportError",
                 "ModuleNotFoundError", "JSONDecodeError", "FileNotFoundError", "PermissionError",
                 "TimeoutError", "ConnectionError", "RuntimeError", "UnicodeDecodeError"}
        GEE_AUTH_ERROR_TYPE = type(exc).__name__ if type(exc).__name__ in known else "other"
        # Avoid logging credential material or full upstream error messages.
        logger.warning("GEE initialization failed (%s, %s). Observed mode unavailable.",
                       type(exc).__name__, GEE_AUTH_STATUS)
        return False


# Try GEE initialization at module load
GEE_ACTIVE = initialize_gee()


def retry_gee_authentication() -> bool:
    """Recover from startup/permission failures without restarting the server."""
    global GEE_ACTIVE
    if GEE_ACTIVE or not GEE_AVAILABLE:
        return GEE_ACTIVE
    if not _AUTH_LOCK.acquire(blocking=False):
        return GEE_ACTIVE
    try:
        if not GEE_ACTIVE:
            GEE_ACTIVE = initialize_gee()
        return GEE_ACTIVE
    finally:
        _AUTH_LOCK.release()


# ---------------------------------------------------------------------------
# Vegetation Index Computation via GEE
# ---------------------------------------------------------------------------

def _get_sentinel2_collection(lat: float, lon: float, start_date: str, end_date: str, field=None):
    """Return a cloud-filtered Sentinel-2 Surface Reflectance collection."""
    point = ee.Geometry.Point([lon, lat])
    region = ee.Geometry.Polygon([field]) if field else point.buffer(100)

    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterDate(start_date, ee.Date(end_date).advance(1, "day"))
        .filterBounds(region)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30))
    )
    return collection, region


def _add_indices(image):
    """Add NDVI, EVI, and LSWI bands to a Sentinel-2 image."""
    # SCL: vegetation, bare soil, water and unclassified pixels; exclude
    # clouds, cloud shadows, snow, saturated pixels and missing data.
    scl = image.select("SCL")
    mask = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6)).Or(scl.eq(7))
    reflectance = image.select(["B8", "B4", "B2", "B11"]).multiply(0.0001).updateMask(mask)
    nir = reflectance.select("B8")
    red = reflectance.select("B4")
    blue = reflectance.select("B2")
    swir = reflectance.select("B11")

    ndvi = nir.subtract(red).divide(nir.add(red)).rename("NDVI")
    evi = (
        nir.subtract(red)
        .multiply(2.5)
        .divide(nir.add(red.multiply(6)).subtract(blue.multiply(7.5)).add(1))
        .rename("EVI")
    )
    lswi = nir.subtract(swir).divide(nir.add(swir)).rename("LSWI")

    return image.addBands([ndvi, evi, lswi])


def fetch_vegetation_indices_gee(
    lat: float, lon: float, start_date: str, end_date: str, field=None
) -> Dict[str, Any]:
    """Fetch real vegetation index time series from Google Earth Engine."""
    try:
        collection, region = _get_sentinel2_collection(lat, lon, start_date, end_date, field)
        with_indices = collection.map(_add_indices)

        def extract_values(image):
            date = image.date().format("YYYY-MM-dd")
            stats = image.select(["NDVI", "EVI", "LSWI"]).reduceRegion(
                reducer=ee.Reducer.mean(),
                geometry=region,
                scale=20,
                maxPixels=1e6,
            )
            return ee.Feature(None, {
                "date": date,
                "ndvi": stats.get("NDVI"),
                "evi": stats.get("EVI"),
                "lswi": stats.get("LSWI"),
            })

        feature_collection = ee.FeatureCollection(with_indices.toList(with_indices.size()).map(lambda item: extract_values(ee.Image(item))))
        result = feature_collection.getInfo()

        time_series = []
        for feat in result.get("features", []):
            props = feat.get("properties", {})
            if all(props.get(key) is not None and math.isfinite(props[key])
                   for key in ("ndvi", "evi", "lswi")):
                time_series.append({key: props[key] for key in ("date", "ndvi", "evi", "lswi")})

        time_series.sort(key=lambda x: x.get("date", ""))
        if len({row["date"] for row in time_series}) < 3:
            raise ValueError("Fewer than three usable satellite observation dates")
        crop_check = None
        if field:
            dynamic_world = (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
                             .filterBounds(region)
                             .filterDate(start_date, ee.Date(end_date).advance(1, "day")))
            if dynamic_world.size().getInfo() > 0:
                # General cropland evidence, NOT rice-species classification.
                crop_check = dynamic_world.select("crops").mean().reduceRegion(
                    reducer=ee.Reducer.mean(), geometry=region, scale=20, maxPixels=1e6
                ).get("crops").getInfo()
        change = radar_change(region,start_date,end_date) if field else None
        return {"source": "GEE", "time_series": time_series,
                "paddy_signal": paddy_signal(time_series,change),
                "crop_probability": crop_check, "geometry": "field_polygon" if field else "100m_buffer"}

    except Exception as e:
        logger.error(f"GEE vegetation fetch error: {e}")
        return _simulate_vegetation_indices(lat, lon, start_date, end_date)


def get_ndvi_tile_url(lat: float, lon: float, start_date: str, end_date: str) -> Optional[str]:
    """Get a GEE tile URL for NDVI visualization on the map."""
    if not GEE_ACTIVE:
        return None
    try:
        collection, region = _get_sentinel2_collection(lat, lon, start_date, end_date)
        ndvi_image = (
            collection.map(_add_indices)
            .select("NDVI")
            .mean()
            .clip(region)
        )
        vis_params = {
            "min": -0.1,
            "max": 0.9,
            "palette": ["#d73027", "#fee08b", "#1a9850"],
        }
        map_id = ndvi_image.getMapId(vis_params)
        return map_id.get("tile_fetcher").url_format
    except Exception as e:
        logger.error(f"GEE tile URL error: {e}")
        return None


# ---------------------------------------------------------------------------
# Simulation Fallback
# ---------------------------------------------------------------------------

def _simulate_vegetation_indices(
    lat: float, lon: float, start_date: str, end_date: str
) -> Dict[str, Any]:
    """
    Generate realistic synthetic NDVI/EVI/LSWI time series following
    a typical rice growing-season phenology curve (transplant → heading → harvest).
    """
    rng = random.Random(int(abs(lat * 100) + abs(lon * 100)))

    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")
    total_days = (end - start).days

    # Sentinel-2 revisit ~5 days
    dates = []
    current = start
    while current <= end:
        dates.append(current)
        current += timedelta(days=5)

    time_series = []
    for d in dates:
        day = (d - start).days
        t = day / max(total_days, 1)

        # Bell-shaped NDVI phenology: peaks at ~60% of season (heading stage)
        ndvi_base = 0.7 * math.sin(math.pi * t) + 0.15
        ndvi = max(0.05, min(0.95, ndvi_base + rng.gauss(0, 0.03)))
        evi = max(0.02, ndvi * 0.82 + rng.gauss(0, 0.02))
        lswi = max(-0.2, ndvi * 0.55 - 0.05 + rng.gauss(0, 0.02))

        time_series.append({
            "date": d.strftime("%Y-%m-%d"),
            "ndvi": round(ndvi, 4),
            "evi": round(evi, 4),
            "lswi": round(lswi, 4),
        })

    return {"source": "simulated", "time_series": time_series}


def fetch_vegetation_indices(
    lat: float, lon: float, start_date: str, end_date: str, field=None
) -> Dict[str, Any]:
    """Main entry point: uses GEE if available, else simulation."""
    if GEE_ACTIVE:
        return fetch_vegetation_indices_gee(lat, lon, start_date, end_date, field)
    return _simulate_vegetation_indices(lat, lon, start_date, end_date)


def paddy_signal(series, vh_change):
    """Exploratory flood-to-growth signal. Never a species label."""
    if vh_change is None or not math.isfinite(vh_change) or len(series)<4:
        return 'insufficient evidence'
    first = series[:max(1,len(series)//3)]
    later = series[len(series)//2:]
    wet = any(r['lswi'] >= r['evi'] - .05 for r in first)
    rise = max(r['ndvi'] for r in later)-min(r['ndvi'] for r in first)
    return 'compatible with flooded paddy' if wet and rise>=.2 and vh_change>=3 else 'inconclusive'


def radar_change(region, start, end):
    """Median ascending VH change from first to middle third, one relative orbit."""
    try:
        begin = ee.Date(start)
        length = ee.Date(end).advance(1,'day').difference(begin,'day').divide(3)
        middle = begin.advance(length,'day')
        stop = middle.advance(length,'day')
        images = (ee.ImageCollection('COPERNICUS/S1_GRD').filterBounds(region)
                  .filterDate(begin,stop).filter(ee.Filter.eq('instrumentMode','IW'))
                  .filter(ee.Filter.eq('orbitProperties_pass','ASCENDING'))
                  .filter(ee.Filter.listContains('transmitterReceiverPolarisation','VH')))
        orbit = images.sort('system:time_start').first().get('relativeOrbitNumber_start')
        vh = images.filter(ee.Filter.eq('relativeOrbitNumber_start',orbit)).select('VH')
        delta = vh.filterDate(middle,stop).median().subtract(vh.filterDate(begin,middle).median())
        return delta.reduceRegion(reducer=ee.Reducer.mean(),geometry=region,scale=20,maxPixels=1000000).get('VH').getInfo()
    except Exception as exc:
        logger.info('Optional radar unavailable (%s)',type(exc).__name__)
        return None
