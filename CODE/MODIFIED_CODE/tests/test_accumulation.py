"""Unit tests for the accumulation-aware extended-grid loader (no network, tiny CSVs)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from forecasting import retrain_extended


def _tiny_csv(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


class TestAccumulationLoader(unittest.TestCase):
    def test_archive_segments_included_current_wins_on_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            hist = _tiny_csv(base / "hist.csv", [
                {"City": "Delhi", "Timestamp": "2023-01-01 00:00:00", "AQI": 100.0, "stations_reporting": 3}])
            snap = _tiny_csv(base / "snap.csv", [
                {"City": "Delhi", "Timestamp": "2026-01-01 00:00:00", "AQI": 300.0, "stations_reporting": 5}])
            current = _tiny_csv(base / "current.csv", [
                {"City": "Delhi", "Timestamp": "2026-12-10 16:00:00", "AQI": 200.0, "stations_reporting": 7}])
            archive_dir = base / "archive"
            archive_dir.mkdir()
            _tiny_csv(archive_dir / "hourly_openaq_2026-W49.csv.gz", [
                {"City": "Delhi", "Timestamp": "2026-12-10 16:00:00", "AQI": 999.0, "stations_reporting": 1},
                {"City": "Delhi", "Timestamp": "2026-12-09 16:00:00", "AQI": 150.0, "stations_reporting": 2}])
            with mock.patch.object(retrain_extended, "HOURLY", hist), \
                 mock.patch.object(retrain_extended, "SNAPSHOT_EXT", snap), \
                 mock.patch.object(retrain_extended, "OPENAQ_EXT", current), \
                 mock.patch.object(retrain_extended, "ARCHIVE_DIR", archive_dir):
                grid, info = retrain_extended.load_extended_grid()
            self.assertEqual(info["openaq_archive_rows"], 2)
            self.assertEqual(info["openaq_archive_files"], ["hourly_openaq_2026-W49.csv.gz"])
            overlap = grid[grid["Timestamp"] == pd.Timestamp("2026-12-10 16:00:00")]
            self.assertEqual(float(overlap.iloc[0]["AQI"]), 200.0)  # current file wins over archive
            archive_only = grid[grid["Timestamp"] == pd.Timestamp("2026-12-09 16:00:00")]
            self.assertEqual(float(archive_only.iloc[0]["AQI"]), 150.0)


if __name__ == "__main__":
    unittest.main()
