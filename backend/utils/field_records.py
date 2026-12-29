"""Preflight checks only. Human review of harvest source documents is still necessary."""

import json
from datetime import date
from pathlib import Path
import math
from utils.geometry import validate_field

RINGS = json.loads(
    (Path(__file__).resolve().parents[1] / "data/telangana.geojson").read_text()
)["geometry"]["coordinates"]
PROVENANCE = "telangana_rice_field_v1"


def inside(x, y, ring):
    hit = False
    for (a, b), (c, d) in zip(ring, ring[1:]):
        if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
            hit = not hit
    return hit


def in_state(field):
    return bool(field) and all(
        inside(x, y, RINGS[0]) and not any(inside(x, y, r) for r in RINGS[1:])
        for x, y in field
    )


def validate_record(row):
    if (
        row["state"].strip().lower() != "telangana"
        or row["crop"].strip().lower() != "rice"
    ):
        raise ValueError("Require Telangana rice")
    if (
        row["measurement"] not in ("crop_cut", "weighed_harvest")
        or not row["source_ref"].strip()
        or not row["field_id"].strip()
    ):
        raise ValueError("Require a measured harvest, field ID and source reference")
    shape = json.loads(row["field_geojson"])
    if isinstance(shape, dict):
        if shape.get("type") != "Polygon" or len(shape["coordinates"]) != 1:
            raise ValueError("One field polygon without holes required")
        shape = shape["coordinates"][0]
    lat, lon = float(row["latitude"]), float(row["longitude"])
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise ValueError("Invalid coordinates")
    field = validate_field(shape, lat, lon)
    if not in_state(field):
        raise ValueError("Outside Telangana reference boundary")
    start, end = (
        date.fromisoformat(row["start_date"]),
        date.fromisoformat(row["end_date"]),
    )
    if (
        not 30 <= (end - start).days <= 240
        or start < date(2017, 3, 28)
        or end >= date.today()
        or end.year != int(row["harvest_year"])
    ):
        raise ValueError("Invalid observed season or harvest year")
    target = float(row["yield_kg_ha"])
    if not math.isfinite(target) or target < 0:
        raise ValueError("Invalid measured yield")
    return field, start, end, target


def usable_series(veg):
    probability = veg.get("crop_probability")
    dates = {item["date"] for item in veg["time_series"]}
    if probability is None or not 0.35 <= probability <= 1 or len(dates) < 3:
        raise ValueError("Insufficient cropland or satellite evidence")
