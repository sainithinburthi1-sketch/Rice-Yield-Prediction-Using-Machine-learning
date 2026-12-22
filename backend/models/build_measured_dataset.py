"""Join actual field harvest CSV records to observed environmental features.

Input CSV: latitude, longitude, start_date, end_date, harvest_year,
yield_kg_ha, field_geojson (JSON array of [longitude, latitude] vertices).
No failed or simulated record is used. Output records use the serving feature schema.
"""
import argparse
import asyncio
import csv
import json
import math
from pathlib import Path
from datetime import date

from utils.feature_engineering import ALL_FEATURES, compute_vegetation_stats, aggregate_weather, normalize_soil
from utils.geometry import validate_field
from services.gee_service import fetch_vegetation_indices
from services.weather_service import fetch_weather_data
from services.soil_service import fetch_soil_data


async def build(input_path, output_path):
    accepted, rejected = [], []
    with open(input_path, newline="", encoding="utf-8-sig") as handle:
        for number, row in enumerate(csv.DictReader(handle), 2):
            try:
                lat, lon = float(row["latitude"]), float(row["longitude"])
                field = validate_field(json.loads(row["field_geojson"]), lat, lon)
                if not field:
                    raise ValueError("Field polygon required")
                lat = sum(v[1] for v in field)/len(field)
                lon = sum(v[0] for v in field)/len(field)
                start, end = date.fromisoformat(row["start_date"]), date.fromisoformat(row["end_date"])
                if not 30 <= (end-start).days <= 240 or end >= date.today():
                    raise ValueError("Invalid completed growing season")
                if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
                    raise ValueError("Invalid coordinates")
                harvest_year = int(row["harvest_year"])
                if harvest_year != end.year:
                    raise ValueError("Harvest year must equal growing season end year")
                yield_kg_ha = float(row["yield_kg_ha"])
                if not math.isfinite(yield_kg_ha) or yield_kg_ha < 0:
                    raise ValueError("Invalid measured yield")
                veg, weather, soil = await asyncio.wait_for(asyncio.gather(
                    asyncio.to_thread(fetch_vegetation_indices, lat, lon, str(start), str(end), field),
                    fetch_weather_data(lat, lon, str(start), str(end)), fetch_soil_data(lat, lon)), timeout=75)
                if [veg.get("source"), weather.get("source"), soil.get("source")] != ["GEE","open-meteo","soilgrids"]:
                    raise ValueError("Missing observed data")
                if len(weather.get("daily", {}).get("precipitation_sum", [])) != (end-start).days+1:
                    raise ValueError("Incomplete weather dates")
                series = veg["time_series"]
                vs = compute_vegetation_stats(*[[r[k] for r in series] for k in ("ndvi","evi","lswi")])
                accepted.append({**vs, **aggregate_weather(weather), **normalize_soil(soil),
                                 "harvest_year": harvest_year,
                                 "yield_quintals_per_acre": yield_kg_ha / 247.105})
            except Exception as exc:
                rejected.append({"row": number, "reason": str(exc)})
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=ALL_FEATURES + ["harvest_year", "yield_quintals_per_acre"])
        writer.writeheader()
        writer.writerows(accepted)
    output_path.with_suffix(".rejects.json").write_text(json.dumps(rejected, indent=2), encoding="utf-8")
    print(f"Accepted {len(accepted)} measured records; rejected {len(rejected)}.")
    if not accepted:
        raise SystemExit("No usable measured records; no model can be trained.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    asyncio.run(build(args.input, args.output))
