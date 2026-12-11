"""Level-3.40 retry tests for forecasting.live._fetch_json (mocked urlopen, no network)."""
import json
import threading
import time
import unittest
import urllib.error
from unittest import mock

import pandas as pd

from forecasting import live as live_mod
from forecasting import live_forecast


class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps({"ok": True}).encode()


def _http_error(code, headers=None):
    return urllib.error.HTTPError("http://example.test/x", code, "error", headers or {}, None)


class TestFetchJsonRetry(unittest.TestCase):
    def test_success_first_try_no_sleep(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen", return_value=_Resp()) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 1)
            sleep.assert_not_called()

    def test_429_retries_then_succeeds(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(429), _http_error(429), _Resp()]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 3)
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1.0, 2.0])

    def test_retry_after_header_honoured(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(503, {"Retry-After": "7"}), _Resp()]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 2)
            self.assertEqual(sleep.call_args_list[0].args[0], 3.0)  # Retry-After 7 capped at 3s (proxy budget)

    def test_persistent_5xx_raises_after_3_attempts(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(503)] * 3) as urlopen, \
             mock.patch.object(live_mod.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                live_mod._fetch_json("http://example.test/x")
            self.assertEqual(urlopen.call_count, 3)

    def test_non_retryable_4xx_raises_immediately(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(400)]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                live_mod._fetch_json("http://example.test/x")
            self.assertEqual(urlopen.call_count, 1)
            sleep.assert_not_called()


def _city_payloads():
    weather = {"current": {"temperature_2m": 25.0},
               "hourly": {"time": ["2026-01-01T00:00"], "temperature_2m": [25.0],
                          "relative_humidity_2m": [40.0], "wind_speed_10m": [5.0],
                          "wind_direction_10m": [180.0], "surface_pressure": [1000.0],
                          "precipitation": [0.0]}}
    air = {"current": {"pm2_5": 42.0},
           "hourly": {"time": ["2026-01-01T00:00"], "pm2_5": [42.0], "pm10": [60.0],
                      "nitrogen_dioxide": [10.0], "ozone": [20.0],
                      "sulphur_dioxide": [2.0], "carbon_monoxide": [300.0]}}
    return weather, air


class TestFetchCityLiveParallel(unittest.TestCase):
    """Level 3.73: weather and air-quality fetches run concurrently."""

    def test_pair_fetched_on_parallel_threads(self):
        weather, air = _city_payloads()
        seen = []

        def fake_fetch(url, timeout=60):
            seen.append((threading.get_ident(), "air" if "air-quality" in url else "weather", timeout))
            time.sleep(0.05)
            return air if "air-quality" in url else weather

        with mock.patch.object(live_mod, "_fetch_json", side_effect=fake_fetch):
            result = live_mod.fetch_city_live("Delhi", forecast_days=1)
        self.assertEqual(result["city"], "Delhi")
        self.assertEqual(result["weather_current"]["temperature_2m"], 25.0)
        self.assertEqual(result["aq_current"]["pm2_5"], 42.0)
        self.assertEqual(len(result["hourly"]), 1)
        self.assertGreaterEqual(len({ident for ident, _, _t in seen}), 2)
        self.assertEqual({kind for _, kind, _t in seen}, {"weather", "air"})
        self.assertEqual({t for _, _, t in seen}, {15})  # Level 3.81 bounded timeout

    def test_weather_error_surfaces_first(self):
        _, air = _city_payloads()

        def fake_fetch(url, timeout=60):
            if "air-quality" in url:
                return air
            raise RuntimeError("weather down")

        with mock.patch.object(live_mod, "_fetch_json", side_effect=fake_fetch):
            with self.assertRaisesRegex(RuntimeError, "weather down"):
                live_mod.fetch_city_live("Delhi", forecast_days=1)


class TestBuildLiveFrameParallel(unittest.TestCase):
    """Level 3.74: CAMS + weather history fetches run concurrently."""

    def _frames(self):
        now = pd.Timestamp.now(tz="Asia/Kolkata").floor("h").tz_localize(None)
        stamps = [now - pd.Timedelta(hours=2), now - pd.Timedelta(hours=1)]
        aq = pd.DataFrame({"Timestamp": stamps, "pm2_5_cams": [50.0, 60.0],
                           "pm10_cams": [80.0, 90.0], "no2_cams": [10.0, 12.0],
                           "so2_cams": [2.0, 3.0], "co_cams_ugm3": [300.0, 320.0],
                           "o3_cams": [20.0, 22.0]})
        weather = pd.DataFrame({"Timestamp": stamps, "temperature_2m": [25.0, 26.0],
                                "relative_humidity_2m": [40.0, 42.0], "wind_speed_10m": [5.0, 6.0],
                                "wind_direction_10m": [180.0, 190.0],
                                "surface_pressure": [1000.0, 1001.0], "precipitation": [0.0, 0.0]})
        return aq, weather

    def test_cams_and_weather_on_parallel_threads(self):
        aq_df, weather_df = self._frames()
        idents = []

        def fake_cams(*args):
            idents.append(threading.get_ident())
            time.sleep(0.05)
            return aq_df.copy()

        def fake_weather(url, params):
            idents.append(threading.get_ident())
            time.sleep(0.05)
            return weather_df.copy()

        with mock.patch.object(live_forecast, "fetch_cams_hourly_coords", side_effect=fake_cams), \
             mock.patch.object(live_forecast, "_fetch_openmeteo_hourly", side_effect=fake_weather):
            frame = live_forecast.build_live_frame("Delhi", days=1)
        self.assertGreaterEqual(len(set(idents)), 2)
        self.assertEqual(frame["City"].iloc[0], "Delhi")
        self.assertGreater(frame["AQI"].notna().sum(), 0)
        self.assertIn("temp_c", frame.columns)

    def test_cams_error_surfaces_first(self):
        _, weather_df = self._frames()

        def bad_cams(*args):
            raise RuntimeError("aq down")

        with mock.patch.object(live_forecast, "fetch_cams_hourly_coords", side_effect=bad_cams), \
             mock.patch.object(live_forecast, "_fetch_openmeteo_hourly",
                               return_value=weather_df.copy()):
            with self.assertRaisesRegex(RuntimeError, "aq down"):
                live_forecast.build_live_frame("Delhi", days=1)

    def test_build_live_frame_coords_worldwide(self):
        # Level 3.86: explicit coordinates + label build the same frame schema.
        aq_df, weather_df = self._frames()
        with mock.patch.object(live_forecast, "fetch_cams_hourly_coords", return_value=aq_df.copy()), \
             mock.patch.object(live_forecast, "_fetch_openmeteo_hourly", return_value=weather_df.copy()):
            frame = live_forecast.build_live_frame_coords(51.5, -0.12, "London, United Kingdom", days=1)
        self.assertEqual(set(frame["City"]), {"London, United Kingdom"})
        self.assertGreater(frame["AQI"].notna().sum(), 0)


class TestSnapshotFrameOverlap(unittest.TestCase):
    """Level 3.82: ERA5 weather fetch overlaps snapshot aggregation."""

    def test_weather_fetch_runs_concurrently_with_aggregation(self):
        stamps = pd.to_datetime(["2025-12-25 00:00", "2026-01-01 23:00"])
        snapshot_df = pd.DataFrame({"City": ["Delhi", "Delhi"], "Timestamp": stamps})
        hourly = pd.DataFrame({"City": ["Delhi", "Delhi"], "Timestamp": stamps, "AQI": [100.0, 110.0]})
        calls = {}

        def fake_weather(city, start_date, end_date):
            calls["weather_thread"] = threading.get_ident()
            calls["range"] = (start_date, end_date)
            time.sleep(0.05)
            return pd.DataFrame({"City": ["Delhi", "Delhi"], "Timestamp": stamps, "temp_c": [20.0, 21.0]})

        def fake_aggregate(df, city):
            calls["agg_thread"] = threading.get_ident()
            time.sleep(0.05)
            return hourly.copy()

        with mock.patch.object(live_forecast, "snapshot_city_hourly_aqi", side_effect=fake_aggregate), \
             mock.patch.object(live_forecast, "fetch_weather_city", side_effect=fake_weather):
            frame = live_forecast.build_snapshot_frame("Delhi", snapshot_df=snapshot_df)
        self.assertNotEqual(calls["weather_thread"], calls["agg_thread"])
        self.assertEqual(calls["range"], ("2025-12-25", "2026-01-01"))
        self.assertIn("temp_c", frame.columns)
        self.assertGreater(len(frame), 2)  # _complete_hourly_grid spans the full week hourly
        self.assertEqual(int(frame["AQI"].notna().sum()), 2)


if __name__ == "__main__":
    unittest.main()
