"""Level 3.53: prospective-style skill audit of pooled forecasts by city group.

The pooled ext models (Level 3.50) were trained including the snapshot week, so
snapshot-week scores are in-sample diagnostics — but they are the only direct
evidence for the 153 snapshot-only cities (never in any training set as cities,
though their snapshot-week rows ARE in the pooled ext training grid via the
snapshot segment). This script measures, per city group (core-10 forecast cities,
other training cities, snapshot-only cities):
  - blended (+24h) RMSE of the deployed pooled-extended model on snapshot origins,
  - interval coverage of the deployed extended quantiles (in-sample diagnostic),
  - for the core 10 only: shipped city-aware BASE model RMSE on the same origins
    (the true future-holdout reference, trained pre-2023) for scale.

Origins are every hour of the snapshot week whose +24h target is observed.
Writes models_forecast/snapshot_skill_evaluation.json.

    python -m forecasting.evaluate_snapshot_skill
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from forecasting.blend import BlendedForecaster, blend_interval
from forecasting.cities import FORECAST_CITIES, SNAPSHOT_CITIES, TRAINING_CITIES
from forecasting.features import FEATURES, add_forecast_features
from forecasting.live_forecast import snapshot_city_hourly_aqi, snapshot_weather_hourly

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"
SNAPSHOT_EXT = BASE / "data" / "hourly_snapshot_extended.csv.gz"
OUT_JSON = MODEL_DIR / "snapshot_skill_evaluation.json"
HORIZON = 24


def _frame_for_city(city, snapshot_df, core10_frames):
    if city in core10_frames:
        return core10_frames[city]
    # Non-coordinate cities: snapshot AQI + snapshot-met weather (no network).
    aqi = snapshot_city_hourly_aqi(snapshot_df, city)
    if aqi.empty:
        return aqi
    weather = snapshot_weather_hourly(snapshot_df, city)
    return aqi.merge(weather, on=["City", "Timestamp"], how="left")


def main():
    from forecasting import live as live_mod

    snapshot_df = live_mod.load_snapshot()
    core10 = pd.read_csv(SNAPSHOT_EXT, parse_dates=["Timestamp"])
    core10_frames = {c: g.reset_index(drop=True) for c, g in core10.groupby("City")}
    snap_start = snapshot_df["Timestamp"].min().tz_localize(None)
    snap_end = snapshot_df["Timestamp"].max().tz_localize(None)

    pooled_ext = joblib.load(MODEL_DIR / f"forecast_model_h{HORIZON}_extended.joblib")
    shipped_base = joblib.load(MODEL_DIR / f"forecast_model_h{HORIZON}_cityaware_backup.joblib")
    q10 = joblib.load(MODEL_DIR / f"forecast_model_h{HORIZON}_q10_extended.joblib")
    q90 = joblib.load(MODEL_DIR / f"forecast_model_h{HORIZON}_q90_extended.joblib")

    groups = {
        "core10": sorted(FORECAST_CITIES),
        "training_other": sorted(set(TRAINING_CITIES) - set(FORECAST_CITIES)),
        "snapshot_only": sorted(set(SNAPSHOT_CITIES) - set(TRAINING_CITIES)),
    }
    results = {}
    for gname, cities in groups.items():
        sq_err, persist_err, cover_hits, widths, n_origins, per_city_rmse = 0.0, 0.0, 0, [], 0, {}
        for city in cities:
            frame = _frame_for_city(city, snapshot_df, core10_frames)
            if frame.empty:
                continue
            featured = add_forecast_features(frame, horizon=HORIZON)
            origins = featured[(featured["Timestamp"] >= snap_start)
                               & (featured["Timestamp"] <= snap_end)
                               & featured["AQI_target"].notna()]
            if origins.empty:
                continue
            blended = BlendedForecaster(pooled_ext, alpha=0.5)
            point = np.clip(blended.predict(origins[FEATURES]), 0, None)
            target = origins["AQI_target"].to_numpy(dtype=float)
            sq_err += float(((point - target) ** 2).sum())
            persist_err += float(((origins["AQI_current"].to_numpy(dtype=float) - target) ** 2).sum())
            per_city_rmse[city] = float(np.sqrt(np.mean((point - target) ** 2)))
            lo_hi = [blend_interval(float(c), float(a), float(b), alpha=1.0, point=float(p))
                     for c, a, b, p in zip(origins["AQI_current"], q10.predict(origins[FEATURES]),
                                           q90.predict(origins[FEATURES]), point)]
            cover_hits += int(sum(1 for (lo, hi), t in zip(lo_hi, target) if lo <= t <= hi))
            widths += [hi - lo for lo, hi in lo_hi]
            n_origins += len(origins)
        entry = {
            "cities_evaluated": int(len(per_city_rmse)),
            "origins": int(n_origins),
            "pooled_ext_rmse": float(np.sqrt(sq_err / n_origins)) if n_origins else None,
            "persistence_rmse": float(np.sqrt(persist_err / n_origins)) if n_origins else None,
            "median_per_city_rmse": float(np.median(list(per_city_rmse.values()))) if per_city_rmse else None,
            "ext_interval_coverage_insample": float(cover_hits / n_origins) if n_origins else None,
            "mean_interval_width": float(np.mean(widths)) if widths else None,
        }
        results[gname] = entry
        print(f"{gname}: cities={entry['cities_evaluated']} origins={n_origins} "
              f"pooled-ext RMSE={entry['pooled_ext_rmse']:.1f} persistence={entry['persistence_rmse']:.1f} "
              f"median-city={entry['median_per_city_rmse']:.1f} "
              f"coverage(insample)={entry['ext_interval_coverage_insample']:.3f}", flush=True)

    # Shipped city-aware BASE reference on the same core-10 origins (true holdout).
    shipped_ref = {}
    sq_err, n0 = 0.0, 0
    for city in FORECAST_CITIES:
        featured = add_forecast_features(core10_frames[city], horizon=HORIZON)
        origins = featured[(featured["Timestamp"] >= snap_start)
                           & (featured["Timestamp"] <= snap_end)
                           & featured["AQI_target"].notna()]
        if origins.empty:
            continue
        blended = BlendedForecaster(shipped_base, alpha=0.5)
        # NOTE: shipped base point models were served blended too? No -- shipped-base
        # reference in retrain_extended is the RAW model (alpha=1). Use raw here.
        point_raw = np.clip(shipped_base.predict(origins[FEATURES]), 0, None)
        point_blended = np.clip(blended.predict(origins[FEATURES]), 0, None)
        target = origins["AQI_target"].to_numpy(dtype=float)
        if city == "Delhi":
            shipped_ref["delhi_raw_rmse"] = float(np.sqrt(np.mean((point_raw - target) ** 2)))
            shipped_ref["delhi_blended_rmse"] = float(np.sqrt(np.mean((point_blended - target) ** 2)))
        sq_err += float(((point_raw - target) ** 2).sum())
        n0 += len(origins)
    shipped_ref["core10_pooled_raw_rmse"] = float(np.sqrt(sq_err / n0)) if n0 else None
    print(f"core10 shipped-base (raw, pooled origins) RMSE={shipped_ref['core10_pooled_raw_rmse']:.1f} "
          f"blended-reference note: see per-city Delhi values in JSON", flush=True)

    payload = {
        "horizon_hours": HORIZON,
        "snapshot_week": [str(snap_start), str(snap_end)],
        "groups": {g: results[g] for g in ("core10", "training_other", "snapshot_only")},
        "core10_shipped_base_reference": shipped_ref,
        "note": "Pooled-ext and ext-quantile scores on the snapshot week are IN-SAMPLE "
                "(ext training includes the snapshot week) -- fit diagnostics, not skill "
                "estimates, for every group. The shipped city-aware BASE model on core-10 "
                "origins is the only true future-holdout reference here. Snapshot-only "
                "cities were never training cities, but their snapshot-week rows ARE in "
                "the pooled ext training grid -- so their scores are in-sample too; treat "
                "group gaps as relative diagnostics, not prospective skill.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
