"""Small, single-season Uttarakhand satellite study, separate from the Telangana pipeline."""

import json
import math
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from utils.geometry import validate_field

MODEL = json.loads(
    (Path(__file__).resolve().parents[1] / "data/roorkee.json").read_text()
)


class SatelliteInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    region: Literal["Roorkee"]
    season: Literal["Kharif 2024"]
    observations: dict[str, float] | None = Field(None, max_length=9)
    field: list[tuple[float, float]] | None = Field(None, min_length=3, max_length=100)
    rice_confirmed: StrictBool = False


def check_polygon(field):
    if not all(77.90 <= lon <= 77.94 and 29.94 <= lat <= 30.00 for lon, lat in field):
        raise ValueError("This study covers only the Roorkee research area.")
    return validate_field(field, field[0][1], field[0][0])


def predict(observations):
    if set(observations) != set(MODEL["dates"]):
        raise ValueError(
            "All nine study dates are required. Missing values cannot be filled."
        )
    raw = [observations[d] for d in MODEL["dates"]]
    if not all(math.isfinite(x) and -1 <= x <= 1 for x in raw):
        raise ValueError("NDVI must be finite and between -1 and 1.")
    smooth = [sum(a * b for a, b in zip(row, raw)) for row in MODEL["smoothing"]]
    mean = sum(smooth) / len(smooth)
    features = [
        mean,
        max(smooth),
        math.sqrt(sum((v - mean) ** 2 for v in smooth) / len(smooth)),
    ]
    if any(
        x < lo - 1e-8 or x > hi + 1e-8
        for x, lo, hi in zip(features, MODEL["low"], MODEL["high"])
    ):
        raise ValueError(
            "NDVI summary outside the observed study range. No extrapolation."
        )
    prediction = MODEL["base"] + sum(
        w * (x - m) for x, m, w in zip(features, MODEL["means"], MODEL["weights"])
    )
    return dict(
        scope=MODEL["scope"],
        research_only=True,
        training_source=MODEL["source"],
        fields=MODEL["fields"],
        yield_kg_ha=prediction,
        features=dict(zip(MODEL["features"], features)),
        observations=observations,
        field_cv=MODEL["field_cv"],
        village_cv=MODEL["village_cv"],
        warning="Single-season research estimate with high error. No validation outside these villages.",
    )


def satellite_series(field):
    """Exact date, masked Sentinel-2 values only. Never use a synthetic replacement."""
    from services import gee_service as gee

    if not gee.GEE_ACTIVE:
        raise RuntimeError("Earth Engine unavailable")
    ee = gee.ee
    region = ee.Geometry.Polygon([field])
    days = MODEL["dates"]
    images = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(region)
        .filter(
            ee.Filter.Or(
                *[ee.Filter.date(d, ee.Date(d).advance(1, "day")) for d in days]
            )
        )
    )

    def summarize(obj):
        image = ee.Image(obj)
        value = (
            gee._add_indices(image)
            .select("NDVI")
            .reduceRegion(
                reducer=ee.Reducer.mean(), geometry=region, scale=10, maxPixels=100000
            )
            .get("NDVI")
        )
        return ee.Feature(
            None, {"date": image.date().format("YYYY-MM-dd"), "ndvi": value}
        )

    result = ee.FeatureCollection(images.toList(100).map(summarize)).getInfo()
    groups = {d: [] for d in days}
    for item in result["features"]:
        props = item["properties"]
        if props.get("ndvi") is not None:
            groups[props["date"]].append(props["ndvi"])
    return {day: sum(values) / len(values) for day, values in groups.items() if values}
