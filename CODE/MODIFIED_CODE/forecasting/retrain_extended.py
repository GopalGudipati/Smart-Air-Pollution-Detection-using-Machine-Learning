"""Level-3.6/3.7: evaluate shipped models on the future snapshot week, then
retrain extended models for ALL horizons on the extended measured history.

Segments (all measured CPCB/OpenAQ, concatenated on a continuous hourly grid
per city; the 2024-2025 gap stays NaN and gap origins are excluded from training):
  1. 2017-2023 CPCB hourly (data/hourly_city_aqi_weather.csv.gz)
  2. Jan-2026 CPCB snapshot week (data/hourly_snapshot_extended.csv.gz)
  3. OpenAQ last-14-days segment(s), if ingested
     (data/hourly_openaq_extended.csv.gz, via forecasting.ingest_openaq)

Per horizon the experiment is:
1. FUTURE HOLDOUT: shipped model (trained on targets <= 2022-08-07) applied to
   snapshot-week origins it never saw. Headline honest numbers.
2. RETRAINED EXTENDED MODEL: same CatBoost pipeline refit on every usable
   measured origin. Its snapshot-week metrics are IN-SAMPLE (reported only as
   deployment fit, never as skill). Saved as forecast_model_h{h}_extended.joblib
   and used by /forecast in snapshot mode.

    python -m forecasting.retrain_extended [--horizons 1 24 72 168] [--skip-retrain]

Outputs: models_forecast/forecast_model_h{h}_extended.joblib,
         models_forecast/extended_evaluation.json (by_horizon + back-compat h24 keys)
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
OPENAQ_EXT = BASE / "data" / "hourly_openaq_extended.csv.gz"
ARCHIVE_DIR = BASE / "data" / "archive"  # hourly_openaq_*.csv.gz weekly accumulation (Level 3.17)
MODEL_DIR = BASE / "models_forecast"
OUT_JSON = MODEL_DIR / "extended_evaluation.json"
ALL_HORIZONS = [1, 24, 72, 168]


def load_extended_grid():
    """All measured segments on one continuous hourly grid per city.

    Segment precedence on overlapping timestamps (dedupe keep-first in the
    reindex below): historical CPCB, snapshot week, current OpenAQ window,
    then archived weekly OpenAQ segments (data/archive/hourly_openaq_*.csv.gz).
    The current OpenAQ file therefore wins revisions over older archives.
    """
    hist = pd.read_csv(HOURLY, parse_dates=["Timestamp"])
    snap = pd.read_csv(SNAPSHOT_EXT, parse_dates=["Timestamp"])
    segments = [hist, snap]
    openaq_df = None
    openaq_rows = 0
    if OPENAQ_EXT.exists():
        openaq_df = pd.read_csv(OPENAQ_EXT, parse_dates=["Timestamp"])
        openaq_rows = len(openaq_df)
        segments.append(openaq_df)
    archive_files = sorted(ARCHIVE_DIR.glob("hourly_openaq_*.csv.gz")) if ARCHIVE_DIR.exists() else []
    archive_rows = 0
    for archive_file in archive_files:
        try:
            archive_df = pd.read_csv(archive_file, parse_dates=["Timestamp"])
        except Exception:
            continue
        segments.append(archive_df)
        archive_rows += len(archive_df)
    combined = pd.concat(segments, ignore_index=True)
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
    info = {"snapshot_start": snap["Timestamp"].min(), "snapshot_end": snap["Timestamp"].max(),
            "openaq_segment_rows": openaq_rows,
            "openaq_archive_rows": archive_rows,
            "openaq_archive_files": [f.name for f in archive_files],
            "openaq_start": openaq_df["Timestamp"].min() if openaq_rows else None,
            "openaq_end": openaq_df["Timestamp"].max() if openaq_rows else None,
            "openaq_cities": sorted(openaq_df.City.unique().tolist()) if openaq_rows else []}
    return grid, info


def per_city(test_df, pred):
    rows = {}
    for city, idx in test_df.groupby("City").groups.items():
        pos = test_df.index.get_indexer(idx)
        rows[city] = regression_metrics(test_df.loc[idx, TARGET], pd.Series(pred).iloc[pos])
    return rows


def _holdout_block(featured, shipped, start, end):
    """Shipped-model vs persistence metrics on origins inside [start, end]."""
    if start is None or end is None:
        return None
    sub = featured[(featured["Timestamp"] >= start) & (featured["Timestamp"] <= end) &
                   featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
    if sub.empty:
        return {"n_origins": 0, "origins": [], "shipped_model": None, "persistence": None}
    pred = shipped.predict(sub[FEATURES])
    return {
        "n_origins": int(len(sub)),
        "origins": [str(sub["Timestamp"].min()), str(sub["Timestamp"].max())],
        "shipped_model": {**regression_metrics(sub[TARGET], pred), "per_city": per_city(sub, pred)},
        "persistence": {**regression_metrics(sub[TARGET], sub["AQI_current"]),
                        "per_city": per_city(sub, sub["AQI_current"].values)},
    }


def evaluate_horizon(grid, info, horizon, retrain=True):
    featured = add_forecast_features(grid, horizon=horizon)
    shipped = joblib.load(MODEL_DIR / f"forecast_model_h{horizon}.joblib")
    snap_start, snap_end = info["snapshot_start"], info["snapshot_end"]
    # Snapshot-window origins ONLY (comparable with the Level-3.6 evaluation);
    # the OpenAQ segment is reported as its own separate future holdout.
    holdout = featured[(featured["Timestamp"] >= snap_start) & (featured["Timestamp"] <= snap_end) &
                       featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
    result = {"horizon_hours": horizon,
              "future_holdout_snapshot_week": _holdout_block(featured, shipped, snap_start, snap_end),
              "future_holdout_openaq_segment": _holdout_block(featured, shipped, info.get("openaq_start"), info.get("openaq_end"))}
    fh = result["future_holdout_snapshot_week"]
    if fh["shipped_model"]:
        print(f"  snapshot holdout n={fh['n_origins']}: shipped RMSE={fh['shipped_model']['rmse']:.1f} "
              f"vs persistence RMSE={fh['persistence']['rmse']:.1f}")
    else:
        print("  snapshot holdout: no origins (segment shorter than horizon)")
    oh = result["future_holdout_openaq_segment"]
    if oh and oh["shipped_model"]:
        print(f"  OpenAQ-segment holdout n={oh['n_origins']}: shipped RMSE={oh['shipped_model']['rmse']:.1f} "
              f"vs persistence RMSE={oh['persistence']['rmse']:.1f}")

    if retrain:
        train_all = featured[featured[TARGET].notna() & featured["AQI_current"].notna()].copy()
        pipeline = build_regressors()["catboost"]
        pipeline.fit(train_all[FEATURES], train_all[TARGET])
        out_model = MODEL_DIR / f"forecast_model_h{horizon}_extended.joblib"
        joblib.dump(pipeline, out_model)
        entry = {
            "trained_on_origins": int(len(train_all)), "saved_to": out_model.name,
            "note": "Snapshot-week metrics IN-SAMPLE (that week was in training) -- not a skill estimate.",
        }
        if len(holdout):
            entry["snapshot_week_in_sample_metrics"] = regression_metrics(
                holdout[TARGET], pipeline.predict(holdout[FEATURES]))
        comparisons = {}
        for city in ("Delhi", "Mumbai"):
            # Compare old vs extended at the last *snapshot* origin (same origin as Level 3.6).
            city_feat = featured[(featured.City == city) & (featured["Timestamp"] <= snap_end) &
                                 featured["AQI_current"].notna()]
            if city_feat.empty:
                continue
            last = city_feat.iloc[[-1]]
            comparisons[city] = {
                "origin": str(last["Timestamp"].iloc[0]),
                "current_aqi": float(last["AQI_current"].iloc[0]),
                "shipped_model_pred": round(float(shipped.predict(last[FEATURES])[0]), 1),
                "extended_model_pred": round(float(pipeline.predict(last[FEATURES])[0]), 1),
                "extended_category": category_for_aqi(float(pipeline.predict(last[FEATURES])[0])),
            }
        entry["origin_forecast_comparison"] = comparisons
        result["retrained_extended_model"] = entry
        print(f"  retrained on {len(train_all)} origins -> {out_model.name}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Extended-history evaluation + retrain, all horizons.")
    parser.add_argument("--horizons", type=int, nargs="+", default=ALL_HORIZONS)
    parser.add_argument("--skip-retrain", action="store_true")
    args = parser.parse_args()

    grid, info = load_extended_grid()
    print(f"Extended grid: {len(grid)} rows | snapshot {info['snapshot_start']} .. {info['snapshot_end']} "
          f"| OpenAQ segment rows: {info['openaq_segment_rows']} | AQI missing (gap): {grid.AQI.isna().mean() * 100:.1f}%")

    by_horizon = {}
    for horizon in args.horizons:
        print(f"\nHorizon +{horizon}h:")
        by_horizon[str(horizon)] = evaluate_horizon(grid, info, horizon,
                                                    retrain=not args.skip_retrain)

    results = {"by_horizon": by_horizon,
               "segments": {"snapshot": [str(info["snapshot_start"]), str(info["snapshot_end"])],
                            "openaq_rows": info["openaq_segment_rows"],
                            "openaq_archive_rows": info.get("openaq_archive_rows", 0),
                            "openaq_archive_files": info.get("openaq_archive_files", []),
                            "openaq_cities": info.get("openaq_cities", []),
                            "openaq_range": [str(info["openaq_start"]), str(info["openaq_end"])]
                            if info.get("openaq_start") is not None else None}}
    # Back-compatible top-level keys for the +24h results (notebook 05 reads these).
    if "24" in by_horizon:
        h24 = by_horizon["24"]
        results["future_holdout_snapshot_week"] = h24["future_holdout_snapshot_week"]
        if "retrained_extended_model" in h24:
            results["retrained_extended_model"] = h24["retrained_extended_model"]
            results["origin_forecast_comparison"] = h24["retrained_extended_model"].get("origin_forecast_comparison", {})
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(results, indent=2))
    print(f"\nWrote {OUT_JSON}")


if __name__ == "__main__":
    main()
