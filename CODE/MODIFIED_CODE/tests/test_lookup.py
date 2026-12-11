"""Mock-based tests for forecasting.lookup source selection (no network, no API key)."""
import threading
import time
import unittest
from unittest import mock

import pandas as pd

from forecasting import lookup


def _snapshot_df():
    ts = pd.Timestamp("2026-01-01 00:00", tz="Asia/Kolkata")
    rows = []
    for station, pm25 in [("A", 30.0), ("B", 60.0)]:  # daily medians: PM2.5=45 -> AQI ~75 (Satisfactory)
        rows.append({"City": "Delhi", "Station Name": station, "Timestamp": ts,
                     "PM2.5": pm25, "PM10": 50.0, "NO": 1.0, "NO2": 10.0, "NOx": 8.0,
                     "NH3": 5.0, "CO": 0.5, "SO2": 5.0, "O3": 10.0})
    return pd.DataFrame(rows)


class TestLookupSources(unittest.TestCase):
    def test_snapshot_source_preferred_within_its_week(self):
        weather = pd.DataFrame({"temp_c": [20.0], "humidity_pct": [50.0]})
        with mock.patch.object(lookup.live_mod, "load_snapshot", return_value=_snapshot_df()), \
             mock.patch.object(lookup, "fetch_weather_city", return_value=weather):
            result = lookup.build_lookup("Delhi", "2026-01-01")
        self.assertEqual(result["source"], "cpcb_snapshot")
        self.assertEqual(result["category"], "Satisfactory")
        self.assertEqual(result["stations_reporting"], 2)
        self.assertEqual(result["weather"]["temp_c"], 20.0)
        # Snapshot CO is mg/m3; display must show the unconverted mg value (0.5), not 0.0
        self.assertIn(("CO", 0.5, "mg/m³"), result["pollutants"])

    def test_level1_predict_handles_2d_catboost_output(self):
        from datetime import date as _date

        import numpy as np

        class Stub:
            def predict(self, X):
                return np.array([[2]])  # CatBoost-style (n, 1) output

        with mock.patch.object(lookup, "_LEVEL1_MODEL", Stub()):
            self.assertEqual(lookup._level1_predict("Delhi", _date(2026, 1, 1), {"PM10": 100.0}), "Moderate")

    def test_cams_fallback_when_no_snapshot_or_openaq(self):
        cams = pd.DataFrame({
            "Timestamp": pd.to_datetime(["2020-06-15 00:00", "2020-06-15 01:00"]),
            "pm2_5_cams": [200.0, 200.0], "pm10_cams": [100.0, 100.0],
            "no2_cams": [10.0, 10.0], "so2_cams": [5.0, 5.0],
            "o3_cams": [10.0, 10.0], "co_cams_ugm3": [500.0, 500.0]})
        with mock.patch.object(lookup, "_from_snapshot", return_value=None), \
             mock.patch.object(lookup, "_from_openaq", return_value=None), \
             mock.patch.object(lookup, "fetch_cams_hourly", return_value=cams), \
             mock.patch.object(lookup, "fetch_weather_city", return_value=pd.DataFrame()):
            result = lookup.build_lookup("Delhi", "2020-06-15")
        self.assertEqual(result["source"], "cams_archive")
        self.assertEqual(result["category"], "Very Poor")  # PM2.5 200 -> sub-index ~362

    def test_weather_fetched_concurrently_with_source(self):
        # Level 3.75: _weather_daily runs on a worker thread while the
        # (slow) source chain runs on the calling thread; result identical.
        lookup._CACHE.clear()
        idents = {}

        def slow_snapshot(city, date_obj):
            idents["source"] = threading.get_ident()
            time.sleep(0.05)
            return {"source": "cpcb_snapshot", "label": "test", "medians_ug": {"PM2.5": 45.0},
                    "stations_reporting": 2, "hours": 24}

        def slow_weather(city, date_obj):
            idents["weather"] = threading.get_ident()
            time.sleep(0.05)
            return {"temp_c": 20.0}

        with mock.patch.object(lookup, "_from_snapshot", side_effect=slow_snapshot), \
             mock.patch.object(lookup, "_weather_daily", side_effect=slow_weather), \
             mock.patch.object(lookup, "_level1_predict", return_value="Satisfactory"):
            result = lookup.build_lookup("Delhi", "2026-01-01")
        self.assertEqual(result["weather"], {"temp_c": 20.0})
        self.assertIn("weather", idents)
        self.assertNotEqual(idents["weather"], idents["source"])

    def test_bad_date_rejected(self):
        with self.assertRaises(ValueError):
            lookup.build_lookup("Delhi", "not-a-date")


class TestSnapshotOnlyCities(unittest.TestCase):
    """Level 3.47: cities without coordinates work via the snapshot week only."""

    def setUp(self):
        lookup._SNAPSHOT_CITY_SET = None
        self.addCleanup(setattr, lookup, "_SNAPSHOT_CITY_SET", None)

    @staticmethod
    def _agartala_df():
        df = _snapshot_df()
        df["City"] = "Agartala"  # not in CITY_COORDS, but present in the snapshot
        return df

    def test_snapshot_only_city_within_week(self):
        with mock.patch.object(lookup.live_mod, "load_snapshot", return_value=self._agartala_df()), \
             mock.patch.object(lookup, "_level1_predict", return_value="Satisfactory"):
            result = lookup.build_lookup("Agartala", "2026-01-01")
        self.assertEqual(result["source"], "cpcb_snapshot")
        self.assertEqual(result["category"], "Satisfactory")
        self.assertEqual(result["city"], "Agartala")
        self.assertEqual(result["ml_category"], "Satisfactory")  # mocked; city-blind since 3.48
        self.assertIsNone(result["weather"])  # no coordinates -> no weather fetch

    def test_snapshot_only_city_outside_week_gives_clear_error(self):
        with mock.patch.object(lookup.live_mod, "load_snapshot", return_value=self._agartala_df()), \
             mock.patch.object(lookup, "_from_openaq", side_effect=AssertionError("must not call OpenAQ")), \
             mock.patch.object(lookup, "_from_cams", side_effect=AssertionError("must not call CAMS")):
            with self.assertRaises(LookupError) as ctx:
                lookup.build_lookup("Agartala", "2026-06-01")
        self.assertIn("No snapshot data for Agartala", str(ctx.exception))
        self.assertIn("2025-12-25..2026-01-01", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
