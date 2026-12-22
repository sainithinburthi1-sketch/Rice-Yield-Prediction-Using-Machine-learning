"""Research benchmark on reported Punjab district harvests, not a field-level model."""
import csv
import json
from pathlib import Path
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.dummy import DummyRegressor
from threadpoolctl import threadpool_limits
import joblib

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/punjab_district_yield.csv"


def metrics(actual, predicted):
    return {"mae_kg_ha": round(float(mean_absolute_error(actual, predicted)), 2),
            "rmse_kg_ha": round(float(np.sqrt(mean_squared_error(actual, predicted))), 2),
            "r2": round(float(r2_score(actual, predicted)), 4)}


def run():
    with DATA.open(newline="", encoding="utf-8") as handle:
        records = list(csv.DictReader(handle))
    numeric = [k for k in records[0] if k not in ("district", "yield_kg_ha")]
    keys = [(r["district"], r["harvest_year"]) for r in records]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate district-year records")
    X = np.array([[r["district"], *[float(r[k]) for k in numeric]] for r in records], dtype=object)
    y = np.array([float(r["yield_kg_ha"]) for r in records])
    year = np.array([int(r["harvest_year"]) for r in records])
    train = year <= 2015
    select = (year >= 2016) & (year <= 2017)
    cal = (year >= 2018) & (year <= 2020)
    test = year >= 2021
    estimators = {
        "Ridge": Ridge(alpha=10),
        "RandomForest": RandomForestRegressor(n_estimators=150, min_samples_leaf=4, random_state=42),
        "MLPRegressor": MLPRegressor(hidden_layer_sizes=(64,32), max_iter=600, random_state=42,
                                     early_stopping=True, learning_rate_init=.003),
    }
    # Standardize the target as well for the neural network.
    from sklearn.compose import TransformedTargetRegressor
    validation = {}
    models = {}
    with threadpool_limits(limits=2):
        for name, estimator in estimators.items():
            prep = ColumnTransformer([("district", OneHotEncoder(handle_unknown="ignore", sparse_output=False), [0]),
                                     ("features", StandardScaler(), list(range(1, X.shape[1])))])
            pipe = TransformedTargetRegressor(regressor=make_pipeline(prep, estimator), transformer=StandardScaler())
            pipe.fit(X[train], y[train])
            validation[name] = metrics(y[select], pipe.predict(X[select]))
            models[name] = pipe
        winner = min(validation, key=lambda name: validation[name]["mae_kg_ha"])
        pipeline = models[winner]
        pipeline.fit(X[train | select], y[train | select])
        baseline = DummyRegressor(strategy="mean").fit(X[train | select], y[train | select])
        pred = pipeline.predict(X[test])
        residuals = np.abs(y[cal] - pipeline.predict(X[cal]))
        rank = min(len(residuals), int(np.ceil((len(residuals)+1)*.90)))
        radius = float(np.sort(residuals)[rank-1])
    report = {
        "scope": "Punjab district-year retrospective research benchmark; never used by field API",
        "source": "Reported APY harvest yield joined to publicly published MERRA-2 weather and MODIS vegetation features",
        "records": len(records), "districts": len(set(r["district"] for r in records)),
        "partitions": {"fit_2000_2015": int(train.sum()), "selection_2016_2017": int(select.sum()),
                       "calibration_2018_2020": int(cal.sum()), "test_2021_2024": int(test.sum())},
        "selection_metrics": validation, "selected_model": winner,
        "test_metrics": metrics(y[test], pred),
        "mean_baseline_test_metrics": metrics(y[test], baseline.predict(X[test])),
        "interval_90_nominal": {"radius_kg_ha": round(radius, 2),
                                "test_coverage": round(float(np.mean(np.abs(y[test]-pred)<=radius)), 4)},
        "features": ["district", *numeric],
        "limitations": ["District averages, not field measurements", "Only Punjab; no geographic holdout",
                        "Full-season observed covariates; not an advance forecast",
                        "Source extraction and district naming follow third-party data; independently verify for operational use"],
    }
    (ROOT / "data/regional_metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    joblib.dump({"model": pipeline, "features": ["district", *numeric], "report": report},
                ROOT / "models/regional_research.joblib")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
