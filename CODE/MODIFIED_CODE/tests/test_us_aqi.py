"""Level 3.91: US EPA AQI (2024 PM2.5 breakpoints) from daily medians."""
import unittest

from forecasting.aqi_us import compute_us_aqi


class TestUsAqi(unittest.TestCase):
    def test_pm25_2024_breakpoint_edges(self):
        cases = [(9.0, 50, "Good"), (35.4, 100, "Moderate"),
                 (55.4, 150, "Unhealthy for Sensitive Groups"),
                 (125.4, 200, "Unhealthy"), (225.4, 300, "Very Unhealthy"),
                 (325.4, 500, "Hazardous")]
        for conc, expected_aqi, expected_cat in cases:
            with self.subTest(conc=conc):
                aqi, category, dominant = compute_us_aqi({"PM2.5": conc})
                self.assertEqual(aqi, expected_aqi)
                self.assertEqual(category, expected_cat)
                self.assertEqual(dominant, "PM2.5")

    def test_pm25_interpolation_midband(self):
        aqi, category, _ = compute_us_aqi({"PM2.5": 20.0})
        self.assertEqual(aqi, 71)  # 51 + 49*(20-9.1)/(35.4-9.1) = 71.3 -> 71
        self.assertEqual(category, "Moderate")

    def test_pm25_truncation_before_lookup(self):
        # 9.09 truncates to 9.0 (Good/50), not rounded into Moderate.
        aqi, category, _ = compute_us_aqi({"PM2.5": 9.09})
        self.assertEqual((aqi, category), (50, "Good"))

    def test_pm10_and_gas_conversions(self):
        self.assertEqual(compute_us_aqi({"PM10": 154.0})[:2], (100, "Moderate"))
        # CO 4.4 ppm == 4.4*1145.7 µg/m³ -> Good edge 50
        self.assertEqual(compute_us_aqi({"CO": 4.4 * 1145.7})[:2], (50, "Good"))
        # NO2 100 ppb == ~188 µg/m³ -> truncates to 99 ppb -> AQI 99 (Moderate)
        aqi, category, dominant = compute_us_aqi({"NO2": 188.0})
        self.assertEqual((aqi, category, dominant), (99, "Moderate", "NO2"))

    def test_dominant_is_max_subindex(self):
        aqi, _, dominant = compute_us_aqi({"PM2.5": 5.0, "NO2": 188.0})
        self.assertEqual(dominant, "NO2")
        self.assertEqual(aqi, 99)

    def test_no_us_pollutants_returns_nones(self):
        self.assertEqual(compute_us_aqi({"NH3": 50.0}), (None, None, None))
        self.assertEqual(compute_us_aqi({}), (None, None, None))


if __name__ == "__main__":
    unittest.main()
