"""Level 3.50: pooled city-blind forecasters for all training cities + snapshot origins.

Grids (segment precedence/dedupe mirrors forecasting.retrain_extended.load_extended_grid):
  base  data/hourly_allcities.csv.gz  (130 cities, 2017-2023, AQI only)
  ext   base + snapshot week (283 cities; ERA5 weather rows for the 10 coordinate
        cities via data/hourly_snapshot_extended.csv.gz, AQI-only rows for the rest)
        + current OpenAQ segment + archived weekly OpenAQ segments (10 cities)

Per horizon (1/24/72/168) trains, as Pipeline(ColumnTransformer(numeric-only,
remainder="drop") + CatBoost) so serving keeps feeding FEATURES frames:
  point_base   fit on the pooled time-split train part (honest test metrics recorded)
  point_ext    fit on all usable ext-grid origins (incl. snapshot week)
  q10/q90_ext  quantile losses on the ext grid (serving intervals prefer _extended)
Weather-free by design (Level 3.50 pivot): the weather-feature gate evaluation showed
dropping weather costs <=2.4% RMSE (see README_LEVEL350), and it removes the ERA5
dependency whose archive API rate-limited the first dataset build for hours.
Saved to staging names (forecast_model_h{h}_pooled.joblib, _pooled_extended,
_q{10,90}_pooled_extended) -- deployment (backup + rename to canonical) is a separate
explicit step so the shipped city-aware models stay intact until reviewed.

Each horizon runs in its own subprocess (parent spawns `--horizon N`): the 8.2M-row
ext grid plus per-horizon feature builds exhaust host memory if accumulated across
horizons in one process (observed silent OOM death at +72h, Level 3.50). Completed
horizons are checkpointed into the result JSON after each one and skipped on re-run.

    python -m forecasting.train_forecast_allcities [--skip-ext-quantiles] [--force] [--deploy]
    python -m forecasting.train_forecast_allcities --horizon 24   (single-horizon child)
"""
import argparse
import gc
import json
import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.pipeline import Pipeline

from forecasting.cities import FORECAST_CITIES, SNAPSHOT_CITIES
from forecasting.features import (
    FEATURES,
    NUMERIC_FEATURES,
    WEATHER_COLUMNS,
    add_forecast_features,
    time_split_forecast,
)
from forecasting.live_forecast import snapshot_city_hourly_aqi

# Weather-free feature set: numeric forecast features minus weather columns and
# weather rolling means (AQI lags/rolling + calendar only — see module docstring).
WX_FREE_FEATURES = [c for c in NUMERIC_FEATURES
                    if c not in WEATHER_COLUMNS
                    and c not in ("wind_speed_roll24_mean", "temp_roll24_mean", "humidity_roll24_mean")]

BASE = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE / "models_forecast"
ALLCITIES = BASE / "data" / "hourly_allcities.csv.gz"
SNAPSHOT_EXT = BASE / "data" / "hourly_snapshot_extended.csv.gz"
OPENAQ_EXT = BASE / "data" / "hourly_openaq_extended.csv.gz"
ARCHIVE_DIR = BASE / "data" / "archive"
OUT_JSON = MODEL_DIR / "forecast_allcities_evaluation.json"
HORIZONS = (1, 24, 72, 168)


def build_pooled_pipeline(loss_function="RMSE"):
    """Mirror train_forecast's CatBoost (500 iters, depth 8, lr 0.05) minus City + weather features."""
    from catboost import CatBoostRegressor

    numeric = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    preprocess = ColumnTransformer([("num", numeric, WX_FREE_FEATURES)], remainder="drop")
    model = CatBoostRegressor(iterations=500, depth=8, learning_rate=0.05,
                              loss_function=loss_function, random_seed=42, verbose=False)
    return Pipeline([("preprocess", preprocess), ("model", model)])


def _deploy_staged(horizons=None):
    """Deploy staged pooled models to canonical serving names (Level 3.51).

    Backs up each canonical city-aware file to *_cityaware_backup.joblib the FIRST
    time only (later weekly deploys never overwrite the original backup), then
    copies staging -> canonical. Returns the deployed canonical filenames.
    """
    import shutil

    deployed = []
    for h in (horizons or HORIZONS):
        pairs = [
            (f"forecast_model_h{h}_pooled.joblib", f"forecast_model_h{h}.joblib"),
            (f"forecast_model_h{h}_pooled_extended.joblib", f"forecast_model_h{h}_extended.joblib"),
            (f"forecast_model_h{h}_q10_pooled_extended.joblib", f"forecast_model_h{h}_q10_extended.joblib"),
            (f"forecast_model_h{h}_q90_pooled_extended.joblib", f"forecast_model_h{h}_q90_extended.joblib"),
        ]
        for staging_name, canonical_name in pairs:
            staging = MODEL_DIR / staging_name
            canonical = MODEL_DIR / canonical_name
            if not staging.exists():
                raise FileNotFoundError(f"staging model missing: {staging}")
            backup = MODEL_DIR / (canonical.stem + "_cityaware_backup.joblib")
            if canonical.exists() and not backup.exists():
                shutil.copyfile(canonical, backup)
            shutil.copyfile(staging, canonical)
            deployed.append(canonical_name)
    return deployed


def _reindex_grid(combined):
    """Per-city complete hourly grid, dedupe keep-first (retrain_extended precedence)."""
    frames = []
    for city, grp in combined.groupby("City"):
        full = pd.date_range(grp["Timestamp"].min(), grp["Timestamp"].max(), freq="h")
        series = grp.set_index("Timestamp").sort_index()
        series = series[~series.index.duplicated(keep="first")].reindex(full)
        series.index.name = "Timestamp"
        out = series.reset_index()
        out["City"] = city
        frames.append(out)
    return pd.concat(frames, ignore_index=True).sort_values(["City", "Timestamp"])


def load_snapshot_allcities(snapshot_df):
    """Snapshot-week hourly AQI for all 283 snapshot cities.

    Coordinate cities reuse the committed ERA5-backed hourly_snapshot_extended file;
    other cities contribute AQI-only rows (weather features are dropped by the
    pooled pipeline, and add_forecast_features fills them as NA downstream).
    """
    frames = [pd.read_csv(SNAPSHOT_EXT, parse_dates=["Timestamp"])]
    for city in SNAPSHOT_CITIES:
        if city in FORECAST_CITIES:
            continue
        aqi = snapshot_city_hourly_aqi(snapshot_df, city)
        if aqi.empty:
            continue
        frames.append(aqi)
    return _reindex_grid(pd.concat(frames, ignore_index=True))


def load_ext_grid(base, snapshot_df):
    snap = load_snapshot_allcities(snapshot_df)
    segments = [base, snap]
    if OPENAQ_EXT.exists():
        segments.append(pd.read_csv(OPENAQ_EXT, parse_dates=["Timestamp"]))
    if ARCHIVE_DIR.exists():
        for archive_file in sorted(ARCHIVE_DIR.glob("hourly_openaq_*.csv.gz")):
            try:
                segments.append(pd.read_csv(archive_file, parse_dates=["Timestamp"]))
            except Exception:
                continue
    return _reindex_grid(pd.concat(segments, ignore_index=True)), snap


def _rmse_r2(y, p):
    return {"rmse": float(np.sqrt(mean_squared_error(y, p))), "r2": float(r2_score(y, p))}


def _downcast32(frame):
    for col in frame.select_dtypes(include="float64").columns:
        frame[col] = frame[col].astype("float32")
    return frame


def _staging_files(horizon, skip_quantiles):
    need = [MODEL_DIR / f"forecast_model_h{horizon}_pooled.joblib",
            MODEL_DIR / f"forecast_model_h{horizon}_pooled_extended.joblib"]
    if not skip_quantiles:
        need += [MODEL_DIR / f"forecast_model_h{horizon}_q10_pooled_extended.joblib",
                 MODEL_DIR / f"forecast_model_h{horizon}_q90_pooled_extended.joblib"]
    return need


def _load_results():
    if OUT_JSON.exists():
        try:
            return json.loads(OUT_JSON.read_text()).get("by_horizon", {})
        except Exception:
            return {}
    return {}


def _write_results(results, base, ext, snap_start, snap_end):
    payload = {
        "by_horizon": results,
        "base_grid": {"rows": int(len(base)), "cities": int(base["City"].nunique()),
                      "range": [str(base["Timestamp"].min()), str(base["Timestamp"].max())]},
        "ext_grid_rows": int(len(ext)),
        "snapshot_week": [str(snap_start), str(snap_end)],
        "note": "Pooled city-blind models (numeric features only) staged as *_pooled*.joblib; "
                "deployment (backup + rename to canonical) is a separate explicit step. "
                "Time-split metrics are pooled-130-city test rows vs shipped 10-city "
                "city-aware metrics (different pools -- see README_LEVEL350). Snapshot-week "
                "ext metrics are in-sample for both ext variants.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))


def _train_one(horizon, base, ext, snap_start, snap_end, shipped_metrics, skip_quantiles):
    print(f"=== horizon +{horizon}h ===", flush=True)
    fb = _downcast32(add_forecast_features(base, horizon=horizon))
    train, test, cutoff = time_split_forecast(fb)
    point_base = build_pooled_pipeline()
    point_base.fit(train[FEATURES], train["AQI_target"])
    pred = np.clip(point_base.predict(test[FEATURES]), 0, None)
    base_metrics = _rmse_r2(test["AQI_target"], pred)
    shipped = shipped_metrics[f"horizon_{horizon}h"]["catboost"]
    print(f"  time-split blind RMSE={base_metrics['rmse']:.1f} R2={base_metrics['r2']:.3f} "
          f"(shipped 10-city RMSE={shipped['rmse']:.1f} R2={shipped['r2']:.3f})", flush=True)
    joblib.dump(point_base, MODEL_DIR / f"forecast_model_h{horizon}_pooled.joblib")
    cutoff_str, train_rows, test_rows = str(cutoff), int(len(train)), int(len(test))
    del fb, train, test, pred, point_base
    gc.collect()

    fe = _downcast32(add_forecast_features(ext, horizon=horizon))
    usable = fe[fe["AQI_target"].notna()]
    point_ext = build_pooled_pipeline()
    point_ext.fit(usable[FEATURES], usable["AQI_target"])
    joblib.dump(point_ext, MODEL_DIR / f"forecast_model_h{horizon}_pooled_extended.joblib")
    print(f"  ext point trained on {len(usable)} origins", flush=True)

    quantiles = {}
    if not skip_quantiles:
        for qname, alpha in (("q10", 0.1), ("q90", 0.9)):
            qmodel = build_pooled_pipeline(loss_function=f"Quantile:alpha={alpha}")
            qmodel.fit(usable[FEATURES], usable["AQI_target"])
            joblib.dump(qmodel, MODEL_DIR / f"forecast_model_h{horizon}_{qname}_pooled_extended.joblib")
            quantiles[qname] = f"forecast_model_h{horizon}_{qname}_pooled_extended.joblib"
            print(f"  ext {qname} trained", flush=True)
            del qmodel
            gc.collect()

    entry = {
        "time_split": {"cutoff": cutoff_str, "train_rows": train_rows,
                       "test_rows": test_rows, "city_blind": base_metrics,
                       "shipped_10city": {"rmse": shipped["rmse"], "r2": shipped["r2"]}},
        "ext_origins": int(len(usable)),
        "quantile_files": quantiles,
    }
    if horizon == 24:
        # Prospective-style snapshot-week origins (10 forecast cities): pooled-ext vs
        # shipped-ext vs shipped-base. Ext models saw the snapshot week (in-sample
        # for both ext variants; shipped-base is the true future holdout reference).
        origins = fe[(fe["City"].isin(FORECAST_CITIES))
                     & (fe["Timestamp"] >= snap_start) & (fe["Timestamp"] <= snap_end)
                     & fe["AQI_target"].notna()]
        entry["snapshot_week_origins"] = int(len(origins))
        for label, model in (
            ("pooled_extended", point_ext),
            ("shipped_extended", joblib.load(MODEL_DIR / "forecast_model_h24_extended.joblib")),
            ("shipped_base", joblib.load(MODEL_DIR / "forecast_model_h24.joblib")),
        ):
            p = np.clip(model.predict(origins[FEATURES]), 0, None)
            # NOTE: shipped models consume FEATURES identically (City one-hot inside).
            entry[f"snapshot_week_{label}"] = _rmse_r2(origins["AQI_target"], p)
        print(f"  snapshot-week +24h RMSE: pooled-ext={entry['snapshot_week_pooled_extended']['rmse']:.1f} "
              f"shipped-ext={entry['snapshot_week_shipped_extended']['rmse']:.1f} "
              f"shipped-base={entry['snapshot_week_shipped_base']['rmse']:.1f} "
              f"(n={len(origins)})", flush=True)
    return entry


def _load_grids():
    from forecasting import live as live_mod

    print("Loading base grid (all training cities) ...", flush=True)
    base = pd.read_csv(ALLCITIES, parse_dates=["Timestamp"])
    print(f"base rows={len(base)} cities={base['City'].nunique()} "
          f"{base['Timestamp'].min()} -> {base['Timestamp'].max()}", flush=True)
    print("Building ext grid (snapshot 283 cities + OpenAQ) ...", flush=True)
    ext, snap = load_ext_grid(base, live_mod.load_snapshot())
    snap_start, snap_end = snap["Timestamp"].min(), snap["Timestamp"].max()
    print(f"ext rows={len(ext)} cities={ext['City'].nunique()} snapshot {snap_start} -> {snap_end}", flush=True)
    return base, ext, snap_start, snap_end


def main():
    parser = argparse.ArgumentParser(description="Pooled city-blind forecast training (Level 3.50).")
    parser.add_argument("--skip-ext-quantiles", action="store_true",
                        help="skip q10/q90 extended-quantile training (faster smoke runs)")
    parser.add_argument("--force", action="store_true",
                        help="retrain horizons even if staging files + result JSON exist")
    parser.add_argument("--horizon", type=int, default=None,
                        help="train a single horizon in this process (subprocess isolation)")
    parser.add_argument("--deploy", action="store_true",
                        help="after training, deploy staging models to canonical names "
                             "(backup-once semantics; see _deploy_staged)")
    args = parser.parse_args()

    if args.horizon is not None:
        base, ext, snap_start, snap_end = _load_grids()
        shipped_metrics = json.loads((MODEL_DIR / "forecast_metrics.json").read_text())
        entry = _train_one(args.horizon, base, ext, snap_start, snap_end,
                           shipped_metrics, args.skip_ext_quantiles)
        results = _load_results()
        results[str(args.horizon)] = entry
        _write_results(results, base, ext, snap_start, snap_end)
        print(f"Wrote {OUT_JSON} (horizon {args.horizon} merged)", flush=True)
        if args.deploy:
            print(f"deployed: {_deploy_staged([args.horizon])}", flush=True)
        return 0

    results = {} if args.force else _load_results()
    for horizon in HORIZONS:
        if not args.force and str(horizon) in results and all(
                p.exists() for p in _staging_files(horizon, args.skip_ext_quantiles)):
            print(f"=== horizon +{horizon}h === already done, skipping (resume)", flush=True)
            continue
        cmd = [sys.executable, "-m", "forecasting.train_forecast_allcities", "--horizon", str(horizon)]
        if args.skip_ext_quantiles:
            cmd.append("--skip-ext-quantiles")
        print(f"spawning child: {' '.join(cmd)}", flush=True)
        subprocess.run(cmd, check=True)
    if args.deploy:
        print(f"deployed pooled models: {_deploy_staged()}", flush=True)
    print(f"Wrote {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
