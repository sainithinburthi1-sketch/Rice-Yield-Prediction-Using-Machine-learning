"""
Prediction Service
Assembles all features and runs inference with the trained MLPRegressor model.
Returns estimates with training provenance and calibrated interval where applicable.
"""
import os
import logging
import numpy as np
from typing import Dict, Any, List
from utils.field_records import PROVENANCE

logger = logging.getLogger(__name__)

# One versioned pipeline + evaluation metadata.
_bundle = None


def initialize_model():
    global _bundle
    from models.train_model import load_or_train_model
    _bundle = load_or_train_model()


def model_status():
    return _bundle["metadata"] if _bundle is not None else None


def field_ready(metadata):
    return bool(metadata and metadata.get("training_source")==PROVENANCE)


def predict_yield(vegetation_data, weather_data, soil_data, lat, lon, mode="demo",eligible=False):
    from services.soil_service import get_soil_description
    from utils.feature_engineering import (
        compute_vegetation_stats, aggregate_weather, normalize_soil, assemble_feature_vector
    )
    if _bundle is None:
        raise RuntimeError("Prediction model is not ready")
    sources = {"vegetation": vegetation_data.get("source", "unknown"),
               "weather": weather_data.get("source", "unknown"),
               "soil": soil_data.get("source", "unknown")}
    if mode == "observed" and sources != {"vegetation": "GEE", "weather": "open-meteo", "soil": "soilgrids"}:
        unavailable = [key for key, expected in
                       {"vegetation": "GEE", "weather": "open-meteo", "soil": "soilgrids"}.items()
                       if sources[key] != expected]
        raise ValueError("Observed inputs unavailable: " + ", ".join(unavailable))

    series = vegetation_data.get("time_series", [])
    veg = compute_vegetation_stats(*[[row[key] for row in series] for key in ("ndvi", "evi", "lswi")])
    weather = aggregate_weather(weather_data)
    soil = normalize_soil(soil_data)
    features = assemble_feature_vector(veg, weather, soil)
    metadata = _bundle["metadata"]
    if mode=="observed" and (not eligible or not field_ready(metadata)):
        reason="No measured Telangana field model is deployed." if not field_ready(metadata) else "Field outside the Telangana reference boundary."
        return dict(mode=mode,field_yield_available=False,yield_quintals_per_acre=None,
            yield_kg_per_hectare=None,confidence_interval=None,yield_category=None,recommendations=[],
            interval_label="Unavailable",warnings=[reason+" Only environmental observations are shown."],
            model_metadata={"training_source":"none","model_applied":False},
            data_sources=sources,vegetation_stats=veg,weather_summary={**_format_weather_summary(weather),"source":sources["weather"]},
            soil_summary={**soil,"source":sources["soil"],"texture_class":get_soil_description(soil)})
    raw = float(_bundle["pipeline"].predict(features.reshape(1, -1))[0])
    if not np.isfinite(raw):
        raise RuntimeError("Model returned an invalid value")
    prediction = round(max(0, raw), 1)
    # A synthetic calibration set is not evidence of real-world interval coverage.
    # Show interval only for estimates matching the calibration data type.
    same_domain = (mode == "demo" and metadata["training_source"] == "synthetic") or (
        mode == "observed" and field_ready(metadata))
    radius = metadata["interval"]["radius_q_acre"]
    interval = {"low": round(max(0, prediction - radius), 1),
                "high": round(prediction + radius, 1)} if same_domain else None
    warnings = ["Retrospective location estimate; not a validated individual-field forecast. Calibration does not guarantee coverage in a different region or input distribution."]
    if metadata["training_source"] == "synthetic":
        warnings.append("Model trained on generated data. Real-world accuracy has not been established.")
    else:
        warnings.append("User-supplied harvest data; evaluation applies only to its held-out records.")
    if mode == "demo":
        warnings.append("All inputs are simulated. Do not use this result for farming decisions.")
    if interval is None:
        warnings.append("No calibrated interval for this combination of model and input data.")
    return {
        "field_yield_available": mode=="observed",
        "yield_quintals_per_acre": prediction,
        "confidence_interval": interval,
        "interval_label": ("90% nominal synthetic residual range" if metadata["training_source"] == "synthetic" else "90% nominal calibrated prediction range") if interval else "Not available",
        "yield_kg_per_hectare": round(prediction * 247.105, 0),
        "vegetation_stats": {k: round(v, 4) for k, v in veg.items()},
        "weather_summary": {**_format_weather_summary(weather), "source": sources["weather"]},
        "soil_summary": {**soil, "source": sources["soil"], "texture_class": get_soil_description(soil)},
        "data_sources": sources,
        "mode": mode,
        "model_metadata": metadata,
        "warnings": warnings,
        "yield_category": _categorize_yield(prediction),
        # Rule-based agricultural advice is not validated and may be harmful with demo inputs.
        "recommendations": [],
    }


def _categorize_yield(yield_q: float) -> Dict[str, str]:
    if yield_q < 15:
        return {"label": "Low", "color": "#ef4444", "description": "Illustrative low yield band"}
    elif yield_q < 25:
        return {"label": "Below Average", "color": "#f97316", "description": "Moderate improvements possible"}
    elif yield_q < 35:
        return {"label": "Average", "color": "#eab308", "description": "Illustrative yield band"}
    elif yield_q < 42:
        return {"label": "Good", "color": "#22c55e", "description": "Illustrative higher yield band"}
    else:
        return {"label": "Excellent", "color": "#10b981", "description": "Illustrative high yield band"}


def _format_weather_summary(weather_agg: Dict) -> Dict:
    return {
        "avg_temperature_c": round(weather_agg.get("temp_mean", 28.0), 1),
        "total_rainfall_mm": round(weather_agg.get("precip_total", 800.0), 1),
        "rainy_days": int(weather_agg.get("precip_days", 60)),
        "avg_humidity_pct": round(weather_agg.get("humidity_mean", 72.0), 1),
        "solar_radiation_mj_m2_day": round(weather_agg.get("solar_rad_mean", 18.5), 1),
    }
