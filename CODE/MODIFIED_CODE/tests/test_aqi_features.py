"""Unit tests for NAQI computation and Level-2 feature engineering (no network).

Run from MODIFIED_CODE/:  python -m unittest tests.test_aqi_features -v
"""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from aqi import compute_aqi, sub_index
from forecasting.features import add_forecast_features, time_split_forecast
from forecasting.live import svg_line_chart
from forecasting.live_forecast import (
    snapshot_city_hourly_aqi,
    snapshot_daily_city_pollutants,
    snapshot_weather_hourly,
)
from forecasting.station_ingest import (
    aggregate_station_hourly,
    analyse_station_hourly,
    archive_previous_station_file,
    load_station_history,
)
from ml_pipeline import add_features


class TestNAQI(unittest.TestCase):
    def test_pm25_breakpoint_boundaries(self):
        self.assertEqual(sub_index("PM2.5", 30), 50.0)    # top of Good
        self.assertEqual(sub_index("PM2.5", 60), 100.0)   # top of Satisfactory
        self.assertEqual(sub_index("PM2.5", 90), 200.0)   # top of Moderate

    def test_compute_aqi_dominant_and_category(self):
        aqi, _idx, category, dominant = compute_aqi({"PM2.5": 200, "PM10": 10})
        self.assertEqual(category, "Very Poor")  # PM2.5 200 -> sub-index ~362
        self.assertEqual(dominant, "PM2.5")
        self.assertTrue(350 <= aqi <= 375)

    def test_compute_aqi_missing(self):
        self.assertEqual(compute_aqi({"PM2.5": None, "PM10": float("nan")}), (None, None, None, None))


def _synthetic_city_series(n=400):
    idx = pd.date_range("2023-01-01", periods=n, freq="h")
    return pd.DataFrame({
        "City": "Delhi", "Timestamp": idx,
        "AQI": np.sin(np.arange(n) / 24) * 30 + 150,
        "stations_reporting": 5, "temp_c": 25.0, "humidity_pct": 50.0,
        "wind_speed_kph": 10.0, "wind_direction_deg": 90.0,
        "pressure_hpa": 1010.0, "precipitation_mm": 0.0,
    })


class TestFeatures(unittest.TestCase):
    def test_no_future_leakage_alignment(self):
        df = _synthetic_city_series()
        f = add_forecast_features(df, horizon=24)
        row = f.iloc[200]
        self.assertAlmostEqual(row["AQI_target"], df["AQI"].iloc[224])       # t+24
        self.assertAlmostEqual(row["AQI_lag1"], df["AQI"].iloc[199])         # t-1
        self.assertAlmostEqual(row["AQI_roll24_mean"], df["AQI"].iloc[177:201].mean())  # <= t only

    def test_time_split_disjoint(self):
        f = add_forecast_features(_synthetic_city_series(), horizon=24)
        train, test, cutoff = time_split_forecast(f)
        self.assertTrue((train["target_timestamp"] <= cutoff).all())
        self.assertTrue((test["Timestamp"] >= cutoff).all())
        self.assertGreater(len(train), 0)
        self.assertGreater(len(test), 0)

    def test_iso_dates_parsed_strictly_not_swapped(self):
        # Level 3.36 regression: pandas 3 dayfirst=True inference swaps ISO month/day
        # for dd<=12 and NaTs dd>12 (216/360 synthetic rows lost in the E2E test).
        # ISO8601-first parsing must keep every ISO date exact; DD/MM/YYYY still dayfirst.
        df = pd.DataFrame({"Date": ["2024-01-13", "2024-01-31", "2024-12-04", "13/01/2024"]})
        out = add_features(df)
        self.assertEqual(int(out["Date"].isna().sum()), 0)
        self.assertEqual([(int(d.month), int(d.day)) for d in out["Date"]],
                         [(1, 13), (1, 31), (12, 4), (1, 13)])


class TestSnapshotHourly(unittest.TestCase):
    def test_city_hourly_median_aqi(self):
        ts = pd.Timestamp("2026-01-01 05:00", tz="Asia/Kolkata")
        rows = []
        for station, pm25 in [("A", 30.0), ("B", 60.0)]:  # row AQIs 50 and 100 -> median 75
            rows.append({"City": "Delhi", "Station Name": station, "Timestamp": ts,
                         "PM2.5": pm25, "PM10": 10.0, "NO2": 10.0, "SO2": 5.0, "CO": 0.5, "O3": 10.0, "NH3": 5.0})
        df = pd.DataFrame(rows)
        hourly = snapshot_city_hourly_aqi(df, "Delhi")
        self.assertEqual(len(hourly), 1)
        self.assertAlmostEqual(float(hourly.iloc[0]["AQI"]), 75.0)
        self.assertEqual(int(hourly.iloc[0]["stations_reporting"]), 2)


class TestSvgChart(unittest.TestCase):
    def test_forecast_marker_drawn(self):
        svg = svg_line_chart(["01-01 00:00", "01-01 01:00", "01-01 02:00"], [100.0, 120.0, 110.0],
                             title="Test", unit="AQI", forecast_point=(24, 200.0, "+24h 200"))
        self.assertIn("<polygon", svg)          # diamond forecast marker
        self.assertIn("+24h 200", svg)           # label
        self.assertIn("stroke-dasharray", svg)   # dashed connector

    def test_missing_values_break_line(self):
        svg = svg_line_chart(["t0", "t1", "t2"], [10.0, None, 30.0], title="Test")
        # Two separate M segments (one per contiguous run) instead of a line across the gap
        self.assertEqual(svg.count("M"), 2)


class TestSnapshotDaily(unittest.TestCase):
    def test_daily_medians_and_labels(self):
        base = pd.Timestamp("2026-01-01 00:00", tz="Asia/Kolkata")
        rows = []
        for hour in (0, 1):
            for station, pm25 in [("A", 30.0), ("B", 60.0)]:
                rows.append({"City": "Delhi", "Station Name": station,
                             "Timestamp": base + pd.Timedelta(hours=hour),
                             "PM2.5": pm25, "PM10": 50.0, "NO": 1.0, "NO2": 10.0, "NOx": 8.0,
                             "NH3": 5.0, "CO": 0.5, "SO2": 5.0, "O3": 10.0,
                             "Benzene": 0.1, "Toluene": 0.2, "Xylene": 0.1})
        daily = snapshot_daily_city_pollutants(pd.DataFrame(rows), ["Delhi"])
        self.assertEqual(len(daily), 1)
        self.assertAlmostEqual(float(daily.iloc[0]["PM2.5"]), 45.0)  # median of 30/60
        # Label must match compute_aqi on the daily medians
        _aqi, cat_idx, cat_name, _dom = compute_aqi(daily.iloc[0].to_dict())
        self.assertEqual(int(daily.iloc[0]["AQI_Category"]), cat_idx)
        self.assertEqual(daily.iloc[0]["AQI_Category_Name"], cat_name)


class TestStationAggregate(unittest.TestCase):
    def test_per_location_hourly_aqi_and_ranking(self):
        t0 = pd.Timestamp("2026-12-01 00:00")
        t1 = pd.Timestamp("2026-12-01 01:00")
        rows = []
        for ts, vals in [(t0, {"A": 30.0, "B": 90.0, "C": 60.0, "D": 120.0}),
                         (t1, {"A": 60.0, "B": 60.0, "C": 60.0, "D": 60.0})]:
            for loc, pm25 in vals.items():
                rows.append({"Timestamp": ts, "city": "Delhi", "location_id": loc, "location_name": loc,
                             "parameter": "PM2.5", "value_ugm3": pm25})
                rows.append({"Timestamp": ts, "city": "Delhi", "location_id": loc, "location_name": loc,
                             "parameter": "PM10", "value_ugm3": 50.0})
        hourly = aggregate_station_hourly(pd.DataFrame(rows))
        by_key = {(r["location_name"], str(r["Timestamp"])): r["AQI"] for _, r in hourly.iterrows()}
        self.assertEqual(by_key[("A", str(t0))], 50)    # PM2.5 30 -> sub-index 50
        self.assertEqual(by_key[("B", str(t0))], 200)   # PM2.5 90 -> 200
        self.assertEqual(by_key[("D", str(t0))], 300)   # PM2.5 120 -> 300
        analysis = analyse_station_hourly(hourly, "Delhi")
        self.assertEqual(analysis["locations"], 4)
        self.assertEqual(analysis["top_stations_by_pm25"][0]["location_name"], "D")  # mean PM2.5 (120+60)/2=90 highest

    def test_ranking_requires_24h_when_available(self):
        # Level 3.30: a 1-hour station with an extreme mean must not top the ranking
        # when a >=24h station exists (seen live in Chennai's first all-city ingest).
        rows = []
        for h in range(24):
            rows.append({"Timestamp": pd.Timestamp("2026-12-01") + pd.Timedelta(hours=h),
                         "city": "Delhi", "location_id": "F", "location_name": "F",
                         "parameter": "PM2.5", "value_ugm3": 10.0})
        rows.append({"Timestamp": pd.Timestamp("2026-12-01"), "city": "Delhi", "location_id": "E",
                     "location_name": "E", "parameter": "PM2.5", "value_ugm3": 500.0})
        hourly = aggregate_station_hourly(pd.DataFrame(rows))
        analysis = analyse_station_hourly(hourly, "Delhi")
        top = analysis["top_stations_by_pm25"]
        self.assertEqual([r["location_name"] for r in top], ["F"])

    def test_snapshot_weather_hourly_conversions_and_strip_match(self):
        # Level 3.50: snapshot-own weather (no coordinates) with unit conversions:
        # WS stored m/s under wind_speed_kph name (-> km/h x3.6), BP mmHg -> hPa x1.33322,
        # RF rainfall_mm -> precipitation_mm; trailing-space city names match stripped.
        ts = pd.Timestamp("2025-12-28 10:00", tz="Asia/Kolkata")
        df = pd.DataFrame({
            "City": ["Kurukshetra ", "Kurukshetra "], "Timestamp": [ts, ts + pd.Timedelta(hours=1)],
            "temp_c": [20.0, 22.0], "humidity_pct": [60.0, 55.0],
            "wind_speed_kph": [5.0, 5.0], "wind_direction_deg": [180.0, 190.0],
            "rainfall_mm": [0.0, 2.0], "pressure_mmhg": [750.0, 750.0],
        })
        hourly = snapshot_weather_hourly(df, "Kurukshetra")
        self.assertEqual(len(hourly), 2)
        self.assertAlmostEqual(float(hourly.iloc[0]["wind_speed_kph"]), 18.0)   # 5 m/s -> 18 km/h
        self.assertAlmostEqual(float(hourly.iloc[0]["pressure_hpa"]), 999.915, places=2)
        self.assertEqual(float(hourly.iloc[1]["precipitation_mm"]), 2.0)
        self.assertTrue((hourly["City"] == "Kurukshetra").all())

    def test_archive_previous_and_load_history(self):
        # Level 3.33: archiving copies the current segment by its end date (idempotent
        # on re-run), and the history loader deduplicates overlaps keeping the
        # current file's value.
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            current = data_dir / "station_hourly_Delhi.csv.gz"
            pd.DataFrame({
                "Timestamp": ["2026-12-10 00:00:00", "2026-12-11 00:00:00"],
                "city": ["Delhi", "Delhi"], "location_id": [1, 1],
                "location_name": ["L1", "L1"], "parameter": ["PM2.5", "PM2.5"],
                "value_ugm3": [100.0, 110.0],
            }).to_csv(current, index=False, compression="gzip")
            dest = archive_previous_station_file("Delhi", data_dir=data_dir)
            self.assertEqual(dest.name, "station_hourly_Delhi_2026-12-11.csv.gz")
            self.assertTrue(dest.exists())
            dest_bytes = dest.read_bytes()
            # Mutating the current file then re-archiving must NOT overwrite the archive.
            pd.DataFrame({
                "Timestamp": ["2026-12-11 00:00:00"], "city": ["Delhi"], "location_id": [1],
                "location_name": ["L1"], "parameter": ["PM2.5"], "value_ugm3": [999.0],
            }).to_csv(current, index=False, compression="gzip")
            self.assertEqual(archive_previous_station_file("Delhi", data_dir=data_dir), dest)
            self.assertEqual(dest.read_bytes(), dest_bytes)
            # History: archive (100.0 @12-10) + current (999.0 @12-11) + archived 110.0 @12-11
            # dedupes to the current file's 999.0.
            history = load_station_history("Delhi", data_dir=data_dir)
            self.assertEqual(len(history), 2)
            by_ts = {str(t): v for t, v in zip(history["Timestamp"], history["value_ugm3"])}
            self.assertEqual(by_ts["2026-12-11 00:00:00"], 999.0)
            # Unknown city -> empty frame with the long-format columns, no exception.
            empty = load_station_history("Nowhere", data_dir=data_dir)
            self.assertEqual(len(empty), 0)
            self.assertIn("value_ugm3", empty.columns)
            self.assertIsNone(archive_previous_station_file("Nowhere", data_dir=data_dir))


if __name__ == "__main__":
    unittest.main()
