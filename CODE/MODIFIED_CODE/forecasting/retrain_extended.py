"""Level-3.6a: evaluate the Level-2 model on the future snapshot week, then
retrain on the extended measured history (2017-2023 + Jan-2026 snapshot week).

Experiment design (honest, no leakage in the headline number):
1. FUTURE HOLDOUT: the shipped Level-2 +24h model was trained only on origins
   with target_time <= 2022-08-07. Applying it to snapshot-week origins
   (2025-12-25..2026-01-01, measured CPCB) is a genuine future test.
   Caveat: snapshot origins in the first ~24h have some lag/rolling features
   imputed (the preceding 2 years are a data gap), which the pipeline handles.
2. RETRAINED EXTENDED MODEL: same CatBoost pipeline refit on every usable
   measured origin (2017-2023 segment + snapshot segment; gap origins with no
   current AQI excluded). Its snapshot-week metrics are IN-SAMPLE and are
   reported only to show the deployment model's fit to the newest regime --
   they are not evidence of forecast skill. Its value is as the updated
   deployment model once newer weeks exist to validate against.

    python -m forecasting.retrain_extended
        [--skip-retrain]   # evaluation only

Outputs: models_forecast/forecast_model_h24_extended.joblib,
         models_forecast/extended_evaluation.json
"""
import argparse
import json
from pathlib import Path

import joblib
import pandas as pd

from forecasting.features import FEATURES, TARGET, add_forecast_features, category_for_aqi
from forecasting.train_forecast import build_regressors, regression_metrics

BASE = Path(__file__).resolve().parent.parent
HOURLY = BASE / "data" / "hourly_city_aqi_weather.csv.gz"
SNAPSHOT_EXT = BASE / "data" / "hourly_snapshot_extended.csv.gz"
H24_MODEL = BASE / "models_forecast" / "forecast_model_h24.joblib"
OUT_MODEL = BASE / "models_forecast" / "forecast_model_h24_extended.joblib"
OUT_JSON = BASE / "models_forecast" / "extended_evaluation.json"


def load_extended_grid():
    """2017-2023 hourly + snapshot week on one continuous hourly grid per city."""
    hist = pd.read_csv(HOURLY, parse_dates=["Timestamp"])
    snap = pd.read_csv(SNAPSHOT_EXT, parse_dates=["Timestamp"])
    combined = pd.concat([hist, snap], ignore_index=True)
    frames = []
    for city, grp in combined.groupby("City"):
        full = pd.date_range(grp["Timestamp"].min(), grp["Timestamp"].max(), freq="h")
        series = grp.set_index("Timestamp").sort_index()
        series = series[~series.index.duplicated(keep="first")].reindex(full)
        series.index.name = "Timestamp"
        out = series.reset_index()
        out["City"] = city
        frames.append(out)
    grid = pd.concat(frames, ignore_index=True).sort_values(["City", "Timestamp"])
    return grid, snap["Timestamp"].min(), snap["Timestamp"].max()


def per_city(test_df, pred):
    rows = {}
    for city, idx in test_df.groupby("City").groups.items():
        pos = test_df.index.get_indexer(idx)
        rows[city] = regression_metrics(test_df.loc[idx, TARGET], pd.Series(pred).iloc[pos])
    return rows


def main():
    parser = argparse.ArgumentParser(description="Extended-history evaluation + retrain (Level 3.6a).")
    parser.add_argument("--skip-retrain", action="store_true")
    args = parser.parse_args()

    grid, snap_start, snap_end = load_extended_grid()
    print(f"Extended grid: {len(grid)} rows | snapshot segment {snap_start} .. {snap_end} "
          f"| gap rows (AQI NaN): {grid.AQI.isna().mean() * 100:.1f}%")
    featured = add_forecast_features(grid, horizon=24)

    # --- 1. Future holdout: shipped model on snapshot-week origins ---
    holdout = featured[(featured["Timestamp"] >= snap_start) &
                       featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
    shipped = joblib.load(H24_MODEL)
    pred_holdout = shipped.predict(holdout[FEATURES])
    persistence = holdout["AQI_current"]
    holdout_results = {
        "n_origins": int(len(holdout)),
        "origins": [str(snap_start), str(holdout["Timestamp"].max())],
        "shipped_model": {**regression_metrics(holdout[TARGET], pred_holdout),
                          "per_city": per_city(holdout, pred_holdout)},
        "persistence": {**regression_metrics(holdout[TARGET], persistence),
                        "per_city": per_city(holdout, persistence.values)},
    }
    print(f"\nFUTURE HOLDOUT (shipped model, snapshot week, n={len(holdout)}):")
    print(f"  shipped CatBoost RMSE={holdout_results['shipped_model']['rmse']:.1f} "
          f"MAE={holdout_results['shipped_model']['mae']:.1f} R2={holdout_results['shipped_model']['r2']:.3f}")
    print(f"  persistence      RMSE={holdout_results['persistence']['rmse']:.1f} "
          f"MAE={holdout_results['persistence']['mae']:.1f} R2={holdout_results['persistence']['r2']:.3f}")

    # --- 2. Retrain on all usable measured origins ---
    results = {"future_holdout_snapshot_week": holdout_results,
               "snapshot_segment": [str(snap_start), str(snap_end)]}
    if not args.skip_retrain:
        train_all = featured[featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
        pipeline = build_regressors()["catboost"]
        pipeline.fit(train_all[FEATURES], train_all[TARGET])
        OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, OUT_MODEL)
        pred_snap_in = pipeline.predict(holdout[FEATURES])
        results["retrained_extended_model"] = {
            "trained_on_origins": int(len(train_all)),
            "saved_to": OUT_MODEL.name,
            "snapshot_week_in_sample_metrics": regression_metrics(holdout[TARGET], pred_snap_in),
            "note": "IN-SAMPLE for the snapshot week (it was in training) -- not a forecast-skill estimate.",
        }
        print(f"\nRETRAINED extended model on {len(train_all)} origins -> {OUT_MODEL.name}")
        print(f"  snapshot-week in-sample RMSE={results['retrained_extended_model']['snapshot_week_in_sample_metrics']['rmse']:.1f} "
              "(in-sample, see note)")
        # Origin forecasts for Delhi/Mumbai from the last snapshot hour, old vs extended.
        comparisons = {}
        for city in ("Delhi", "Mumbai"):
            city_feat = featured[(featured.City == city) & featured["AQI_current"].notna()]
            last = city_feat.iloc[[-1]]
            old_pred = float(shipped.predict(last[FEATURES])[0])
            new_pred = float(pipeline.predict(last[FEATURES])[0])
            comparisons[city] = {
                "origin": str(last["Timestamp"].iloc[0]),
                "current_aqi": float(last["AQI_current"].iloc[0]),
                "shipped_model_pred_24h": round(old_pred, 1),
                "extended_model_pred_24h": round(new_pred, 1),
                "extended_category": category_for_aqi(new_pred),
            }
            print(f"  {city}: current {comparisons[city]['current_aqi']:.0f} | shipped +24h {old_pred:.1f} "
                  f"| extended +24h {new_pred:.1f} ({comparisons[city]['extended_category']})")
        results["origin_forecast_comparison"] = comparisons

    OUT_JSON.write_text(json.dumps(results, indent=2))
    print(f"\nWrote {OUT_JSON}")


if __name__ == "__main__":
    main()
