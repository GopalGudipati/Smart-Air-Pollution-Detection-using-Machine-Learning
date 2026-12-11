"""Level 3.48: city-blind Level-1 candidate -- detection that works for every city.

The shipped Level-1 model one-hots City (26 training cities): for any other Indian
city the vector is all-zero, so its prediction is an unlabelled fallback. This script
trains the identical CatBoost pipeline WITHOUT the City feature (pollutants + calendar
only, ColumnTransformer remainder="drop" so it still accepts the FEATURES frame) and
evaluates it against the shipped model on (a) the original time-split test and
(b) the prospective multi-city station-day segment (Level 3.30, unseen by both).

Pre-registered deploy rule: replace the served model only if the city-blind model's
time-split macro-F1 is within 0.03 of shipped AND its prospective multi-city accuracy
is within 0.02 of shipped. Universality is worth a small measured cost; a large drop
is not. Either way the numbers are written to
models/level1_cityblind_evaluation.json and the candidate to model_cityblind.joblib.

    python -m forecasting.level1_cityblind_evaluation
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from forecasting.level1_prospective_evaluation import score_predictions, station_day_frame
from ml_pipeline import FEATURES, NUMERIC_FEATURES, time_split

BASE = Path(__file__).resolve().parent.parent
DAILY = BASE / "data" / "preprocessed_v2.csv"
SHIPPED = BASE / "models" / "model.joblib"
OUT_MODEL = BASE / "models" / "model_cityblind.joblib"
OUT_JSON = BASE / "models" / "level1_cityblind_evaluation.json"
METRICS_JSON = BASE / "models" / "metrics.json"

TIME_SPLIT_F1_TOLERANCE = 0.03
PROSPECTIVE_ACC_TOLERANCE = 0.02


def build_cityblind_pipeline():
    """CatBoost pipeline identical to ml_pipeline.build_pipeline('catboost') minus City.

    The ColumnTransformer selects NUMERIC_FEATURES from a FEATURES-shaped frame and
    drops the rest, so callers can keep feeding FEATURES (with any City string) and
    get identical predictions regardless of the City value -- the invariance property
    the tests assert.
    """
    from catboost import CatBoostClassifier

    numeric_pipe = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    preprocess = ColumnTransformer(
        [("num", numeric_pipe, NUMERIC_FEATURES)], remainder="drop")
    clf = CatBoostClassifier(verbose=False, auto_class_weights="Balanced", random_seed=42)
    return Pipeline([("preprocess", preprocess), ("model", clf)])


def _predict(model, frame):
    return np.asarray(model.predict(frame[FEATURES])).ravel().astype(int)


def main():
    shipped_metrics = json.loads(METRICS_JSON.read_text())["results"]["catboost"]
    clean = pd.read_csv(DAILY, parse_dates=["Date"])
    train_df, test_df, cutoff = time_split(clean, test_fraction=0.20)
    print(f"Time split at {cutoff.date()}: train={len(train_df)} test={len(test_df)}")

    candidate = build_cityblind_pipeline()
    candidate.fit(train_df[FEATURES], train_df["AQI_Category"].astype(int))
    OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(candidate, OUT_MODEL)
    blind_ts = score_predictions(test_df["AQI_Category"].astype(int), _predict(candidate, test_df))
    print(f"city-blind time-split: acc={blind_ts['accuracy']:.3f} f1={blind_ts['f1_macro']:.3f} "
          f"| shipped acc={shipped_metrics['accuracy']:.3f} f1={shipped_metrics['f1_macro']:.3f}")

    # Prospective multi-city segment (Level 3.30 station files; unseen by both models).
    paths = sorted((BASE / "data").glob("station_hourly_*.csv.gz"))
    long_df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    daily = station_day_frame(long_df)
    y = daily["TARGET"].astype(int)
    shipped = joblib.load(SHIPPED)
    shipped_pro = score_predictions(y, _predict(shipped, daily))
    blind_pro = score_predictions(y, _predict(candidate, daily))
    print(f"prospective multi-city (n={len(y)}): shipped acc={shipped_pro['accuracy']:.3f} "
          f"f1={shipped_pro['f1_macro']:.3f} | city-blind acc={blind_pro['accuracy']:.3f} "
          f"f1={blind_pro['f1_macro']:.3f}")

    deploy = (blind_ts["f1_macro"] >= shipped_metrics["f1_macro"] - TIME_SPLIT_F1_TOLERANCE
              and blind_pro["accuracy"] >= shipped_pro["accuracy"] - PROSPECTIVE_ACC_TOLERANCE)
    verdict = "deploy_cityblind_universal" if deploy else "keep_city_aware_shipped"
    print(f"verdict: {verdict}")
    payload = {
        "time_split": {
            "cutoff": str(cutoff.date()), "train_rows": int(len(train_df)), "test_rows": int(len(test_df)),
            "shipped": {"accuracy": shipped_metrics["accuracy"], "f1_macro": shipped_metrics["f1_macro"]},
            "city_blind": blind_ts,
        },
        "prospective_multicity": {
            "rows": int(len(y)), "cities": sorted(daily["City"].dropna().unique().tolist()),
            "shipped": shipped_pro, "city_blind": blind_pro,
        },
        "decision_rule": (f"Deploy city-blind only if time-split macro-F1 >= shipped - "
                          f"{TIME_SPLIT_F1_TOLERANCE} AND prospective accuracy >= shipped - "
                          f"{PROSPECTIVE_ACC_TOLERANCE} (fixed before seeing results)."),
        "verdict": verdict,
        "saved_to": OUT_MODEL.name,
        "note": "City-blind pipeline drops the City feature (remainder='drop'), so any city string "
                "gets the identical pollutant-driven prediction. Deployed model remains the "
                "city-aware shipped model unless verdict is deploy_cityblind_universal.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_MODEL} and {OUT_JSON}")


if __name__ == "__main__":
    main()
