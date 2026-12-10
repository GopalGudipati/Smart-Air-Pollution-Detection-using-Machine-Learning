"""Mock-based tests for forecasting.openaq (no API key, no network).

Run from MODIFIED_CODE/:  python -m unittest tests.test_openaq -v
Payloads follow the documented OpenAQ v3 schemas (see forecasting/openaq.py).
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from forecasting import openaq

LOCATIONS_PAYLOAD = {
    "meta": {"page": 1, "limit": 100, "found": 1},
    "results": [{
        "id": 8118, "name": "Anand Vihar", "locality": "Delhi", "timezone": "Asia/Kolkata",
        "country": {"id": 9, "code": "IN", "name": "India"},
        "coordinates": {"latitude": 28.65, "longitude": 77.28}, "distance": 1234,
        "datetimeLast": {"utc": "2026-12-10T10:00:00Z", "local": "2026-12-10T15:30:00+05:30"},
        "sensors": [
            {"id": 101, "name": "pm25 µg/m³", "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"}},
            {"id": 102, "name": "no2 ppm", "parameter": {"id": 7, "name": "no2", "units": "ppm"}},
            {"id": 103, "name": "co µg/m³", "parameter": {"id": 8, "name": "co", "units": "µg/m³"}},
        ],
    }],
}


class TestConversions(unittest.TestCase):
    def test_ppm_to_ugm3(self):
        self.assertAlmostEqual(openaq.convert_to_ugm3(0.1, "no2", "ppm"), 0.1 * 46 * 1000 / 24.45, places=3)

    def test_ppb_to_ugm3(self):
        self.assertAlmostEqual(openaq.convert_to_ugm3(100, "so2", "ppb"), 100 * 64 / 24.45, places=3)

    def test_mg_and_ug_passthrough(self):
        self.assertEqual(openaq.convert_to_ugm3(2.0, "co", "mg/m³"), 2000.0)
        self.assertEqual(openaq.convert_to_ugm3(75.0, "pm25", "µg/m³"), 75.0)


class TestParsing(unittest.TestCase):
    def test_parse_locations_and_sensors(self):
        df = openaq.parse_locations(LOCATIONS_PAYLOAD)
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["datetime_last_utc"], "2026-12-10T10:00:00Z")
        sensors = openaq.relevant_sensors(df.iloc[0].to_dict())
        self.assertEqual([s["aqi_name"] for s in sensors], ["PM2.5", "NO2", "CO"])

    def test_parse_latest_converts_units(self):
        by_id = {101: {"parameter": "pm25", "aqi_name": "PM2.5", "units": "µg/m³"},
                 102: {"parameter": "no2", "aqi_name": "NO2", "units": "ppm"}}
        payload = {"results": [
            {"sensorsId": 101, "value": 120.0, "datetime": {"utc": "2026-12-10T10:00:00Z"}},
            {"sensorsId": 102, "value": 0.05, "datetime": {"utc": "2026-12-10T10:00:00Z"}},
        ]}
        rows = openaq.parse_latest(payload, by_id)
        self.assertEqual(rows[0]["value_ugm3"], 120.0)
        self.assertAlmostEqual(rows[1]["value_ugm3"], 0.05 * 46 * 1000 / 24.45, places=3)

    def test_parse_hourly_ist_conversion(self):
        payload = {"results": [{
            "value": 80.0, "parameter": {"name": "pm25", "units": "µg/m³"},
            "period": {"datetimeFrom": {"utc": "2026-01-01T00:00:00Z"},
                       "datetimeTo": {"utc": "2026-01-01T01:00:00Z"}},
        }]}
        df = openaq.parse_hourly(payload, "pm25", "µg/m³")
        self.assertEqual(str(df.iloc[0]["Timestamp"]), "2026-01-01 05:30:00")

    def test_aqi_from_medians_co_conversion(self):
        # CO 2000 µg/m³ = 2 mg/m³ -> sub-index ~100 boundary; PM2.5 30 -> AQI 50 (Good)
        aqi, category, dominant = openaq._aqi_from_medians({"PM2.5": 30.0, "CO": 2000.0})
        self.assertEqual(category, "Satisfactory")
        self.assertEqual(dominant, "CO")


class TestFreshness(unittest.TestCase):
    def test_stale_location_rejected(self):
        from datetime import datetime, timedelta, timezone
        cutoff = datetime(2026, 12, 10, tzinfo=timezone.utc) - timedelta(hours=24)
        self.assertFalse(openaq.location_is_fresh("2018-02-21T16:45:00Z", cutoff))
        self.assertTrue(openaq.location_is_fresh("2026-12-10T10:30:00Z", cutoff))
        self.assertTrue(openaq.location_is_fresh(None, cutoff))  # unknown -> keep


class TestDiskCache(unittest.TestCase):
    def test_latest_table_served_from_fresh_disk_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp)
            rows = [{"location": "Cached Station", "locality": "Delhi", "datetime_utc": "2026-12-10T10:00:00Z",
                     "parameters": {"PM2.5": 42.0}, "aqi": 79, "category": "Satisfactory", "dominant": "PM2.5"}]
            (cache_dir / "openaq_latest_Delhi.json").write_text(
                json.dumps({"fetched_at": "2026-12-10", "rows": rows}), encoding="utf-8")
            with mock.patch.object(openaq, "CACHE_DIR", cache_dir), \
                 mock.patch.object(openaq, "_get", side_effect=AssertionError("network must not be called")):
                got = openaq.fetch_city_latest_table("Delhi")
            self.assertEqual(got, rows)

    def test_expired_disk_cache_refetches(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp)
            p = cache_dir / "openaq_latest_Delhi.json"
            p.write_text(json.dumps({"rows": []}), encoding="utf-8")
            old = time.time() - 7200
            os.utime(p, (old, old))
            with mock.patch.object(openaq, "CACHE_DIR", cache_dir), \
                 mock.patch.object(openaq, "_get", side_effect=AssertionError("refetch attempted")):
                with self.assertRaises(AssertionError):
                    openaq.fetch_city_latest_table("Delhi")


class TestNotConfigured(unittest.TestCase):
    def test_get_raises_clear_message_without_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {}, clear=True), \
                 mock.patch.object(openaq, "BASE", Path(tmp)):
                self.assertIsNone(openaq.get_api_key())
                with self.assertRaises(openaq.OpenAQNotConfigured):
                    openaq._get("/locations", {"iso": "IN"})


if __name__ == "__main__":
    unittest.main()
