"""Join actual field harvest CSV records to observed environmental features.

Input format is described in FIELD_DATA.md.
No failed or simulated record is used. Output records use the serving feature schema.
"""

import argparse
import asyncio
import csv
import json
from pathlib import Path


from utils.feature_engineering import (
    ALL_FEATURES,
    compute_vegetation_stats,
    aggregate_weather,
    normalize_soil,
)
from utils.field_records import validate_record, usable_series, PROVENANCE
from services.gee_service import fetch_vegetation_indices
from services.weather_service import fetch_weather_data
from services.soil_service import fetch_soil_data


async def build(input_path, output_path):
    accepted, rejected = [], []
    seen = set()
    with open(input_path, newline="", encoding="utf-8-sig") as handle:
        for number, row in enumerate(csv.DictReader(handle), 2):
            try:
                field, start, end, yield_kg_ha = validate_record(row)
                harvest_year = end.year
                identities = [
                    (row["field_id"].strip(), start, end),
                    (tuple(sorted(map(tuple, field))), start, end),
                ]
                if any(k in seen for k in identities):
                    raise ValueError("Duplicate field-season")
                lat = sum(v[1] for v in field) / len(field)
                lon = sum(v[0] for v in field) / len(field)
                veg, weather, soil = await asyncio.wait_for(
                    asyncio.gather(
                        asyncio.to_thread(
                            fetch_vegetation_indices,
                            lat,
                            lon,
                            str(start),
                            str(end),
                            field,
                        ),
                        fetch_weather_data(lat, lon, str(start), str(end)),
                        fetch_soil_data(lat, lon),
                    ),
                    timeout=75,
                )
                if [veg.get("source"), weather.get("source"), soil.get("source")] != [
                    "GEE",
                    "open-meteo",
                    "soilgrids",
                ]:
                    raise ValueError("Missing observed data")
                if (
                    len(weather.get("daily", {}).get("precipitation_sum", []))
                    != (end - start).days + 1
                ):
                    raise ValueError("Incomplete weather dates")
                usable_series(veg)
                series = veg["time_series"]
                vs = compute_vegetation_stats(
                    *[[r[k] for r in series] for k in ("ndvi", "evi", "lswi")]
                )
                accepted.append(
                    {
                        **vs,
                        **aggregate_weather(weather),
                        **normalize_soil(soil),
                        "provenance": PROVENANCE,
                        "harvest_year": harvest_year,
                        "yield_quintals_per_acre": yield_kg_ha / 247.105,
                    }
                )
                seen.update(identities)
            except Exception as exc:
                rejected.append({"row": number, "reason": str(exc)})
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=ALL_FEATURES
            + ["provenance", "harvest_year", "yield_quintals_per_acre"],
        )
        writer.writeheader()
        writer.writerows(accepted)
    output_path.with_suffix(".rejects.json").write_text(
        json.dumps(rejected, indent=2), encoding="utf-8"
    )
    print(f"Accepted {len(accepted)} measured records; rejected {len(rejected)}.")
    if not accepted:
        raise SystemExit("No usable measured records; no model can be trained.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    asyncio.run(build(args.input, args.output))
