"""Level-3.48: city-blind Level-1 pipeline must be exactly city-invariant.

Trains the candidate builder on real preprocessed rows, then asserts identical
predictions/probabilities for the same pollutants under known, snapshot-only and
invented city names. Skipped in the light CI job (no catboost there by design).
"""
import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ml_pipeline import FEATURES

BASE = Path(__file__).resolve().parent.parent


@unittest.skipUnless(importlib.util.find_spec("catboost"), "catboost only in full env")
class TestCityBlindInvariance(unittest.TestCase):
    def test_predictions_identical_for_any_city(self):
        from forecasting.level1_cityblind_evaluation import build_cityblind_pipeline

        df = pd.read_csv(BASE / "data" / "preprocessed_v2.csv", nrows=4000)
        model = build_cityblind_pipeline()
        model.fit(df[FEATURES], df["AQI_Category"].astype(int))
        probe = df.iloc[[3000]].copy()
        results = {}
        for city in ("Delhi", "Agartala", "Atlantis"):
            row = probe.copy()
            row["City"] = city
            pred = int(np.asarray(model.predict(row[FEATURES])).ravel()[0])
            proba = np.asarray(model.predict_proba(row[FEATURES])).ravel()
            results[city] = (pred, proba)
        self.assertEqual(results["Delhi"][0], results["Agartala"][0])
        self.assertEqual(results["Delhi"][0], results["Atlantis"][0])
        np.testing.assert_array_equal(results["Delhi"][1], results["Agartala"][1])
        np.testing.assert_array_equal(results["Delhi"][1], results["Atlantis"][1])

    def test_forecast_pipeline_city_invariant(self):
        # Level 3.50: pooled forecast pipeline (numeric-only) must ignore City entirely.
        from forecasting.features import FEATURES as FC_FEATURES
        from forecasting.features import add_forecast_features
        from forecasting.train_forecast_allcities import build_pooled_pipeline

        hourly = pd.read_csv(BASE / "data" / "hourly_city_aqi_weather.csv.gz",
                             parse_dates=["Timestamp"], nrows=20000)
        featured = add_forecast_features(hourly, horizon=24)
        usable = featured[featured["AQI_target"].notna()].head(4000)
        model = build_pooled_pipeline()
        model.fit(usable[FC_FEATURES], usable["AQI_target"])
        probe = usable.iloc[[3000]].copy()
        preds = {}
        for city in ("Delhi", "Agartala", "Atlantis"):
            row = probe.copy()
            row["City"] = city
            preds[city] = float(np.asarray(model.predict(row[FC_FEATURES])).ravel()[0])
        self.assertEqual(preds["Delhi"], preds["Agartala"])
        self.assertEqual(preds["Delhi"], preds["Atlantis"])


if __name__ == "__main__":
    unittest.main()
