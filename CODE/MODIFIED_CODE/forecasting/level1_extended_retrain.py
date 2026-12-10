"""Level-3.17: extended Level-1 candidate (2015-19 daily + Jan-2026 snapshot days).

Trains the same CatBoost pipeline as Level 1 on preprocessed_v2 daily rows plus
snapshot city-days, saves models/model_extended.joblib as a *candidate* (the app
still serves the shipped model), and reports snapshot-week fit for both models.
Snapshot metrics for the candidate are IN-SAMPLE (those 80 rows joined training);
the shipped model's snapshot metrics from level1_future_evaluation.json are the
honest future-holdout reference. Deployment switch should happen only after a
newer segment validates the candidate prospectively.

    python -m forecasting.level1_extended_retrain
Writes models/model_extended.joblib + models/level1_extended_evaluation.json.
"""
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score

from forecasting import live as live_mod
from forecasting.cities import FORECAST_CITIES
from forecasting.live_forecast import snapshot_daily_city_pollutants
from ml_pipeline import FEATURES, TARGET, build_pipeline

BASE = Path(__file__).resolve().parent.parent
DAILY = BASE / "data" / "preprocessed_v2.csv"
SHIPPED = BASE / "models" / "model.joblib"
OUT_MODEL = BASE / "models" / "model_extended.joblib"
OUT_JSON = BASE / "models" / "level1_extended_evaluation.json"


def main():
    daily_hist = pd.read_csv(DAILY, parse_dates=["Date"])
    snap_daily = snapshot_daily_city_pollutants(live_mod.load_snapshot(), FORECAST_CITIES)
    print(f"Historical daily rows: {len(daily_hist)} | snapshot daily rows: {len(snap_daily)}")
    # Align columns: helper already emits FEATURES + label columns; hist has them from train.py output.
    cols = list(dict.fromkeys(FEATURES + [TARGET]))
    combined = pd.concat([daily_hist[cols], snap_daily[cols]], ignore_index=True)
    print(f"Combined training rows: {len(combined)}")

    candidate = build_pipeline("catboost")
    candidate.fit(combined[FEATURES], combined[TARGET].astype(int))
    OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(candidate, OUT_MODEL)

    shipped = joblib.load(SHIPPED)
    y = snap_daily[TARGET].astype(int)
    shipped_pred = shipped.predict(snap_daily[FEATURES])
    cand_pred = candidate.predict(snap_daily[FEATURES])
    results = {
        "shipped_model_snapshot_accuracy": float(accuracy_score(y, shipped_pred)),
        "extended_candidate_snapshot_accuracy_in_sample": float(accuracy_score(y, cand_pred)),
        "snapshot_rows": int(len(snap_daily)),
        "trained_on_rows": int(len(combined)),
        "note": "Candidate snapshot metrics are IN-SAMPLE (snapshot days joined training). "
                "Shipped-model metric is the future holdout (see level1_future_evaluation.json). "
                "App still serves the shipped model; switch only after prospective validation on a newer segment.",
        "saved_to": OUT_MODEL.name,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2))
    print(results)
    print(f"Wrote {OUT_MODEL} and {OUT_JSON}")


if __name__ == "__main__":
    main()
