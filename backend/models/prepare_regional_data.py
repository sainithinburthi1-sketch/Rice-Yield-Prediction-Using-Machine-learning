"""Extract Telangana rice yields from the pinned India Agriculture Crop Production archive."""

from pathlib import Path
import csv, hashlib, sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILE = "telangana_district_yield.csv"


def prepare(archive):
    with ZipFile(archive) as z:
        raw = z.read("India Agriculture Crop Production.csv")
    if (
        hashlib.sha256(raw).hexdigest()
        != "437dc5892007c29b29aacea843729e53c8e84904a8ada7116e83ec92a83e4e11"
    ):
        raise ValueError("Unexpected source version")
    records = {}
    for r in csv.DictReader(raw.decode().splitlines()):
        if (
            r["State"] != "Telangana"
            or r["Crop"] != "Rice"
            or r["Season"] not in ("Kharif", "Rabi")
        ):
            continue
        if r["District"] in ("DADRA AND NAGAR HAVELI", "DAMAN"):
            continue
        if r["Area Units"] != "Hectare" or r["Production Units"] != "Tonnes":
            continue
        area = float(r["Area"] or 0)
        if area < 100:
            continue
        value = 1000 * float(r["Production"] or 0) / area
        key = (r["District"].title(), r["Season"], int(r["Year"][:4]))
        if not 0 < value <= 12000:
            continue
        if key in records:
            raise ValueError("Duplicate observation")
        records[key] = round(value, 3)
    for folder in (ROOT / "data", ROOT.parent / "docs"):
        with open(folder / FILE, "w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(
                ["district", "season", "start_year", "yield_kg_ha", "state"]
            )
            for key, value in sorted(records.items()):
                writer.writerow([*key, value, "Telangana"])


if __name__ == "__main__":
    prepare(sys.argv[1])
