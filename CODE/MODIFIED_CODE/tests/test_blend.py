"""Unit tests for forecasting.blend.BlendedForecaster (stub base model, no network)."""
import unittest

import numpy as np
import pandas as pd

from forecasting.blend import BlendedForecaster


class StubModel:
    def __init__(self, value):
        self.value = value

    def predict(self, X):
        return np.full(len(X), self.value, dtype=float)


class TestBlendedForecaster(unittest.TestCase):
    def test_equal_blend_mixes_model_and_persistence(self):
        fc = BlendedForecaster(StubModel(100.0), alpha=0.5)
        X = pd.DataFrame({"AQI_current": [200.0]})
        self.assertEqual(float(fc.predict(X)[0]), 150.0)

    def test_alpha_extremes(self):
        X = pd.DataFrame({"AQI_current": [200.0]})
        self.assertEqual(float(BlendedForecaster(StubModel(100.0), alpha=1.0).predict(X)[0]), 100.0)
        self.assertEqual(float(BlendedForecaster(StubModel(100.0), alpha=0.0).predict(X)[0]), 200.0)

    def test_missing_persistence_falls_back_to_model(self):
        fc = BlendedForecaster(StubModel(100.0), alpha=0.5)
        X = pd.DataFrame({"AQI_current": [np.nan]})
        self.assertEqual(float(fc.predict(X)[0]), 100.0)

    def test_negative_predictions_clipped(self):
        fc = BlendedForecaster(StubModel(-50.0), alpha=0.5)
        X = pd.DataFrame({"AQI_current": [0.0]})
        self.assertEqual(float(fc.predict(X)[0]), 0.0)


if __name__ == "__main__":
    unittest.main()
