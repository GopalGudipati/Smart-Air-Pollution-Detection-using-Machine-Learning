"""Level-3.9: blended-forecast evaluation (ML model + persistence).

Motivation: future-segment holdouts (README_LEVEL37/38) showed persistence beats the
shipped ML model at horizons >= 24h on the snapshot week and pooled OpenAQ segment,
while the ML model wins on the 2022-23 test segment and at +1h. A convex blend
pred = alpha * model + (1 - alpha) * current_AQI (persistence) is a classic robust
compromise. Protocol (no leakage in the headline alpha):
  * alpha_tuned: argmin RMSE on the Level-2 test segment (origins >= 2022-08-07,
    the shipped models' untouched test period) -- chosen WITHOUT seeing future segments.
  * alpha_tuned is then evaluated frozen on the snapshot and OpenAQ future segments.
  * Per-segment oracle alphas are reported only as an upper-bound diagnostic.

    python -m forecasting.blend_evaluation

Writes models_forecast/blend_evaluation.json (alphas consumed by app.py at runtime).
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from forecasting.features import FEATURES, TARGET, add_forecast_features
from forecasting.retrain_extended import load_extended_grid
from forecasting.train_forecast import regression_metrics

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"
OUT_JSON = MODEL_DIR / "blend_evaluation.json"
ALPHAS = [round(0.1 * i, 2) for i in range(11)]


def _segment_metrics(y_true, model_pred, persistence_pred):
    rows = {}
    for alpha in ALPHAS:
        blended = alpha * np.asarray(model_pred, dtype=float) + (1 - alpha) * np.asarray(persistence_pred, dtype=float)
        rows[str(alpha)] = regression_metrics(y_true, blended)
    return rows


def main():
    level2_metrics = json.loads((MODEL_DIR / "forecast_metrics.json").read_text())
    cutoff = pd.Timestamp(level2_metrics["horizon_24h"]["cutoff"])
    grid, info = load_extended_grid()
    hist_end = pd.Timestamp("2023-12-31 23:00:00")
    print(f"Level-2 test cutoff: {cutoff} | OpenAQ segment: {info.get('openaq_start')} .. {info.get('openaq_end')}")

    by_horizon = {}
    for horizon in (1, 24, 72, 168):
        print(f"\nHorizon +{horizon}h:")
        featured = add_forecast_features(grid, horizon=horizon)
        shipped = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}.joblib")
        usable = featured[featured[TARGET].notna() & featured["AQI_current"].notna()]
        segments = {
            "level2_test_2022_2023": usable[(usable["Timestamp"] >= cutoff) & (usable["Timestamp"] <= hist_end)],
            "snapshot_week": usable[(usable["Timestamp"] >= info["snapshot_start"]) & (usable["Timestamp"] <= info["snapshot_end"])],
            "openaq_segment": usable[(usable["Timestamp"] >= info["openaq_start"]) & (usable["Timestamp"] <= info["openaq_end"])]
            if info.get("openaq_start") is not None else usable.iloc[0:0],
        }
        seg_results = {}
        for name, sub in segments.items():
            if sub.empty:
                seg_results[name] = {"n": 0, "by_alpha_rmse": {}}
                continue
            pred = shipped.predict(sub[FEATURES])
            by_alpha = _segment_metrics(sub[TARGET], pred, sub["AQI_current"].values)
            seg_results[name] = {"n": int(len(sub)),
                                 "by_alpha_rmse": {a: m["rmse"] for a, m in by_alpha.items()},
                                 "by_alpha_mae": {a: m["mae"] for a, m in by_alpha.items()}}
            print(f"  {name:<22} n={len(sub):<6} a=0(persist) RMSE={by_alpha['0.0']['rmse']:.1f}  "
                  f"a=0.5 RMSE={by_alpha['0.5']['rmse']:.1f}  a=1(model) RMSE={by_alpha['1.0']['rmse']:.1f}")
        # Honest alpha: tuned ONLY on the Level-2 test segment.
        test_rmse = seg_results["level2_test_2022_2023"]["by_alpha_rmse"]
        alpha_tuned = min(test_rmse, key=test_rmse.get) if test_rmse else None
        # Oracle diagnostic: best alpha per future segment (upper bound, not for deployment).
        oracles = {}
        for name in ("snapshot_week", "openaq_segment"):
            r = seg_results[name]["by_alpha_rmse"]
            oracles[name] = min(r, key=r.get) if r else None
        by_horizon[str(horizon)] = {
            "alpha_tuned_on_level2_test": alpha_tuned,
            "oracle_alpha_snapshot": oracles.get("snapshot_week"),
            "oracle_alpha_openaq": oracles.get("openaq_segment"),
            "segments": seg_results,
        }
        if alpha_tuned is not None:
            print(f"  alpha tuned on Level-2 test = {alpha_tuned} "
                  f"(future segments evaluated frozen at this alpha in the JSON)")

    payload = {"cutoff_level2_test": str(cutoff), "protocol": "alpha tuned on Level-2 test segment only; future segments evaluated frozen",
               "by_horizon": by_horizon}
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUT_JSON}")


if __name__ == "__main__":
    main()
