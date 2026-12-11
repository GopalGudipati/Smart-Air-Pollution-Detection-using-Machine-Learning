"""Level 3.50 decision support: pooled city-blind vs shipped on the ORIGINAL 10-city test.

The pooled training metrics (forecast_allcities_evaluation.json) pool 130 cities, so they
are not comparable to the shipped 10-city metrics. This script evaluates the staged pooled
point models on exactly the shipped evaluation's test rows (10-city time split) per horizon.
Deployment rule (applied in README_LEVEL350): pooled-as-canonical only if pooled RMSE is
within 5% of shipped at +24h and within 10% at every horizon; otherwise dual-route
(shipped models for the 10 core cities, pooled models for all other cities).

    python -m forecasting.evaluate_pooled_subset
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_squared_error, r2_score

from forecasting.features import FEATURES, add_forecast_features, time_split_forecast

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"
HOURLY10 = BASE / "data" / "hourly_city_aqi_weather.csv.gz"
OUT_JSON = MODEL_DIR / "forecast_pooled_subset_evaluation.json"
HORIZONS = (1, 24, 72, 168)


def main():
    hourly = pd.read_csv(HOURLY10, parse_dates=["Timestamp"])
    shipped_metrics = json.loads((MODEL_DIR / "forecast_metrics.json").read_text())
    results = {}
    for horizon in HORIZONS:
        featured = add_forecast_features(hourly, horizon=horizon)
        _, test, _ = time_split_forecast(featured)
        pooled = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}_pooled.joblib")
        pred = np.clip(pooled.predict(test[FEATURES]), 0, None)
        rmse = float(np.sqrt(mean_squared_error(test["AQI_target"], pred)))
        shipped = shipped_metrics[f"horizon_{horizon}h"]["catboost"]
        results[str(horizon)] = {
            "pooled_subset_rmse": rmse,
            "pooled_subset_r2": float(r2_score(test["AQI_target"], pred)),
            "shipped_rmse": shipped["rmse"],
            "ratio": rmse / shipped["rmse"],
            "test_rows": int(len(test)),
        }
        print(f"+{horizon}h: pooled-on-10city RMSE={rmse:.1f} (shipped {shipped['rmse']:.1f}, "
              f"ratio {rmse / shipped['rmse']:.3f})", flush=True)
    deploy_pooled = (results["24"]["ratio"] <= 1.05
                     and all(r["ratio"] <= 1.10 for r in results.values()))
    verdict = "pooled_as_canonical" if deploy_pooled else "dual_route_core_shipped_else_pooled"
    print(f"verdict: {verdict}")
    payload = {"by_horizon": results, "verdict": verdict,
               "rule": "pooled-as-canonical iff +24h ratio<=1.05 and all ratios<=1.10 (fixed before running)."}
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
