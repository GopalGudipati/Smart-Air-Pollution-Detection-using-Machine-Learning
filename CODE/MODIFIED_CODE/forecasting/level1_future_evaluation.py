"""Level-3.14: Level-1 NAQI classifier evaluated on future measured days.

The shipped Level-1 model (models/model.joblib, CatBoost pipeline trained on
daily CPCB data 2015-2019 with a time split at 2019-11-07) is applied unchanged
to city-day pollutant medians from the Jan-2026 CPCB snapshot week -- a genuine
future holdout for it (different season/regime, station-aggregated inputs).

    python -m forecasting.level1_future_evaluation

Writes models/level1_future_evaluation.json. No retraining: with only one
snapshot week (<=80 city-days) a retrain would be noise; the script documents
the deployment model's future performance and the majority-class baseline.
"""
import json
from collections import Counter
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report

from aqi import CATEGORIES
from forecasting import live as live_mod
from forecasting.cities import FORECAST_CITIES
from forecasting.live_forecast import snapshot_daily_city_pollutants
from ml_pipeline import FEATURES

BASE = Path(__file__).resolve().parent.parent
MODEL = BASE / "models" / "model.joblib"
OUT = BASE / "models" / "level1_future_evaluation.json"


def main():
    snapshot_df = live_mod.load_snapshot()
    daily = snapshot_daily_city_pollutants(snapshot_df, FORECAST_CITIES)
    print(f"Snapshot daily city rows: {len(daily)} | cities: {daily.City.nunique()} | "
          f"dates {daily.Date.min()} .. {daily.Date.max()}")
    print("Category distribution:", daily["AQI_Category_Name"].value_counts().to_dict())

    model = joblib.load(MODEL)
    y_true = daily["AQI_Category"].astype(int)
    pred = model.predict(daily[FEATURES]).astype(int)
    acc = accuracy_score(y_true, pred)
    report = classification_report(y_true, pred, labels=list(range(len(CATEGORIES))),
                                   target_names=CATEGORIES, zero_division=0, output_dict=True)
    majority_class = int(Counter(y_true).most_common(1)[0][0])
    majority_acc = float((y_true == majority_class).mean())
    per_city = {}
    for city, idx in daily.groupby("City").groups.items():
        pos = daily.index.get_indexer(idx)
        per_city[city] = {"n": int(len(idx)),
                          "accuracy": float(accuracy_score(y_true.iloc[pos], pred[pos]))}
    print(f"Shipped Level-1 model on future snapshot days: accuracy={acc:.3f} "
          f"F1(macro)={report['macro avg']['f1-score']:.3f} (majority baseline={majority_acc:.3f})")

    payload = {
        "segment": {"source": "CPCB 15-min snapshot, city-day medians",
                    "dates": [str(daily.Date.min()), str(daily.Date.max())], "rows": int(len(daily))},
        "accuracy": float(acc), "majority_baseline_accuracy": majority_acc,
        "majority_class": CATEGORIES[majority_class],
        "f1_macro": float(report["macro avg"]["f1-score"]),
        "per_class": {name: {"precision": report[name]["precision"], "recall": report[name]["recall"],
                             "f1": report[name]["f1-score"], "support": report[name]["support"]}
                      for name in CATEGORIES},
        "per_city_accuracy": per_city,
        "note": "Future holdout: model trained on 2015-2019 daily data only. Small n (one winter week).",
    }
    OUT.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
