"""Offline training (Level 1): no Flask upload session needed.

Usage:
    python train.py                 # Random Forest on ../Dataset/city air pollution data.csv
    python train.py --algo lr       # logistic regression / rf / dt / catboost
    python train.py --all           # train all four, keep the best macro-F1 as models/model.joblib
    python train.py --data path/to.csv

Outputs:
    models/model.joblib   best/default pipeline (loaded by app.py /prediction)
    models/metrics.json   accuracy / precision / recall / F1 / confusion matrix
    data/preprocessed_v2.csv  cleaned data with real PM2.5 + computed NAQI columns
"""
import argparse
import json
from pathlib import Path

import joblib
import pandas as pd

from ml_pipeline import ALGO_NAMES, preprocess_dataframe, time_split, train_and_evaluate

BASE = Path(__file__).resolve().parent
MODEL_DIR = BASE / "models"
DATA_DIR = BASE / "data"
DEFAULT_DATA = BASE.parent / "Dataset" / "city air pollution data.csv"


def main():
    parser = argparse.ArgumentParser(description="Train air-pollution NAQI classifier (Level 1).")
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--algo", choices=["lr", "rf", "dt", "catboost"], default="rf")
    parser.add_argument("--all", action="store_true", help="train every algorithm, keep best F1")
    args = parser.parse_args()

    raw = pd.read_csv(args.data)
    clean, info = preprocess_dataframe(raw)
    train_df, test_df, cutoff = time_split(clean)
    print(f"Rows kept: {info['rows_kept']}/{info['rows_in']} | cities: {len(info['cities'])}")
    print(f"High-missing columns (imputed, not dropped): {info['columns_high_missing_imputed']}")
    print(f"NAQI category counts: {info['category_counts']}")
    print(f"Time split cutoff: {cutoff.date()} | train={len(train_df)} test={len(test_df)}")

    MODEL_DIR.mkdir(exist_ok=True)
    DATA_DIR.mkdir(exist_ok=True)
    clean.to_csv(DATA_DIR / "preprocessed_v2.csv", index=False)

    algos = list(ALGO_NAMES) if args.all else [args.algo]
    results, best = {}, None
    for algo in algos:
        try:
            pipeline, metrics = train_and_evaluate(train_df, test_df, algo)
        except ImportError as exc:
            print(f"Skipping {ALGO_NAMES[algo]}: {exc} (pip install catboost)")
            continue
        joblib.dump(pipeline, MODEL_DIR / f"model_{algo}.joblib")
        results[algo] = metrics
        print(f"{metrics['algorithm']}: accuracy={metrics['accuracy']:.3f} "
              f"F1(macro)={metrics['f1_macro']:.3f} precision={metrics['precision_macro']:.3f} "
              f"recall={metrics['recall_macro']:.3f}")
        if best is None or metrics["f1_macro"] > best[1]["f1_macro"]:
            best = (algo, metrics, pipeline)

    if best is None:
        raise SystemExit("No model was trained.")
    joblib.dump(best[2], MODEL_DIR / "model.joblib")
    payload = {"best_algorithm": best[0], "split_cutoff": str(cutoff.date()),
               "data_info": info, "results": results}
    (MODEL_DIR / "metrics.json").write_text(json.dumps(payload, indent=2))
    print(f"Saved best model ({ALGO_NAMES[best[0]]}) -> models/model.joblib, metrics -> models/metrics.json")


if __name__ == "__main__":
    main()
