"""Train portable measured-yield models. See HARVEST.md for provenance."""

import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from collections import defaultdict
from zipfile import ZipFile

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
STATES = [
    "Telangana",
    "Andhra Pradesh",
    "Tamil Nadu",
    "Karnataka",
    "Odisha",
    "West Bengal",
    "Punjab",
]


def districts(archive):
    data = defaultdict(dict)
    with ZipFile(archive) as z:
        raw = z.read("India Agriculture Crop Production.csv")
    if (
        hashlib.sha256(raw).hexdigest()
        != "437dc5892007c29b29aacea843729e53c8e84904a8ada7116e83ec92a83e4e11"
    ):
        raise ValueError("Unexpected source version")
    for r in csv.DictReader(raw.decode().splitlines()):
        state = r["State"]
        if (
            state not in STATES
            or r["Crop"] != "Rice"
            or r["Season"] != ("Winter" if state == "West Bengal" else "Kharif")
        ):
            continue
        if r["Area Units"] != "Hectare" or r["Production Units"] != "Tonnes":
            continue
        year = int(r["Year"][:4])
        area = float(r["Area"] or 0)
        if year > 2019 or area < 100:
            continue
        value = 1000 * float(r["Production"] or 0) / area
        if 0 < value <= 12000:
            key = state + " / " + r["District"].title()
            if year in data[key]:
                raise ValueError("duplicate district-year")
            data[key][year] = value
    return data


def lags(data):
    return [
        (y, k, *[d[y - i] for i in (3, 2, 1)], d[y])
        for k, d in sorted(data.items())
        for y in sorted(d)
        if all(y - i in d for i in (3, 2, 1))
    ]


def trials(folder):
    from openpyxl import load_workbook

    units = {"q/ha": 100, "t/ha": 1000, "kg/ha": 1, "g/m**2": 10}
    for path in sorted(Path(folder).glob("Data/*/*.xlsx")):
        book = load_workbook(path, read_only=True, data_only=True)
        rows = [r for r in book.worksheets[0].values if any(r)]
        book.close()
        heights = {}
        targets = {}
        for i, label in enumerate(rows[0]):
            var, _, treatment = str(label).lower().partition("//")
            if not treatment.strip():
                continue
            if "height" in var and "plant" in var and "[cm]" in var:
                heights[treatment] = i
            unit = re.search(r"\[(.+?)\]", var)
            if var.startswith("grain yield") and unit and unit[1] in units:
                targets[treatment] = i, units[unit[1]]
        stages = {}
        for row in rows[1:]:
            stage = str(row[1]).upper().strip()
            if stage.startswith("0 DA"):
                stages = {}
            if re.fullmatch("(30|60|90) (DAT|DAS)", stage):
                stages[int(stage[:2])] = row
            if stage != "AT HARVEST":
                continue
            event = str(row[0]).strip().split("_")
            if len(event) != 4 or not event[-1].isdigit():
                stages = {}
                continue
            for t, (i, scale) in targets.items():
                if t not in heights or not isinstance(row[i], (float, int)):
                    continue
                target = row[i] * scale
                for day, obs in stages.items():
                    h = obs[heights[t]]
                    if (
                        obs[0] == row[0]
                        and isinstance(h, (float, int))
                        and 5 <= h <= 200
                        and 300 <= target <= 12000
                        and int(event[-1]) <= 2020
                    ):
                        yield day, (int(event[-1]), event[2], h, target)
            stages = {}


def train(rows, first_test, calibration, compare=False):
    year, groups = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    z = np.array([r[2:] for r in rows], float)
    X, y = z[:, :-1], z[:, -1]
    fit, cal, test = (
        year < calibration,
        (year >= calibration) & (year < first_test),
        year >= first_test,
    )

    def learn(mask):
        scaler = StandardScaler().fit(X[mask])
        m = Ridge(alpha=10).fit(scaler.transform(X[mask]), y[mask])
        return m.intercept_, m.coef_ / scaler.scale_, scaler.mean_

    intercept, w, mu = learn(fit)
    pred = intercept + (X - mu) @ w

    def mae(a, b):
        return round(float(mean_absolute_error(a, b)), 2)

    error = np.abs(pred - y)
    radius = float(np.quantile(error[cal], 0.9, method="higher"))
    held = []
    for tr, te in GroupKFold(5).split(X, y, groups):
        tr = tr[fit[tr]]
        te = te[test[te]]
        if len(te):
            b, c, u = learn(tr)
            held.extend(abs(y[te] - b - (X[te] - u) @ c))
    metrics = dict(
        n=len(y),
        fit=int(fit.sum()),
        cal=int(cal.sum()),
        test=int(test.sum()),
        sites=len(set(groups)),
        mae=mae(pred[test], y[test]),
        meanMAE=mae(y[test], np.full(test.sum(), y[fit].mean())),
        geoMAE=round(float(np.mean(held)), 2),
        coverage=round(float(np.mean(error[test] <= radius)), 3),
    )
    if compare:
        from xgboost import XGBRegressor
        from lightgbm import LGBMRegressor
        from catboost import CatBoostRegressor

        metrics["lastMAE"] = mae(y[test], X[test, -1])
        for model in [
            XGBRegressor(n_estimators=80, max_depth=3, n_jobs=1),
            LGBMRegressor(n_estimators=80, max_depth=3, n_jobs=1, verbosity=-1),
            CatBoostRegressor(
                iterations=80,
                depth=3,
                thread_count=1,
                verbose=False,
                allow_writing_files=False,
            ),
        ]:
            model.fit(X[fit], y[fit])
            metrics[type(model).__name__] = mae(y[test], model.predict(X[test]))
    print(metrics)
    return dict(
        base=intercept,
        weights=w.tolist(),
        means=mu.tolist(),
        low=X[fit].min(0).tolist(),
        high=X[fit].max(0).tolist(),
        radius=radius,
        metrics=metrics,
    )


if __name__ == "__main__":
    d = districts(sys.argv[1])
    out = {"district": train(lags(d), 2017, 2014, True)}
    print(
        {s: sum(len(v) for k, v in d.items() if k.startswith(s + " /")) for s in STATES}
    )
    examples = {}
    for k, series in sorted(d.items()):
        end = max(series)
        if all(end - i in series for i in range(3)):
            examples[k] = [end, *[round(series[end - i], 1) for i in (2, 1, 0)]]
    m = out["district"]
    examples = {
        k: v
        for k, v in examples.items()
        if all(lo <= x <= hi for lo, x, hi in zip(m["low"], v[1:], m["high"]))
    }
    (ROOT.parent / "docs" / "examples.json").write_text(
        json.dumps(examples, indent=2) + "\n"
    )
    punjab = defaultdict(dict)
    with open(ROOT / "data/punjab_district_yield.csv") as handle:
        for row in csv.DictReader(handle):
            punjab[row["district"]][int(row["harvest_year"])] = float(
                row["yield_kg_ha"]
            )
    a = np.array([r[2:] for r in lags(punjab) if r[0] >= 2021])
    m = out["district"]
    print(
        "Punjab diagnostic",
        len(a),
        mean_absolute_error(
            a[:, -1], m["base"] + (a[:, :3] - m["means"]) @ m["weights"]
        ),
    )
    records = list(trials(sys.argv[2]))
    for day in (30, 60, 90):
        rows = sorted(set(r for t, r in records if t == day))
        print(day, sorted(set(r[0] for r in rows)))
        out[str(day)] = train(rows, 2013, 2008)
    for folder in [ROOT / "data", ROOT.parent / "docs"]:
        (folder / "harvest.json").write_text(json.dumps(out, indent=2) + "\n")
