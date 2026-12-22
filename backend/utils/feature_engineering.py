"""Shared training/inference feature schema; reject missing or non-finite inputs."""
import numpy as np

VEGETATION_FEATURES = ["ndvi_mean", "ndvi_max", "ndvi_std", "evi_mean", "lswi_mean"]
WEATHER_FEATURES = ["temp_mean", "temp_max", "temp_min", "precip_total", "precip_days",
                    "humidity_mean", "solar_rad_mean"]
SOIL_FEATURES = ["clay", "sand", "silt", "organic_carbon", "ph", "bulk_density"]
ALL_FEATURES = VEGETATION_FEATURES + WEATHER_FEATURES + SOIL_FEATURES


def numeric_series(values, name):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or not len(arr) or not np.isfinite(arr).all():
        raise ValueError(f"Missing or invalid values for {name}")
    return arr


def compute_vegetation_stats(ndvi_series, evi_series, lswi_series):
    ndvi = numeric_series(ndvi_series, "NDVI")
    evi = numeric_series(evi_series, "EVI")
    lswi = numeric_series(lswi_series, "LSWI")
    return {"ndvi_mean": float(ndvi.mean()), "ndvi_max": float(ndvi.max()),
            "ndvi_std": float(ndvi.std()), "evi_mean": float(evi.mean()),
            "lswi_mean": float(lswi.mean())}


def aggregate_weather(weather_data):
    hourly, daily = weather_data.get("hourly", {}), weather_data.get("daily", {})
    temp = numeric_series(hourly.get("temperature_2m", []), "temperature")
    humidity = numeric_series(hourly.get("relative_humidity_2m", []), "humidity")
    solar = numeric_series(hourly.get("shortwave_radiation", []), "solar radiation")
    precip = numeric_series(daily.get("precipitation_sum", []), "rainfall")
    tmax = numeric_series(daily.get("temperature_2m_max", []), "daily max temperature")
    tmin = numeric_series(daily.get("temperature_2m_min", []), "daily min temperature")
    if len(temp) != len(humidity) or len(temp) != len(solar) or len(temp) != 24 * len(precip):
        raise ValueError("Incomplete hourly weather observations")
    if len(tmax) != len(precip) or len(tmin) != len(precip):
        raise ValueError("Incomplete daily weather observations")
    if (precip < 0).any() or (solar < 0).any() or (humidity < 0).any() or (humidity > 100).any():
        raise ValueError("Invalid physical weather values")
    return {"temp_mean": float(temp.mean()), "temp_max": float(tmax.mean()),
            "temp_min": float(tmin.mean()), "precip_total": float(precip.sum()),
            "precip_days": int((precip > 1).sum()), "humidity_mean": float(humidity.mean()),
            # Hourly mean W/m² × 0.0864 = mean daily MJ/m².
            "solar_rad_mean": float(solar.mean() * 0.0864)}


def normalize_soil(soil_data):
    result = {key: float(soil_data[key]) for key in SOIL_FEATURES}
    if not all(np.isfinite(value) for value in result.values()):
        raise ValueError("Invalid soil data")
    if not all(0 <= result[key] <= 100 for key in ("clay", "sand", "silt", "organic_carbon")):
        raise ValueError("Invalid soil mass percentages")
    if not 0 < result["ph"] <= 14 or not 0 < result["bulk_density"] <= 3:
        raise ValueError("Invalid soil pH or bulk density")
    return result


def assemble_feature_vector(vegetation_stats, weather_aggregated, soil_normalized):
    features = {**vegetation_stats, **weather_aggregated, **soil_normalized}
    return numeric_series([features[key] for key in ALL_FEATURES], "model features").astype(np.float32)


def scale_features(feature_vec, scaler):
    return scaler.transform(np.asarray(feature_vec).reshape(1, -1)).flatten()
