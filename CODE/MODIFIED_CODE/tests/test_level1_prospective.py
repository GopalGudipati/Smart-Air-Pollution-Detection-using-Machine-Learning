"""Level-3.28 prospective-evaluation helpers: station-day frame construction + scoring (synthetic data)."""
import unittest

import pandas as pd

from forecasting.level1_prospective_evaluation import score_predictions, station_day_frame


def _long_rows(location_id, date, param, values):
    return [{"Timestamp": f"{date} {h:02d}:00:00", "location_id": location_id,
             "parameter": param, "value_ugm3": v} for h, v in enumerate(values)]


def _synthetic_long():
    rows = []
    # Loc 1 day 1: PM2.5=45 -> sub-index ~76 (Satisfactory, idx 1); PM10=50 -> 50; CO=0.5mg -> 25.
    rows += _long_rows(1, "2026-11-27", "PM2.5", [45.0] * 24)
    rows += _long_rows(1, "2026-11-27", "PM10", [50.0] * 24)
    rows += _long_rows(1, "2026-11-27", "CO", [0.5] * 24)
    # Loc 1 day 2: PM2.5=200 -> Very Poor band (121-250 ug/m3, sub-index ~362, idx 4) dominates PM10=100.
    rows += _long_rows(1, "2026-11-28", "PM2.5", [200.0] * 24)
    rows += _long_rows(1, "2026-11-28", "PM10", [100.0] * 24)
    # Loc 2 day 1: only 3 PM2.5 hours -> below MIN_PM25_HOURS, must be excluded.
    rows += _long_rows(2, "2026-11-27", "PM2.5", [45.0] * 3)
    # Loc 2 day 2: PM2.5=45 only -> Satisfactory (CO ug/m3 guard has its own frame below).
    rows += _long_rows(2, "2026-11-28", "PM2.5", [45.0] * 24)
    return pd.DataFrame(rows)


class TestStationDayFrame(unittest.TestCase):
    def test_labels_filtering_and_features(self):
        daily = station_day_frame(_synthetic_long())
        self.assertEqual(len(daily), 3)  # loc2/day1 excluded (only 3 PM2.5 hours)
        by_loc_day = {(int(r.location_id), str(r.date.date())): int(r.TARGET)
                      for r in daily.itertuples()}
        self.assertEqual(by_loc_day[(1, "2026-11-27")], 1)  # Satisfactory
        self.assertEqual(by_loc_day[(1, "2026-11-28")], 4)  # Very Poor (PM2.5=200)
        self.assertEqual(by_loc_day[(2, "2026-11-28")], 1)  # Satisfactory
        self.assertTrue((daily["City"] == "Delhi").all())
        self.assertTrue(daily["month"].notna().all())
        self.assertTrue(daily["dayofweek"].notna().all())
        # Unmeasured pollutants are present as NaN (pipeline imputes them downstream).
        self.assertTrue(daily["Benzene"].isna().all())

    def test_city_column_used_when_present(self):
        # Level 3.30: multi-city files carry a `city` column; City must follow it per row.
        rows = _long_rows(1, "2026-11-27", "PM2.5", [45.0] * 24)
        rows += _long_rows(2, "2026-11-27", "PM2.5", [45.0] * 24)
        df = pd.DataFrame(rows)
        df["city"] = df["location_id"].map({1: "Mumbai", 2: "Pune"})
        daily = station_day_frame(df)
        self.assertEqual(len(daily), 2)
        self.assertEqual(set(daily["City"]), {"Mumbai", "Pune"})

    def test_co_ug_guard(self):
        # A file whose CO arrives in ug/m3 (2000) must be converted to mg/m3 (2.0) for NAQI.
        rows = _long_rows(99, "2026-11-28", "PM2.5", [45.0] * 24)
        rows += _long_rows(99, "2026-11-28", "CO", [2000.0] * 24)
        daily = station_day_frame(pd.DataFrame(rows))
        self.assertEqual(len(daily), 1)
        self.assertAlmostEqual(float(daily.iloc[0]["CO"]), 2.0)
        self.assertEqual(int(daily.iloc[0]["TARGET"]), 1)  # CO 2mg -> sub-index 100 (Satisfactory)


class TestScorePredictions(unittest.TestCase):
    def test_accuracy_majority_and_per_class(self):
        scores = score_predictions([0, 1, 1, 2], [0, 1, 2, 2])
        self.assertAlmostEqual(scores["accuracy"], 0.75)
        self.assertAlmostEqual(scores["majority_baseline_accuracy"], 0.5)
        self.assertEqual(set(scores["per_class_f1"]),
                         {"Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"})
        self.assertGreater(scores["f1_macro"], 0.0)
        self.assertLess(scores["f1_macro"], 1.0)


if __name__ == "__main__":
    unittest.main()
