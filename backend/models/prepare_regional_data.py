"""Extract the attributed UPAg snapshot from India Data Portal, without filling any gaps."""

import csv, hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = "telangana_district_yield.csv"
HASH = "1318e848ef00bfb7e268930145a779054b8b4b5ea2f9bb2765c538fd5152cf6c"


def prepare(path):
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != HASH:
        raise ValueError(
            "Source changed. Review coverage, units and splits before updating."
        )
    records = {}
    for r in csv.DictReader(content.decode("utf-8-sig").splitlines()):
        if r["state_name"] != "Telangana" or r["crop_name"] != "Rice":
            continue
        year = int(r["year"][:4])
        key = (r["district_name"], r["season"], year)
        area, prod, target = map(float, [r["area"], r["production"], r["yield"]])
        if (
            r["state_code"] != "36"
            or r["season"] not in ("Kharif", "Rabi")
            or key in records
            or not 2013 <= year <= 2024
            or not 0 < target <= 12000
            or not area > 0
            or not abs(target - prod * 1000 / area) <= 2
        ):
            raise ValueError(key)
        records[key] = (int(target), "Telangana", r["district_code"], area, prod)
    if len(records) != 622:
        raise ValueError(len(records))
    for folder in (ROOT / "data", ROOT.parent / "docs"):
        with (folder / FILE).open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(
                [
                    "district",
                    "season",
                    "start_year",
                    "yield_kg_ha",
                    "state",
                    "district_code",
                    "area_ha",
                    "production_t",
                ]
            )
            for key, value in sorted(records.items()):
                writer.writerow([*key, *value])


if __name__ == "__main__":
    prepare(sys.argv[1])
