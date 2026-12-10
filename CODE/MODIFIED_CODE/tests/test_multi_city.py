"""Unit tests for multi-city predictions and personalised advisories (no network)."""
import unittest

import numpy as np
import pandas as pd

from aqi import CATEGORIES, SENSITIVE_GROUPS, advisory_for
from forecasting.blend import BlendedForecaster
from forecasting.multi_city import predict_all_cities


class StubModel:
    """Predicts AQI_current + 10 (deterministic, feature-aware stub)."""

    def predict(self, X):
        return (pd.to_numeric(X["AQI_current"], errors="coerce").fillna(0).to_numpy(dtype=float) + 10.0)


def _frame(city, level, n=200):
    idx = pd.date_range("2023-01-01", periods=n, freq="h")
    return pd.DataFrame({
        "City": city, "Timestamp": idx, "AQI": level + np.sin(np.arange(n) / 24) * 5,
        "stations_reporting": 3, "temp_c": 25.0, "humidity_pct": 50.0,
        "wind_speed_kph": 10.0, "wind_direction_deg": 90.0,
        "pressure_hpa": 1010.0, "precipitation_mm": 0.0,
    })


class TestMultiCity(unittest.TestCase):
    def test_ranked_by_predicted_aqi(self):
        frames = {"LowCity": _frame("LowCity", 50.0), "HighCity": _frame("HighCity", 300.0),
                  "MidCity": _frame("MidCity", 150.0)}
        pipeline = BlendedForecaster(StubModel(), alpha=0.5)
        rows = predict_all_cities(frames, pipeline, horizon=24)
        self.assertEqual([r["city"] for r in rows], ["HighCity", "MidCity", "LowCity"])
        self.assertTrue(all(r["category"] in CATEGORIES for r in rows))
        self.assertTrue(all(r["predicted_aqi"] > r["current_aqi"] - 20 for r in rows))


class TestAdvisory(unittest.TestCase):
    def test_all_groups_all_categories_have_text(self):
        for group in SENSITIVE_GROUPS:
            for category in CATEGORIES:
                text = advisory_for(category, group)
                self.assertTrue(text and len(text) > 20, f"{group}/{category}")

    def test_group_prefixes(self):
        self.assertIn("Asthma", advisory_for("Severe", "asthma"))
        self.assertIn("Children", advisory_for("Poor", "children"))
        self.assertNotIn("Asthma", advisory_for("Severe", "general"))


if __name__ == "__main__":
    unittest.main()
