"""Kharif 2024 Roorkee Sentinel-2 pilot. No simulated data or location exports."""

import csv
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from scipy.signal import savgol_filter
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import LeaveOneGroupOut, LeaveOneOut
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "rice_field_survey_kharif2024.csv": "81556d23afc88da66bb429a0b70923df03e626e62e8caa0b78cf48906c233e55",
    "rice_field_features.csv": "d68f28224ec28b689280f5ec38e40d1b623e66383887b811c1384079d5b2c5c4",
    "rice_ndvi_timeseries.csv": "3abbe90eeab78deb63de6e303747c81fb48b7c16496c4fe5b4dc0e087faf0c25",
}
DATES = [
    "2024-" + x
    for x in (
        "06-12",
        "06-17",
        "08-31",
        "09-20",
        "10-05",
        "10-10",
        "10-15",
        "10-20",
        "10-25",
    )
]
NAMES = ["NDVI_mean", "NDVI_max", "NDVI_std"]


def features(values):
    smooth = savgol_filter(values, 7, 3, axis=-1)
    return np.stack([smooth.mean(-1), smooth.max(-1), smooth.std(-1)], axis=-1)


def prepare(folder):
    def load(name):
        file = Path(folder) / name
        if hashlib.sha256(file.read_bytes()).hexdigest() != FILES[name]:
            raise ValueError("Unexpected source version: " + name)
        with file.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    survey, fields, series = [load(name) for name in FILES]
    lookup = {r["Field ID No."]: r for r in survey}
    if (
        len(lookup) != 17
        or len(fields) != 15
        or len({r["Field Id"] for r in fields}) != 15
    ):
        raise ValueError("Unexpected survey IDs")
    rows = []
    for field, seq in zip(fields, series, strict=True):
        record = lookup[field["Field Id"]]
        mass = float(record["Crop yield in Kilogram"])
        area = float(record["Field Area in Bigha"]) * 632.41
        target = mass * 10000 / area
        if (
            record["Harvest    Status"].strip() != "Done"
            or record["Survey Status"].strip() != "Done"
            or mass != float(field["prod_kg"])
            or abs(target - 1000 * float(field["yield_declared_tha"])) > 1e-6
        ):
            raise ValueError("Unmatched harvest")
        values = [float(seq[d]) for d in DATES]
        # The time series file has no IDs. Verify ordering against the published summaries.
        if not np.allclose(
            features(np.array(values)),
            [float(field[k]) for k in NAMES],
            rtol=0,
            atol=1e-8,
        ):
            raise ValueError("NDVI series does not match published field features")
        rows.append((record["Village Name "].strip(), values, target))
    return rows


def fit(x, y):
    scale = StandardScaler().fit(x)
    ridge = Ridge(alpha=10).fit(scale.transform(x), y)
    return dict(
        base=float(ridge.intercept_),
        means=scale.mean_.tolist(),
        weights=(ridge.coef_ / scale.scale_).tolist(),
    )


def evaluate(x, y, splits):
    pred = np.empty(len(y))
    ref = np.empty(len(y))
    for train, test in splits:
        m = fit(x[train], y[train])
        pred[test] = m["base"] + (x[test] - m["means"]) @ m["weights"]
        ref[test] = y[train].mean()
    return pred, dict(
        mae=round(mean_absolute_error(y, pred), 2),
        baseline_mae=round(mean_absolute_error(y, ref), 2),
        rmse=round(mean_squared_error(y, pred) ** 0.5, 2),
        r2=round(r2_score(y, pred), 4),
    )


def train(folder):
    rows = prepare(folder)
    village, series, y = map(np.asarray, zip(*rows))
    x = features(series)
    field, field_scores = evaluate(x, y, LeaveOneOut().split(x))
    group, group_scores = evaluate(x, y, LeaveOneGroupOut().split(x, y, village))
    model = dict(
        **fit(x, y),
        dates=DATES,
        features=NAMES,
        low=x.min(0).tolist(),
        high=x.max(0).tolist(),
        fields=len(rows),
        villages=len(set(village)),
        field_cv=field_scores,
        village_cv=group_scores,
        source="https://doi.org/10.6084/m9.figshare.33158120.v1",
        scope="Roorkee area, Uttarakhand · Kharif 2024",
        smoothing=savgol_filter(np.eye(9), 7, 3, axis=0).tolist(),
    )
    for dest in [ROOT / "data", ROOT.parent / "docs"]:
        (dest / "roorkee.json").write_text(
            json.dumps(model, indent=2, ensure_ascii=False) + "\n"
        )
    # Publish only NDVI and rounded validation results, without IDs, exact coordinates or farmer names.
    order = np.random.default_rng(42).permutation(len(rows))
    examples = [
        dict(
            ndvi=series[i].tolist(),
            actual=round(y[i]),
            field=round(field[i]),
            village=round(group[i]),
        )
        for i in order
    ]
    (ROOT.parent / "docs/roorkee-examples.json").write_text(
        json.dumps(examples, indent=2) + "\n"
    )
    print(field_scores, group_scores)


if __name__ == "__main__":
    train(sys.argv[1])
