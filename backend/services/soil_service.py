"""
Soil Service
Fetches soil property data from the SoilGrids REST API (ISRIC World Soil Information).
Returns clay, sand, silt, organic carbon, pH, and bulk density for a given location.
"""
import logging
import asyncio
import math
from typing import Dict, Any, Optional
import httpx

logger = logging.getLogger(__name__)

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"


async def fetch_soil_data(lat: float, lon: float) -> Dict[str, Any]:
    """
    Fetch soil properties from SoilGrids API at 0–30 cm depth.
    Falls back to simulated values if API is unavailable.
    """
    # ISRIC's REST API is currently paused; read its equivalent, official
    # SoilGrids250m v2.0 assets through the authenticated Earth Engine client.
    from services import gee_service
    if gee_service.GEE_ACTIVE:
        try:
            return await asyncio.to_thread(_fetch_soilgrids_gee, lat, lon)
        except Exception as exc:
            logger.warning("SoilGrids Earth Engine fetch failed (%s). Trying REST.", type(exc).__name__)
    properties = ["clay", "sand", "silt", "soc", "phh2o", "bdod"]
    params = {
        "lon": lon,
        "lat": lat,
        "property": properties,
        "depth": ["0-5cm", "5-15cm", "15-30cm"],
        "value": "mean",
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(SOILGRIDS_URL, params=params)
            response.raise_for_status()
            data = response.json()
            return _parse_soilgrids_response(data)
    except Exception as e:
        logger.warning(f"SoilGrids API error: {e}. Using simulated soil data.")
        return _simulate_soil_data(lat, lon)


# https://docs.isric.org/globaldata/soilgrids/access_on_gee.html
_GEE_DEPTHS = ("0-5cm", "5-15cm", "15-30cm")
_GEE_PROPERTIES = {"clay": 10, "sand": 10, "silt": 10,
                   "soc": 10, "phh2o": 10, "bdod": 100}


def _parse_soilgrids_gee_values(raw):
    """Use the same validated unit and depth conversion as the REST response."""
    layers = []
    for prop, factor in _GEE_PROPERTIES.items():
        layers.append({"name": prop, "unit_measure": {"d_factor": factor},
                       "depths": [{"label": depth, "values": {"mean": raw.get(f"{prop}_{depth}")}}
                                  for depth in _GEE_DEPTHS]})
    return {**_parse_soilgrids_response({"properties": {"layers": layers}}),
            "provider": "earth-engine-soilgrids250m-v2"}


def _fetch_soilgrids_gee(lat, lon):
    from services.gee_service import ee
    stack = None
    for prop in _GEE_PROPERTIES:
        image = ee.Image(f"projects/soilgrids-isric/{prop}_mean")
        # Select by documented depth rather than relying on band order.
        image = image.select([f".*{depth}.*" for depth in _GEE_DEPTHS],
                             [f"{prop}_{depth}" for depth in _GEE_DEPTHS])
        stack = image if stack is None else stack.addBands(image)
    values = stack.reduceRegion(reducer=ee.Reducer.first(),
                                geometry=ee.Geometry.Point([lon, lat]),
                                scale=250, maxPixels=1000).getInfo()
    return _parse_soilgrids_gee_values(values)


def _parse_soilgrids_response(data: Dict[str, Any]) -> Dict[str, Any]:
    """Parse the SoilGrids API response into a flat dict with physical units."""
    # SoilGrids standard layers: thickness-weighted 0–30 cm average.
    # https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html
    weights = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15}
    names = {"clay": "clay", "sand": "sand", "silt": "silt",
             "soc": "organic_carbon", "phh2o": "ph", "bdod": "bulk_density"}
    factors = {"clay": 10, "sand": 10, "silt": 10, "soc": 10,
               "phh2o": 10, "bdod": 100}
    result = {"source": "soilgrids"}
    layers = data.get("properties", {}).get("layers", [])
    for layer in layers:
        name = layer.get("name")
        if name not in names:
            continue
        factor = float(layer.get("unit_measure", {}).get("d_factor", factors[name]))
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError(f"Invalid conversion factor for {name}")
        values = {}
        for depth in layer.get("depths", []):
            label = depth.get("label")
            raw = depth.get("values", {}).get("mean")
            if label in weights and raw is not None and math.isfinite(float(raw)):
                values[label] = float(raw) / factor
        if set(values) != set(weights):
            raise ValueError(f"Incomplete 0–30 cm soil layer: {name}")
        value = sum(values[key] * weight for key, weight in weights.items()) / 30
        # SOC after d_factor is g/kg; the training feature is mass percent.
        if name == "soc":
            value /= 10
        result[names[name]] = round(value, 3)
    missing = set(names.values()) - set(result)
    if missing:
        raise ValueError("Missing SoilGrids properties: " + ", ".join(sorted(missing)))
    return result


def _simulate_soil_data(lat: float, lon: float) -> Dict[str, Any]:
    """
    Generate location-aware synthetic soil data.
    Broadly realistic for Indian agricultural regions.
    """
    import random
    rng = random.Random(int(abs(lat * 77) + abs(lon * 33)))

    # Indo-Gangetic Plain → heavier clay, alluvial
    # Deccan → red soils, lower OC
    # Coastal → sandy, acidic
    is_gangetic = 20 < lat < 32 and 72 < lon < 92
    is_coastal = lon > 79 and lat < 18

    clay = rng.gauss(35 if is_gangetic else 22, 5)
    sand = rng.gauss(25 if is_gangetic else 45, 7)
    silt = 100 - clay - sand
    oc = rng.gauss(1.4 if is_gangetic else 0.9, 0.3)
    ph = rng.gauss(6.5 if not is_coastal else 5.8, 0.4)
    bd = rng.gauss(1.30 if is_gangetic else 1.45, 0.1)

    return {
        "source": "simulated",
        "clay": round(max(5, min(70, clay)), 1),
        "sand": round(max(5, min(80, sand)), 1),
        "silt": round(max(5, min(60, silt)), 1),
        "organic_carbon": round(max(0.1, min(5.0, oc)), 2),
        "ph": round(max(4.0, min(9.0, ph)), 2),
        "bulk_density": round(max(0.8, min(1.9, bd)), 2),
    }


def get_soil_description(soil_data: Dict[str, Any]) -> str:
    """Return a human-readable soil texture classification."""
    clay = soil_data.get("clay", 28)
    sand = soil_data.get("sand", 42)
    silt = soil_data.get("silt", 30)

    if clay > 40:
        return "Clay"
    elif clay > 27 and silt > 28:
        return "Clay Loam"
    elif sand > 70:
        return "Sandy"
    elif silt > 50:
        return "Silty Loam"
    else:
        return "Loam"
