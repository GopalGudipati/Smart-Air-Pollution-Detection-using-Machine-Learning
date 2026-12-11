"""Level-3.28 prospective validation: shipped vs extended-candidate Level-1 models.

Segment: data/station_hourly_Delhi.csv.gz -- OpenAQ per-location hourly pollutants,
Delhi, 2026-11-26..2026-12-10 (30 locations). NEITHER model trained on it (shipped:
2015-19 daily only; candidate: 2015-19 daily + Jan-2026 CPCB snapshot week), so this is
a genuine prospective holdout for both -- unlike the candidate's in-sample snapshot
metric (level1_extended_evaluation.json: 0.9125 in-sample vs shipped 0.775 holdout).

Station-day medians (PM2.5 must have >= MIN_PM25_HOURS hourly obs) -> NAQI labels via
aqi.compute_aqi; features are ml_pipeline.FEATURES (unmeasured pollutants NO/NOx/NH3/
Benzene/Toluene/Xylene are NaN -> each pipeline median-imputes; both models see
identical inputs, so the comparison is fair even if absolute scores are depressed).

Decision rule (fixed before seeing results): deploy the candidate only if its
prospective accuracy AND macro-F1 both beat the shipped model by >= 0.02; else keep
the shipped model. Caveats: Delhi only; station-days within a date are correlated
(effective n < rows); one winter fortnight; 6 of 12 pollutants measured.

    python -m forecasting.level1_prospective_evaluation              # Delhi segment (Level 3.28)
    python -m forecasting.level1_prospective_evaluation --multicity  # all station files pooled (Level 3.30)
Writes models/level1_prospective_evaluation.json (+ *_multicity_ variant) and prints the verdict.
"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support

from aqi import CATEGORIES, compute_aqi
from ml_pipeline import FEATURES

BASE = Path(__file__).resolve().parent.parent
STATION_FILE = BASE / "data" / "station_hourly_Delhi.csv.gz"
SHIPPED = BASE / "models" / "model.joblib"
CANDIDATE = BASE / "models" / "model_extended.joblib"
OUT_JSON = BASE / "models" / "level1_prospective_evaluation.json"

POLLUTANT_PARAMS = ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
                    "Benzene", "Toluene", "Xylene"]
MIN_PM25_HOURS = 6
DEPLOY_MARGIN = 0.02


def station_day_frame(long_df):
    """Long per-location hourly pollutants -> one row per station-day with FEATURES + TARGET.

    CO unit guard: the station file stores CO in mg/m3 (daily medians ~2). If a future
    file arrives in ug/m3 (median CO > 50), values are divided by 1000 so that
    aqi.compute_aqi (which expects mg/m3 for CO) stays correct.
    """
    df = long_df.copy()
    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
    df["date"] = df["Timestamp"].dt.floor("D")
    wide = df.pivot_table(index=["location_id", "Timestamp"], columns="parameter",
                          values="value_ugm3", aggfunc="median").reset_index()
    wide["date"] = wide["Timestamp"].dt.floor("D")
    daily = (wide.groupby(["location_id", "date"], as_index=False)
             .median(numeric_only=True))
    pm25_counts = (df[df["parameter"] == "PM2.5"]
                   .groupby(["location_id", "date"]).size().rename("pm25_hours").reset_index())
    daily = daily.merge(pm25_counts, on=["location_id", "date"], how="left")
    daily = daily[daily["pm25_hours"] >= MIN_PM25_HOURS].reset_index(drop=True)
    if "CO" in daily.columns and daily["CO"].median() > 50:
        daily["CO"] = daily["CO"] / 1000.0  # ug/m3 -> mg/m3 for NAQI/features
    for col in POLLUTANT_PARAMS:
        if col not in daily.columns:
            daily[col] = np.nan
    # City per row: from the file's own `city` column when present (multi-city files,
    # Level 3.30); the Delhi-only station file predates it in some synthetic frames,
    # so fall back to Delhi (the only city that file can contain).
    if "city" in df.columns:
        daily["City"] = daily["location_id"].map(df.groupby("location_id")["city"].first())
    else:
        daily["City"] = "Delhi"
    daily["month"] = daily["date"].dt.month
    try:
        daily["dayofweek"] = daily["date"].dt.day_of_week
    except AttributeError:  # pandas < 2.2
        daily["dayofweek"] = daily["date"].dt.dayofweek
    labels = daily.apply(compute_aqi, axis=1, result_type="expand")
    labels.columns = ["AQI", "TARGET", "AQI_Category_Name", "Dominant_Pollutant"]
    daily = pd.concat([daily.reset_index(drop=True), labels], axis=1)
    return daily[daily["TARGET"].notna()].reset_index(drop=True)


def score_predictions(y_true, y_pred):
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    _, _, per_class_f1, support = precision_recall_fscore_support(
        y_true, y_pred, average=None, labels=list(range(len(CATEGORIES))), zero_division=0)
    majority = float(np.bincount(y_true, minlength=len(CATEGORIES)).max() / len(y_true)) if len(y_true) else 0.0
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)) if len(y_true) else None,
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", labels=list(range(len(CATEGORIES))),
                                   zero_division=0)) if len(y_true) else None,
        "majority_baseline_accuracy": majority,
        "per_class_f1": {CATEGORIES[i]: float(per_class_f1[i]) for i in range(len(CATEGORIES))},
        "per_class_support": {CATEGORIES[i]: float(support[i]) for i in range(len(CATEGORIES))},
    }


DECISION_RULE = (f"Deploy candidate only if prospective accuracy AND macro-F1 both beat "
                 f"shipped by >= {DEPLOY_MARGIN} (fixed before seeing results).")


def _score_both_models(daily):
    """Score shipped + candidate on a station-day frame; returns (results, agreement, verdict)."""
    y = daily["TARGET"].astype(int)
    results, preds = {}, {}
    for name, path in (("shipped", SHIPPED), ("extended_candidate", CANDIDATE)):
        model = joblib.load(path)
        pred = np.asarray(model.predict(daily[FEATURES])).ravel().astype(int)
        preds[name] = pred
        results[name] = score_predictions(y, pred)
        print(f"{name}: acc={results[name]['accuracy']:.3f} f1_macro={results[name]['f1_macro']:.3f} "
              f"(majority baseline {results[name]['majority_baseline_accuracy']:.3f}, n={len(y)})")
    agreement = float((preds["shipped"] == preds["extended_candidate"]).mean())
    deploy = (results["extended_candidate"]["accuracy"] >= results["shipped"]["accuracy"] + DEPLOY_MARGIN
              and results["extended_candidate"]["f1_macro"] >= results["shipped"]["f1_macro"] + DEPLOY_MARGIN)
    verdict = "deploy_extended_candidate" if deploy else "keep_shipped_model"
    print(f"Agreement shipped vs candidate: {agreement:.3f} | verdict: {verdict}")
    return results, agreement, verdict


def _segment_block(daily, source):
    return {
        "source": source,
        "dates": [str(daily["date"].min().date()), str(daily["date"].max().date())],
        "locations": int(daily["location_id"].nunique()),
        "station_day_rows": int(len(daily)),
        "measured_parameters": [c for c in POLLUTANT_PARAMS if not daily[c].isna().all()],
        "unmeasured_parameters_imputed_nan": [c for c in POLLUTANT_PARAMS if daily[c].isna().all()],
    }


def main():
    daily = station_day_frame(pd.read_csv(STATION_FILE))
    results, agreement, verdict = _score_both_models(daily)
    payload = {
        "segment": _segment_block(
            daily, "OpenAQ per-location hourly pollutants (Delhi, station_hourly_Delhi.csv.gz)"),
        "models": results,
        "agreement_rate": agreement,
        "decision_rule": DECISION_RULE,
        "verdict": verdict,
        "caveats": ("Delhi only; station-days within a date are correlated (effective n < rows); "
                    "one winter fortnight; 6 of 12 pollutants measured (rest median-imputed by each "
                    "pipeline identically); CO unit inferred by magnitude with ug->mg guard."),
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_JSON}")


def main_multicity():
    """Level 3.30: same prospective comparison pooled over all station_hourly_{city} files.

    The Delhi-only result (Level 3.28) remains the historical record; this run is the larger
    confirmatory segment (all available cities, same pre-registered DECISION_RULE).
    """
    paths = sorted((BASE / "data").glob("station_hourly_*.csv.gz"))
    if not paths:
        raise SystemExit("No station_hourly_*.csv.gz files found under data/.")
    long_df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    daily = station_day_frame(long_df)
    results, agreement, verdict = _score_both_models(daily)
    cities = ", ".join(p.stem.removeprefix("station_hourly_") for p in paths)
    out_json = BASE / "models" / "level1_prospective_multicity_evaluation.json"
    payload = {
        "segment": {**_segment_block(daily, f"OpenAQ per-location hourly pollutants, {len(paths)} city files ({cities})"),
                    "cities": sorted(daily["City"].dropna().unique().tolist()),
                    "station_day_rows_per_city": {str(k): int(v)
                                                  for k, v in daily.groupby("City").size().items()}},
        "models": results,
        "agreement_rate": agreement,
        "decision_rule": DECISION_RULE,
        "verdict": verdict,
        "caveats": ("All available cities pooled; station-days within a city-date are correlated "
                    "(effective n < rows); one winter fortnight (Nov-Dec 2026); 6 of 12 pollutants "
                    "measured (rest median-imputed by each pipeline identically); CO unit inferred "
                    "by magnitude with ug->mg guard. Confirmatory follow-up to the Delhi-only "
                    "Level-3.28 evaluation under the same pre-registered rule."),
    }
    out_json.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {out_json}")


if __name__ == "__main__":
    main_multicity() if "--multicity" in sys.argv else main()
