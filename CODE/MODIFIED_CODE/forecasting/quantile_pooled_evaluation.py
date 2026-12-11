"""Level 3.52: pooled base quantiles + honest coverage evaluation.

The deployed pooled EXTENDED quantiles (Level 3.50) are in-sample on recent segments,
so their coverage cannot be quoted as skill. This script trains pooled BASE quantiles
(q10/q90 per horizon, fit only on the pooled time-split train part) and measures
interval coverage where the models are honest:
  (a) pooled time-split test rows (all 130 cities + the original-10 subset), and
  (b) snapshot-week origins for the 10 forecast cities (true future holdout for base
      models, mirroring quantile_evaluation's shipped-regime reference),
using the exact app interval construction (raw quantiles widened to the blended point).
Also reports the deployed ext quantiles' snapshot-week coverage as the in-sample
diagnostic, for comparison. Trained base quantiles are saved to the canonical
base names (forecast_model_h{h}_q{10,90}.joblib; the city-aware originals were
backed up at Level 3.50 and must exist). Writes
models_forecast/quantile_pooled_evaluation.json.

    python -m forecasting.quantile_pooled_evaluation
"""
import gc
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from forecasting.blend import BlendedForecaster, blend_interval
from forecasting.cities import FORECAST_CITIES
from forecasting.features import (
    FEATURES,
    NUMERIC_FEATURES,
    WEATHER_COLUMNS,
    add_forecast_features,
    time_split_forecast,
)

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"
ALLCITIES = BASE / "data" / "hourly_allcities.csv.gz"
SNAPSHOT_EXT = BASE / "data" / "hourly_snapshot_extended.csv.gz"
OUT_JSON = MODEL_DIR / "quantile_pooled_evaluation.json"
HORIZONS = (1, 24, 72, 168)
WX_FREE_FEATURES = [c for c in NUMERIC_FEATURES
                    if c not in WEATHER_COLUMNS
                    and c not in ("wind_speed_roll24_mean", "temp_roll24_mean", "humidity_roll24_mean")]


def _build_quantile(alpha):
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    preprocess = ColumnTransformer([("num", numeric, WX_FREE_FEATURES)], remainder="drop")
    model = CatBoostRegressor(iterations=500, depth=8, learning_rate=0.05,
                              loss_function=f"Quantile:alpha={alpha}", random_seed=42, verbose=False)
    return Pipeline([("preprocess", preprocess), ("model", model)])


def _downcast32(frame):
    for col in frame.select_dtypes(include="float64").columns:
        frame[col] = frame[col].astype("float32")
    return frame


def _coverage(frame, point_model, q10_model, q90_model):
    """App-identical interval coverage on rows with known AQI_target."""
    blended = BlendedForecaster(point_model, alpha=0.5)
    point = np.clip(blended.predict(frame[FEATURES]), 0, None)
    q10 = qmodel_predict(q10_model, frame)
    q90 = qmodel_predict(q90_model, frame)
    current = frame["AQI_current"].to_numpy(dtype=float)
    lo = np.empty(len(frame))
    hi = np.empty(len(frame))
    for i in range(len(frame)):
        lo[i], hi[i] = blend_interval(float(current[i]), float(q10[i]), float(q90[i]),
                                      alpha=1.0, point=float(point[i]))
    target = frame["AQI_target"].to_numpy(dtype=float)
    inside = (target >= lo) & (target <= hi)
    return {"coverage": float(inside.mean()), "mean_width": float((hi - lo).mean()), "n": int(len(frame))}


def qmodel_predict(model, frame):
    return np.asarray(model.predict(frame[FEATURES]), dtype=float).ravel()


def main():
    hourly = pd.read_csv(ALLCITIES, parse_dates=["Timestamp"])
    snap10 = pd.read_csv(SNAPSHOT_EXT, parse_dates=["Timestamp"])
    snap_start, snap_end = snap10["Timestamp"].min(), snap10["Timestamp"].max()
    results = {}
    for horizon in HORIZONS:
        print(f"=== horizon +{horizon}h ===", flush=True)
        featured = _downcast32(add_forecast_features(hourly, horizon=horizon))
        train, test, cutoff = time_split_forecast(featured)
        point_model = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}.joblib")  # pooled base (canonical)
        q_models = {}
        for qname, alpha in (("q10", 0.1), ("q90", 0.9)):
            backup = MODEL_DIR / f"forecast_model_h{horizon}_{qname}_cityaware_backup.joblib"
            if not backup.exists():
                raise SystemExit(f"city-aware backup missing ({backup}); refusing to overwrite canonical base quantiles")
            qmodel = _build_quantile(alpha)
            qmodel.fit(train[FEATURES], train["AQI_target"])
            joblib.dump(qmodel, MODEL_DIR / f"forecast_model_h{horizon}_{qname}.joblib")
            q_models[qname] = qmodel
            print(f"  base {qname} trained on {len(train)} origins", flush=True)
        test_core = test[test["City"].isin(FORECAST_CITIES)]
        entry = {
            "cutoff": str(cutoff),
            "time_split_pooled_base": _coverage(test, point_model, q_models["q10"], q_models["q90"]),
            "time_split_core10_base": _coverage(test_core, point_model, q_models["q10"], q_models["q90"]),
        }
        del featured, train, test, test_core
        gc.collect()

        fe_snap = _downcast32(add_forecast_features(snap10, horizon=horizon))
        origins = fe_snap[(fe_snap["Timestamp"] >= snap_start) & (fe_snap["Timestamp"] <= snap_end)
                          & fe_snap["AQI_target"].notna()]
        entry["snapshot_week_base"] = _coverage(origins, point_model, q_models["q10"], q_models["q90"])
        ext_q_models = {q: joblib.load(MODEL_DIR / f"forecast_model_h{horizon}_{q}_extended.joblib")
                        for q in ("q10", "q90")}
        ext_point = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}_extended.joblib")
        entry["snapshot_week_extended_insample"] = _coverage(
            origins, ext_point, ext_q_models["q10"], ext_q_models["q90"])
        print(f"  coverage pooled-test={entry['time_split_pooled_base']['coverage']:.3f} "
              f"core10={entry['time_split_core10_base']['coverage']:.3f} "
              f"snapshot-base={entry['snapshot_week_base']['coverage']:.3f} "
              f"snapshot-ext(insample)={entry['snapshot_week_extended_insample']['coverage']:.3f}", flush=True)
        results[str(horizon)] = entry
        del fe_snap, origins, ext_q_models, ext_point, q_models, point_model
        gc.collect()

    payload = {
        "by_horizon": results,
        "note": "Base quantiles trained only on the pooled time-split train part: time-split and "
                "snapshot-week coverages are honest holdouts for them. Extended-quantile "
                "snapshot-week coverage is in-sample (ext training includes the snapshot week) "
                "and is reported only as a fit diagnostic, mirroring quantile_evaluation.json.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
