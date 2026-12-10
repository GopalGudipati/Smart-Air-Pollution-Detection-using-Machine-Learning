"""Level-2 hourly AQI forecasting: benchmark + save the best model.

Task: direct forecasting of city-median AQI at origin_time + --horizon hours
(default 24h) from AQI history, calendar and ERA5 weather at/before origin.

Usage (from MODIFIED_CODE/):
    python -m forecasting.train_forecast                 # horizon 24, builds/caches dataset
    python -m forecasting.train_forecast --horizon 1     # also trains 1h / 72h / 168h models
    python -m forecasting.train_forecast --rebuild       # re-download CPCB + refetch weather

Outputs:
    data/hourly_city_aqi_weather.csv.gz
    models_forecast/forecast_model_h{horizon}.joblib     (best model per horizon)
    models_forecast/forecast_metrics.json                (all models, per-city tables)
"""
import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from forecasting.data import build_dataset, download_cpcb
from forecasting.features import (CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, TARGET,
                                  add_forecast_features, category_for_aqi, time_split_forecast)

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
MODEL_DIR = BASE / "models_forecast"
RAW_GZ = DATA_DIR / "cpcb-aqi.csv.gz"
HOURLY_CSV = DATA_DIR / "hourly_city_aqi_weather.csv.gz"


def regression_metrics(y_true, y_pred):
    import numpy as np
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    finite = np.isfinite(y_true) & np.isfinite(y_pred)  # persistence can be NaN after long AQI gaps
    y_true, y_pred = y_true[finite], y_pred[finite]
    # R² is undefined for n<2 or constant y (e.g. one origin per city at +168h) -> None (JSON null)
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 and np.var(y_true) > 0 else None
    return {
        "rmse": float(mean_squared_error(y_true, y_pred) ** 0.5),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "r2": r2,
        "n": int(len(y_true)),
    }


def build_regressors():
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())])
    numeric_no_scale = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    cat = Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                    ("onehot", OneHotEncoder(handle_unknown="ignore"))])

    def make(num_pipe, model):
        pre = ColumnTransformer([("num", num_pipe, NUMERIC_FEATURES),
                                 ("cat", cat, CATEGORICAL_FEATURES)])
        return Pipeline([("preprocess", pre), ("model", model)])

    models = {
        "ridge": make(numeric, Ridge(alpha=10.0)),
        "hist_gradient_boosting": make(numeric_no_scale,
                                       HistGradientBoostingRegressor(
                                           max_iter=300, learning_rate=0.06,
                                           max_leaf_nodes=63, random_state=42)),
    }
    try:
        from catboost import CatBoostRegressor
        models["catboost"] = make(numeric_no_scale,
                                  CatBoostRegressor(iterations=500, depth=8, learning_rate=0.05,
                                                    loss_function="RMSE", random_seed=42, verbose=False))
    except ImportError:
        print("CatBoost not installed; skipping it (pip install catboost).")
    return models


def per_city_metrics(test_df, y_pred):
    rows = {}
    for city, idx in test_df.groupby("City").groups.items():
        pos = test_df.index.get_indexer(idx)
        rows[city] = regression_metrics(test_df.loc[idx, TARGET], pd.Series(y_pred).iloc[pos])
    return rows


def train_one_horizon(featured, horizon):
    train, test, cutoff = time_split_forecast(featured)
    y_test = test[TARGET]
    results = {"cutoff": str(cutoff), "train_rows": int(len(train)), "test_rows": int(len(test)),
               "horizon_hours": horizon}

    persistence_pred = (test["AQI_current"].fillna(test["AQI_roll24_mean"])
                        .fillna(test["AQI_roll168_mean"]))
    results["persistence"] = {**regression_metrics(y_test, persistence_pred),
                              "per_city": per_city_metrics(test, persistence_pred.values)}
    print(f"  persistence            RMSE={results['persistence']['rmse']:.1f} "
          f"MAE={results['persistence']['mae']:.1f} R2={results['persistence']['r2']:.3f}")

    best_name, best_pipeline, best_metrics = None, None, None
    for name, pipeline in build_regressors().items():
        pipeline.fit(train[FEATURES], train[TARGET])
        pred = pipeline.predict(test[FEATURES])
        metrics = {**regression_metrics(y_test, pred), "per_city": per_city_metrics(test, pred)}
        results[name] = metrics
        print(f"  {name:<22} RMSE={metrics['rmse']:.1f} MAE={metrics['mae']:.1f} R2={metrics['r2']:.3f}")
        if best_metrics is None or metrics["rmse"] < best_metrics["rmse"]:
            best_name, best_pipeline, best_metrics = name, pipeline, metrics

    results["best_model"] = best_name
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_pipeline, MODEL_DIR / f"forecast_model_h{horizon}.joblib")
    print(f"  BEST: {best_name} -> models_forecast/forecast_model_h{horizon}.joblib")
    return results, best_pipeline


def demo_forecast(featured_with_target_notneeded, pipeline, horizon, city="Delhi"):
    """Forecast from the last available origin hour for a city (uses its weather row)."""
    city_rows = featured_with_target_notneeded[featured_with_target_notneeded["City"] == city]
    last = city_rows.iloc[[-1]]
    predicted = float(pd.Series(pipeline.predict(last[FEATURES])).clip(lower=0).iloc[0])
    target_time = last["target_timestamp"].iloc[0]
    return {
        "city": city, "origin_time": str(last["Timestamp"].iloc[0]),
        "target_time": str(target_time), "current_aqi": float(last["AQI_current"].iloc[0]),
        "predicted_aqi": round(predicted, 1), "predicted_category": category_for_aqi(predicted),
        "horizon_hours": horizon,
    }


def main():
    parser = argparse.ArgumentParser(description="Level-2 hourly AQI forecasting benchmark.")
    parser.add_argument("--horizon", type=int, default=24)
    parser.add_argument("--rebuild", action="store_true", help="re-download CPCB + refetch weather")
    parser.add_argument("--city", default="Delhi", help="city for the demo forecast")
    args = parser.parse_args()

    if HOURLY_CSV.exists() and not args.rebuild:
        print(f"Loading cached dataset {HOURLY_CSV}")
        hourly = pd.read_csv(HOURLY_CSV, parse_dates=["Timestamp"])
    else:
        download_cpcb(RAW_GZ, force=args.rebuild)
        hourly = build_dataset(RAW_GZ)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        hourly.to_csv(HOURLY_CSV, index=False, compression="gzip")
        print(f"Saved {HOURLY_CSV} ({len(hourly)} city-hours)")

    print(f"Cities: {sorted(hourly.City.unique())}")
    print(f"Range: {hourly.Timestamp.min()} .. {hourly.Timestamp.max()} | rows={len(hourly)}")
    print(f"AQI missing %: {hourly['AQI'].isna().mean() * 100:.1f} | weather missing %: "
          f"{hourly['temp_c'].isna().mean() * 100:.1f}")

    featured = add_forecast_features(hourly, horizon=args.horizon)
    print(f"\nHorizon +{args.horizon}h benchmark (test = most recent 20% of timeline):")
    results, best_pipeline = train_one_horizon(featured, args.horizon)

    # Demo forecast needs features without the target requirement; reuse featured rows.
    demo = demo_forecast(featured, best_pipeline, args.horizon, city=args.city)
    results["demo_forecast"] = demo
    print(f"Demo ({args.city}): AQI at {demo['origin_time']} = {demo['current_aqi']:.0f} "
          f"-> predicted {demo['predicted_aqi']} ({demo['predicted_category']}) at {demo['target_time']}")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    metrics_path = MODEL_DIR / "forecast_metrics.json"
    existing = {}
    if metrics_path.exists():
        try:
            existing = json.loads(metrics_path.read_text())
        except json.JSONDecodeError:
            existing = {}
    existing[f"horizon_{args.horizon}h"] = results
    metrics_path.write_text(json.dumps(existing, indent=2))
    print(f"Metrics -> {metrics_path}")


if __name__ == "__main__":
    main()
