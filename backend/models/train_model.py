"""Train a reproducible regression pipeline; default data are explicitly synthetic."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import logging

import joblib
import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.dummy import DummyRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from utils.feature_engineering import ALL_FEATURES
from utils.field_records import PROVENANCE

logger = logging.getLogger(__name__)
MODEL_PATH = Path(os.getenv("RICE_MODEL_PATH", Path(__file__).parent / "yield_bundle_v2.joblib"))
SCHEMA_VERSION = 2

def _generate_training_data(n_samples: int = 4000):
    """
    Generate synthetic training data that realistically represents
    rice yield variability across Indian agro-climatic zones.

    Synthetic target values in quintals/acre; not measured harvest records.
    """
    rng = np.random.default_rng(42)

    X = []
    y = []

    for _ in range(n_samples):
        # ─── Vegetation Features ───────────────────────────────────
        ndvi_mean = np.clip(rng.normal(0.55, 0.15), 0.1, 0.9)
        ndvi_max = np.clip(ndvi_mean + rng.uniform(0.05, 0.2), 0.1, 0.95)
        ndvi_std = np.clip(rng.normal(0.12, 0.04), 0.02, 0.35)
        evi_mean = np.clip(ndvi_mean * 0.82 + rng.normal(0, 0.03), 0.05, 0.85)
        lswi_mean = np.clip(ndvi_mean * 0.55 - 0.05 + rng.normal(0, 0.05), -0.3, 0.7)

        # ─── Weather Features ──────────────────────────────────────
        temp_mean = np.clip(rng.normal(28.0, 3.5), 18.0, 38.0)
        temp_max = temp_mean + rng.uniform(4, 8)
        temp_min = temp_mean - rng.uniform(4, 8)
        precip_total = np.clip(rng.normal(850, 250), 200, 2000)
        precip_days = int(np.clip(precip_total / 13, 15, 120))
        humidity_mean = np.clip(rng.normal(72, 10), 40, 95)
        solar_rad_mean = np.clip(rng.normal(18.5, 3.5), 8, 30)

        # ─── Soil Features ─────────────────────────────────────────
        clay = np.clip(rng.normal(30, 10), 5, 65)
        sand = np.clip(rng.normal(40, 12), 5, 80)
        sand = min(sand, 95 - clay)
        silt = 100 - clay - sand
        organic_carbon = np.clip(rng.normal(1.2, 0.5), 0.1, 5.0)
        ph = np.clip(rng.normal(6.5, 0.8), 4.5, 8.5)
        bulk_density = np.clip(rng.normal(1.35, 0.15), 0.9, 1.8)

        # ─── Yield Simulation (domain-informed formula) ────────────
        # NDVI is the strongest predictor
        yield_ndvi = 30 * ndvi_mean + 5 * ndvi_max - 8 * ndvi_std

        # Water availability (monsoon 200–2000 mm range)
        precip_factor = (precip_total - 200) / 1800
        water_bonus = 8 * np.clip(precip_factor, 0, 1)

        # Temperature stress (rice optimal: 22–32°C)
        temp_stress = -abs(temp_mean - 27) * 0.5

        # Soil quality score
        soil_score = (organic_carbon * 2.5) + (0.2 * (ph - 5.5)) - (clay - 30) * 0.05
        soil_bonus = np.clip(soil_score, -3, 6)

        # Solar radiation (more photosynthetically active radiation → higher yield)
        solar_bonus = (solar_rad_mean - 15) * 0.3

        # Add realistic noise
        noise = rng.normal(0, 2.0)
        final_yield = np.clip(yield_ndvi + water_bonus + temp_stress + soil_bonus + solar_bonus + noise, 8.0, 52.0)

        features = [
            ndvi_mean, ndvi_max, ndvi_std, evi_mean, lswi_mean,       # 5 vegetation
            temp_mean, temp_max, temp_min, precip_total, precip_days,  # 5 weather
            humidity_mean, solar_rad_mean,                             # 2 weather
            clay, sand, silt, organic_carbon, ph, bulk_density,        # 6 soil
        ]
        X.append(features)
        y.append(final_yield)

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def load_measured_csv(path):
    """Require aligned features and harvest-year labels; hold out entire years."""
    features, targets, years = [], [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = set(ALL_FEATURES + ["provenance","harvest_year", "yield_quintals_per_acre"])
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError("Missing CSV columns: " + ", ".join(sorted(missing)))
        for row in reader:
            if row["provenance"]!=PROVENANCE:raise ValueError("Expected aligned Telangana rice field records")
            features.append([float(row[name]) for name in ALL_FEATURES])
            targets.append(float(row["yield_quintals_per_acre"]))
            years.append(int(row["harvest_year"]))
    X, y, year = np.asarray(features), np.asarray(targets), np.asarray(years)
    if not len(y) or not np.isfinite(X).all() or not np.isfinite(y).all() or (y < 0).any():
        raise ValueError("Empty or invalid measured dataset")
    unique = sorted(set(year))
    if len(unique) < 3:
        raise ValueError("Use at least three harvest years for training, calibration and testing")
    train, cal, test = year < unique[-2], year == unique[-2], year == unique[-1]
    if min(train.sum(), cal.sum(), test.sum()) < 30:
        raise ValueError("Require at least 30 records per train/calibration/test partition")
    return X[train], X[cal], X[test], y[train], y[cal], y[test], {
        "train_years": unique[:-2], "calibration_year": unique[-2], "test_year": unique[-1]
    }


def _metrics(actual, predicted):
    return {"mae_q_acre": float(mean_absolute_error(actual, predicted)),
            "rmse_q_acre": float(np.sqrt(mean_squared_error(actual, predicted))),
            "r2": float(r2_score(actual, predicted))}


def train_and_save_model(csv_path=None, output_path=None):
    if not csv_path and not output_path and os.getenv("RICE_MODEL_PATH"):
        raise ValueError("Refusing to overwrite a configured field model with a synthetic demo")
    output_path = Path(output_path or MODEL_PATH)
    if csv_path:
        X_train, X_cal, X_test, y_train, y_cal, y_test, split = load_measured_csv(csv_path)
        training_source = PROVENANCE
    else:
        X, y = _generate_training_data(4000)
        X_train, X_hold, y_train, y_hold = train_test_split(X, y, test_size=0.30, random_state=42)
        X_cal, X_test, y_cal, y_test = train_test_split(X_hold, y_hold, test_size=0.5, random_state=42)
        split = {"method": "random synthetic 70/15/15"}
        training_source = "synthetic"

    # The pipeline fits the scaler on training observations only.
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("model", MLPRegressor(hidden_layer_sizes=(128, 64, 32), activation="relu",
                              alpha=0.001, batch_size=64, max_iter=250,
                              early_stopping=True, random_state=42)),
    ])
    baseline = DummyRegressor(strategy="mean")
    with threadpool_limits(limits=2):
        pipeline.fit(X_train, y_train)
        baseline.fit(X_train, y_train)
        calibration_predictions = np.maximum(0, pipeline.predict(X_cal))
        test_predictions = np.maximum(0, pipeline.predict(X_test))

    # Split-conformal residual interval; calibrated independently of training.
    # Empirical coverage is reported on the separate test set, not guaranteed in new regions.
    residuals = np.abs(y_cal - calibration_predictions)
    rank = min(len(residuals), math.ceil((len(residuals) + 1) * 0.90))
    radius = float(np.sort(residuals)[rank - 1])
    coverage = float(np.mean(np.abs(y_test - test_predictions) <= radius))
    metadata = {
        "schema_version": SCHEMA_VERSION,
        "model": "MLPRegressor",
        "training_source": training_source,
        "sklearn_version": sklearn_version,
        "features": ALL_FEATURES,
        "split": split,
        "sample_counts": {"train": len(y_train), "calibration": len(y_cal), "test": len(y_test)},
        "test_metrics": _metrics(y_test, test_predictions),
        "mean_baseline_metrics": _metrics(y_test, baseline.predict(X_test)),
        "interval": {"nominal_coverage": 0.90, "radius_q_acre": radius,
                     "test_empirical_coverage": coverage},
    }
    bundle = {"pipeline": pipeline, "metadata": metadata}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(".tmp")
    joblib.dump(bundle, temporary)
    os.replace(temporary, output_path)
    # A human-readable report is generated alongside the trusted local model.
    output_path.with_suffix(".metrics.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    logger.info("Training complete (%s): %s", training_source, metadata["test_metrics"])
    return bundle


def load_or_train_model():
    if MODEL_PATH.exists():
        # Only load locally trained/trusted artifacts; joblib is executable serialization.
        bundle = joblib.load(MODEL_PATH)
        metadata = bundle["metadata"]
        if (metadata["schema_version"] != SCHEMA_VERSION or metadata["features"] != ALL_FEATURES
                or metadata["sklearn_version"] != sklearn_version):
            raise ValueError("Incompatible model bundle; retrain with the current environment")
        return bundle
    if os.getenv("RICE_MODEL_PATH"):
        raise FileNotFoundError("Configured RICE_MODEL_PATH is missing; train it first")
    return train_and_save_model()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="Aligned measured harvest CSV (omit for synthetic demo)")
    parser.add_argument("--output", help="Local trusted .joblib artifact path")
    args = parser.parse_args()
    train_and_save_model(args.csv, args.output)
