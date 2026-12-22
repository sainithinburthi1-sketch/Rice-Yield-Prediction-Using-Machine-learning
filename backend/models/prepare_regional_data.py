"""Re-create the district benchmark dataset from the pinned public upstream inputs."""
import csv
import io
from pathlib import Path
from urllib.request import urlopen
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://raw.githubusercontent.com/FLagbusted/punjab-rice-yield/2e4b50b034834d49757c808ccdb2c22ad467022f/data/raw/"
WCOLS = ["kharif_total_rain","kharif_mean_temp","kharif_mean_humidity","kharif_rain_days","kharif_total_heat_days"]


def records(name, skip=0):
    with urlopen(BASE + name, timeout=60) as response:
        text = response.read().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO("\n".join(text.splitlines()[skip:]))))


def key(district, year):
    return (" ".join(district.lower().split()), int(year))


def prepare():
    weather = {key(r["district"],r["year"]):r for r in records("punjab_rice_daily_features.csv")}
    groups = {}
    for row in records("ndvi_evi.csv"):
        if 6 <= int(row["month"]) <= 10 and row["NDVI"] and row["EVI"]:
            groups.setdefault(key(row["ADM2_NAME"], row["year"]), []).append(
                (float(row["NDVI"]), float(row["EVI"]), int(row["month"])))
    output = []
    for row in records("rice_apy.csv", skip=1):
        district, year = k = key(row["District"], row["Year"])
        v, w = groups.get(k), weather.get(k)
        try:
            target = float(row["Yield (Kg/ha)"])
            if not 0 < target <= 15000 or not w or not v or len(v)!=5 or len({x[2] for x in v})!=5:
                continue
            values = np.array(v)
            ws = [float(w[c]) for c in WCOLS]
            if not np.isfinite(values).all() or not np.isfinite(ws).all():
                continue
            nums = [target,*ws,values[:,0].mean(),values[:,0].max(),values[:,0].std(),values[:,1].mean()]
            output.append([district,year,*[round(float(x),6) for x in nums]])
        except (TypeError, ValueError):
            continue
    output.sort(key=lambda row:(row[1],row[0]))
    path = ROOT / "data/punjab_district_yield.csv"
    with path.open("w",encoding="utf-8",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["district","harvest_year","yield_kg_ha",*WCOLS,
                          "modis_ndvi_mean","modis_ndvi_max","modis_ndvi_std","modis_evi_mean"])
        writer.writerows(output)
    print(f"Wrote {len(output)} records")


if __name__ == "__main__":
    prepare()
