"""Level-3.12: quantile regression for +24h prediction intervals.

Trains CatBoost quantile models (q10/q90) on the SAME training segment as the
shipped +24h model (targets <= 2022-08-07 cutoff), then evaluates interval
coverage/width on three segments it never saw in training:
  level2_test_2022_2023, snapshot_week, openaq_segment.
Also evaluates the deployed form: interval endpoints blended 50% with
persistence (current AQI), matching forecasting.blend.BlendedForecaster.

    python -m forecasting.quantile_evaluation

Writes models_forecast/forecast_model_h24_q10.joblib / _q90.joblib and
models_forecast/quantile_evaluation.json.
"""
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
OUT_JSON = MODEL_DIR / "quantile_evaluation.json"
HORIZON = 24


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


def main():
    level2 = json.loads((MODEL_DIR / "forecast_metrics.json").read_text())
    cutoff = pd.Timestamp(level2["horizon_24h"]["cutoff"])
    grid, info = load_extended_grid()
    featured = add_forecast_features(grid, horizon=HORIZON)
    train = featured[(featured["target_timestamp"] <= cutoff) & featured[TARGET].notna()].copy()
    print(f"Training quantile models on {len(train)} origins (targets <= {cutoff}) ...")

    models = {}
    for name, alpha in (("q10", 0.1), ("q90", 0.9)):
        pipe = build_quantile_pipeline(alpha)
        pipe.fit(train[FEATURES], train[TARGET])
        path = MODEL_DIR / f"forecast_model_h24_{name}.joblib"
        joblib.dump(pipe, path)
        models[name] = pipe
        print(f"  {name} -> {path.name}")

    hist_end = pd.Timestamp("2023-12-31 23:00:00")
    usable = featured[featured[TARGET].notna() & featured["AQI_current"].notna()]
    segment_defs = {
        "level2_test_2022_2023": usable[(usable["Timestamp"] >= cutoff) & (usable["Timestamp"] <= hist_end)],
        "snapshot_week": usable[(usable["Timestamp"] >= info["snapshot_start"]) & (usable["Timestamp"] <= info["snapshot_end"])],
        "openaq_segment": usable[(usable["Timestamp"] >= info["openaq_start"]) & (usable["Timestamp"] <= info["openaq_end"])]
        if info.get("openaq_start") is not None else usable.iloc[0:0],
    }
    shipped = joblib.load(MODEL_DIR / "forecast_model_h24.joblib")
    results = {}
    for name, sub in segment_defs.items():
        if sub.empty:
            results[name] = {"n": 0}
            continue
        q10 = models["q10"].predict(sub[FEATURES])
        q90 = models["q90"].predict(sub[FEATURES])
        raw = interval_metrics(sub[TARGET], q10, q90)
        current = sub["AQI_current"].to_numpy(dtype=float)
        # Naive endpoint blending halves the width and destroys coverage (~0.51) -- reported, not deployed.
        blended = interval_metrics(sub[TARGET], 0.5 * q10 + 0.5 * current, 0.5 * q90 + 0.5 * current)
        # Deployed form: raw quantiles widened to include the blended point forecast.
        point = 0.5 * shipped.predict(sub[FEATURES]) + 0.5 * current
        widened = interval_metrics(sub[TARGET], np.minimum(q10, point), np.maximum(q90, point))
        results[name] = {"n": int(len(sub)), "raw_quantile_interval": raw,
                         "endpoint_blended_interval": blended,
                         "widened_around_blended_point": widened}
        print(f"  {name:<22} n={len(sub):<6} raw coverage={raw['coverage']:.2f} width={raw['mean_width']:.0f} | "
              f"endpoint-blended coverage={blended['coverage']:.2f} width={blended['mean_width']:.0f} | "
              f"widened coverage={widened['coverage']:.2f} width={widened['mean_width']:.0f}")

    OUT_JSON.write_text(json.dumps({"horizon_hours": HORIZON, "train_cutoff": str(cutoff),
                                    "train_rows": int(len(train)), "segments": results}, indent=2))
    print(f"Wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
