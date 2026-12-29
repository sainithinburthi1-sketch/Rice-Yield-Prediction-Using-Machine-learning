"""Rolling Telangana forecasts based on district deviations from seasonal medians."""

from collections import defaultdict
import csv, json
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.preprocessing import StandardScaler
from models.harvest import ROOT, lags
from models.prepare_regional_data import FILE

SEASONS = ("Kharif", "Rabi")
TEST = (2023, 2024)


def read():
    d = defaultdict(dict)
    with (ROOT / "data" / FILE).open() as f:
        for r in csv.DictReader(f):
            key = r["district"] + " / " + r["season"]
            year = int(r["start_year"])
            if (
                r["state"] != "Telangana"
                or r["season"] not in SEASONS
                or year in d[key]
            ):
                raise ValueError(key)
            d[key][year] = float(r["yield_kg_ha"])
    return d


def fit_model(data, target_year):
    # Recompute all statistics inside each time and geography fold.
    prior = {
        k: {y: v for y, v in series.items() if y < target_year}
        for k, series in data.items()
    }
    groups = defaultdict(list)
    for key, series in prior.items():
        for year, v in series.items():
            groups[key.split(" / ")[1], year].append(v)
    med = {k: float(np.median(v)) for k, v in groups.items()}

    def center(season, end):
        return np.array([med[season, end - i] for i in (3, 2, 1)])

    rows = lags(prior)
    X, y = [], []
    for year, key, *v in rows:
        season = key.split(" / ")[1]
        X.append(v[:3] - center(season, year))
        y.append(v[-1] - med[season, year])
    scaler = StandardScaler().fit(X)
    reg = Ridge(alpha=25).fit(scaler.transform(X), y)
    weights = reg.coef_ / scaler.scale_
    level = float(np.median([r[-1] for r in rows]))
    bases = {}
    for season in SEASONS:
        previous = center(season, target_year)
        # Shrink recent seasonal level towards the long-run median.
        bases[season] = dict(
            base=float((level + previous[1:].mean()) / 2 + reg.intercept_),
            means=(previous + scaler.mean_).tolist(),
        )
    values = [v for series in prior.values() for v in series.values()]
    return dict(
        **bases["Kharif"],
        seasonal=bases,
        weights=weights.tolist(),
        low=[min(values)] * 3,
        high=[max(values)] * 3,
        fit_windows=len(rows),
        state="Telangana",
        target_start=target_year,
    )


def predict(model, key, x):
    p = model["seasonal"][key.split(" / ")[1]]
    return float(p["base"] + np.dot(np.subtract(x, p["means"]), model["weights"]))


def score(y, p):
    return dict(
        mae_kg_ha=round(float(np.mean(abs(y - p))), 2),
        rmse_kg_ha=round(float(np.mean((y - p) ** 2) ** 0.5), 2),
        r2=round(float(r2_score(y, p)), 4),
    )


def regional():
    data = read()
    rows = lags(data)
    old = json.loads((ROOT / "data/district_v31.json").read_text())
    districts = sorted({k.split(" / ")[0] for k in data})
    folds = [set(districts[i::5]) for i in range(5)]
    results = []
    for year in (2021, 2022, *TEST):
        model = fit_model(data, year)
        geo = [
            fit_model(
                {k: v for k, v in data.items() if k.split(" / ")[0] not in fold}, year
            )
            for fold in folds
        ]
        for t, key, *values in rows:
            if year != t:
                continue
            x = np.array(values[:3])
            fold = districts.index(key.split(" / ")[0]) % 5
            results.append(
                [
                    year,
                    values[-1],
                    predict(model, key, x),
                    x[-1],
                    old["base"] + (x - old["means"]) @ old["weights"],
                    predict(geo[fold], key, x),
                    np.all((x >= old["low"]) & (x <= old["high"])),
                    x.mean(),
                ]
            )
    z = np.array(results)
    cal = z[z[:, 0] < TEST[0]]
    test = z[z[:, 0] >= TEST[0]]
    radius = float(np.quantile(abs(cal[:, 1] - cal[:, 2]), 0.9, method="higher"))

    def evaluate(a):
        return dict(
            n=len(a),
            **{
                name: score(a[:, 1], a[:, i])
                for name, i in [
                    ("updated", 2),
                    ("last_year", 3),
                    ("previous_model", 4),
                    ("geographic", 5),
                    ("three_year_average", 7),
                ]
            },
        )

    stats = evaluate(test)
    m = fit_model(data, 2025)
    m["radius"] = radius
    m["metrics"] = dict(
        n=len(rows),
        fit=sum(r[0] < 2021 for r in rows),
        cal=len(cal),
        test=len(test),
        mae=stats["updated"]["mae_kg_ha"],
        geoMAE=stats["geographic"]["mae_kg_ha"],
        lastMAE=stats["last_year"]["mae_kg_ha"],
        previousMAE=stats["previous_model"]["mae_kg_ha"],
        coverage=round(float(np.mean(abs(test[:, 1] - test[:, 2]) <= radius)), 4),
    )
    report = dict(
        state="Telangana",
        records=sum(map(len, data.values())),
        districts=len(districts),
        seasons=list(SEASONS),
        years="2013-14 to 2024-25",
        test_year="2023-24 and 2024-25",
        test_metrics=stats["updated"],
        last_year=stats["last_year"],
        validation=m["metrics"],
        rolling=stats,
        within_previous_bounds=evaluate(test[test[:, 6] == 1]),
        by_start_year={str(t): evaluate(test[test[:, 0] == t]) for t in TEST},
        forecast="2025-26",
        source="DES via UPAg / India Data Portal",
        production_fit=m["fit_windows"],
    )
    examples = {}
    for key, series in sorted(data.items()):
        values = [series[i] for i in (2022, 2023, 2024)]
        examples["Telangana / " + key] = [2024, *values]
    (ROOT.parent / "docs/examples.json").write_text(
        json.dumps(examples, indent=2) + "\n"
    )
    for folder in (ROOT / "data", ROOT.parent / "docs"):
        (folder / "regional_metrics.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        path = folder / "harvest.json"
        out = json.loads(path.read_text())
        out["district"] = m
        path.write_text(json.dumps(out, indent=2) + "\n")
    print(stats, m["metrics"])
    return m


if __name__ == "__main__":
    regional()
