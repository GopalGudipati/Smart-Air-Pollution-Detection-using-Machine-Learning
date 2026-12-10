"""Level-3.12/3.14: quantile regression prediction intervals per horizon.

Trains CatBoost quantile models (q10/q90) on the SAME training segment as the
shipped models (targets <= each horizon's Level-2 cutoff), then evaluates
interval coverage/width on three segments never used in training:
  level2_test_2022_2023, snapshot_week, openaq_segment.
Also evaluates the naive endpoint-blended interval (coverage collapses ~0.51,
reported not deployed) and the deployed form: raw quantiles widened to include
the blended point forecast (forecasting/blend.py:blend_interval alpha=1).

    python -m forecasting.quantile_evaluation                  # horizons 24 and 72
    python -m forecasting.quantile_evaluation --horizons 24    # just +24h

Writes models_forecast/forecast_model_h{h}_q{10,90}.joblib and
quantile_evaluation.json (+24h, back-compatible) / quantile_evaluation_h{h}.json.
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from forecasting.features import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, TARGET, add_forecast_features
from forecasting.retrain_extended import load_extended_grid

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"


def build_quantile_pipeline(alpha):
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    categorical = Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                            ("onehot", OneHotEncoder(handle_unknown="ignore"))])
    pre = ColumnTransformer([("num", numeric, NUMERIC_FEATURES),
                             ("cat", categorical, CATEGORICAL_FEATURES)])
    model = CatBoostRegressor(iterations=500, depth=8, learning_rate=0.05,
                              loss_function=f"Quantile:alpha={alpha}", random_seed=42, verbose=False)
    return Pipeline([("preprocess", pre), ("model", model)])


def pinball(y_true, y_pred, alpha):
    err = np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float)
    return float(np.mean(np.maximum(alpha * err, (alpha - 1) * err)))


def interval_metrics(y_true, lo, hi):
    lo = np.clip(np.asarray(lo, dtype=float), 0, None)
    hi = np.clip(np.asarray(hi, dtype=float), 0, None)
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    y = np.asarray(y_true, dtype=float)
    return {
        "coverage": float(np.mean((y >= lo) & (y <= hi))),
        "mean_width": float(np.mean(hi - lo)),
        "pinball_q10": pinball(y, lo, 0.1),
        "pinball_q90": pinball(y, hi, 0.9),
        "n": int(len(y)),
    }


def evaluate_horizon(grid, info, horizon, level2_metrics, extended=False):
    cutoff = pd.Timestamp(level2_metrics[f"horizon_{horizon}h"]["cutoff"])
    featured = add_forecast_features(grid, horizon=horizon)
    if extended:
        # Deployment quantiles: every usable measured origin (incl. snapshot/OpenAQ segments).
        # Segment coverages below are then IN-SAMPLE for snapshot/OpenAQ -- labelled in output.
        train = featured[featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
    else:
        train = featured[(featured["target_timestamp"] <= cutoff) & featured[TARGET].notna()].copy()
    print(f"\nHorizon +{horizon}h{' EXTENDED' if extended else ''}: training quantiles on {len(train)} origins "
          f"({'all measured origins' if extended else f'targets <= {cutoff}'}) ...")
    models = {}
    for name, alpha in (("q10", 0.1), ("q90", 0.9)):
        pipe = build_quantile_pipeline(alpha)
        pipe.fit(train[FEATURES], train[TARGET])
        suffix = "_extended" if extended else ""
        path = MODEL_DIR / f"forecast_model_h{horizon}_{name}{suffix}.joblib"
        joblib.dump(pipe, path)
        models[name] = pipe
        print(f"  {name} -> {path.name}")

    shipped = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}.joblib")
    hist_end = pd.Timestamp("2023-12-31 23:00:00")
    usable = featured[featured[TARGET].notna() & featured["AQI_current"].notna()]
    segment_defs = {
        "level2_test_2022_2023": usable[(usable["Timestamp"] >= cutoff) & (usable["Timestamp"] <= hist_end)],
        "snapshot_week": usable[(usable["Timestamp"] >= info["snapshot_start"]) & (usable["Timestamp"] <= info["snapshot_end"])],
        "openaq_segment": usable[(usable["Timestamp"] >= info["openaq_start"]) & (usable["Timestamp"] <= info["openaq_end"])]
        if info.get("openaq_start") is not None else usable.iloc[0:0],
    }
    results = {}
    for name, sub in segment_defs.items():
        if sub.empty:
            results[name] = {"n": 0}
            continue
        q10 = models["q10"].predict(sub[FEATURES])
        q90 = models["q90"].predict(sub[FEATURES])
        raw = interval_metrics(sub[TARGET], q10, q90)
        current = sub["AQI_current"].to_numpy(dtype=float)
        blended = interval_metrics(sub[TARGET], 0.5 * q10 + 0.5 * current, 0.5 * q90 + 0.5 * current)
        point = 0.5 * shipped.predict(sub[FEATURES]) + 0.5 * current
        widened = interval_metrics(sub[TARGET], np.minimum(q10, point), np.maximum(q90, point))
        results[name] = {"n": int(len(sub)), "raw_quantile_interval": raw,
                         "endpoint_blended_interval": blended,
                         "widened_around_blended_point": widened}
        print(f"  {name:<22} n={len(sub):<6} raw coverage={raw['coverage']:.2f} width={raw['mean_width']:.0f} | "
              f"endpoint-blended coverage={blended['coverage']:.2f} | widened coverage={widened['coverage']:.2f} width={widened['mean_width']:.0f}")
    return {"horizon_hours": horizon, "train_cutoff": str(cutoff), "extended": extended,
            "note": ("IN-SAMPLE segments (snapshot/OpenAQ were in training) -- coverage is a fit diagnostic, "
                     "not a skill estimate. Shipped-regime quantiles (default mode) provide the honest "
                     "future-holdout coverage reference." if extended else
                     "Shipped-regime quantiles: all segments are genuine future holdouts."),
            "train_rows": len(train), "segments": results}


def main():
    parser = argparse.ArgumentParser(description="Quantile interval evaluation per horizon.")
    parser.add_argument("--horizons", type=int, nargs="+", default=[24, 72])
    parser.add_argument("--extended", action="store_true",
                        help="train on all measured origins, save *_extended quantiles (in-sample segments)")
    args = parser.parse_args()
    level2_metrics = json.loads((MODEL_DIR / "forecast_metrics.json").read_text())
    grid, info = load_extended_grid()
    for horizon in args.horizons:
        payload = evaluate_horizon(grid, info, horizon, level2_metrics, extended=args.extended)
        base_name = "quantile_evaluation.json" if horizon == 24 else f"quantile_evaluation_h{horizon}.json"
        if args.extended:
            base_name = base_name.replace(".json", "_extended.json")
        out = MODEL_DIR / base_name
        out.write_text(json.dumps(payload, indent=2))
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
