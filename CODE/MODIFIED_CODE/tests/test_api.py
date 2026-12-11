"""Level-3.23 API tests: /healthz, /api/v1/*, security headers (Flask test client, mocked model/lookup).

Runs in the light CI job too: the Level-1 pipeline is stubbed, so no CatBoost/pyarrow
unpickling happens here -- CI only needs flask added (see .github/workflows/tests.yml).
"""
import unittest
from unittest import mock

import numpy as np

import app as app_module

CLIENT = app_module.webapp.test_client()

FULL_PAYLOAD = {"city": "Delhi", "date": "2026-01-01", "PM10": 180, "NO": 20, "NO2": 90,
                "NOx": 110, "NH3": 15, "CO": 2.5, "SO2": 30, "O3": 40,
                "Benzene": 3, "Toluene": 8, "Xylene": 2}


class _StubPipeline:
    """Minimal stand-in for a saved sklearn/CatBoost pipeline: predicts Severe (idx 5)."""

    def predict(self, features):
        return np.array([[5]])

    def predict_proba(self, features):
        return np.array([[0.02, 0.02, 0.02, 0.02, 0.02, 0.90]])


class TestHealthz(unittest.TestCase):
    def test_healthz_ok(self):
        for path in ("/healthz", "/api/v1/healthz"):
            resp = CLIENT.get(path)
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["level"], "3.23")
            self.assertIn("timestamp", body)
            self.assertIn("level1_model_present", body["artifacts"])

    def test_security_headers(self):
        resp = CLIENT.get("/healthz")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", resp.headers.get("Content-Security-Policy", ""))
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")


class TestCitiesApi(unittest.TestCase):
    def test_cities_and_coordinates(self):
        resp = CLIENT.get("/api/v1/cities")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertIn("Delhi", body["cities"])
        self.assertEqual(len(body["cities"]), len(body["coordinates"]))
        delhi = body["coordinates"]["Delhi"]
        self.assertAlmostEqual(delhi["lat"], 28.6139)
        self.assertAlmostEqual(delhi["lon"], 77.2090)


class TestPredictApi(unittest.TestCase):
    def test_missing_fields_400(self):
        resp = CLIENT.post("/api/v1/predict", json={"city": "Delhi"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("PM10", resp.get_json()["missing_or_invalid"])

    def test_non_json_body_400(self):
        resp = CLIENT.post("/api/v1/predict", data="not json", content_type="text/plain")
        self.assertEqual(resp.status_code, 400)

    def test_bad_date_400(self):
        payload = {**FULL_PAYLOAD, "date": "2026-13-45"}
        with mock.patch.object(app_module, "load_saved_pipeline", return_value=_StubPipeline()):
            resp = CLIENT.post("/api/v1/predict", json=payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("date", resp.get_json()["missing_or_invalid"])

    def test_predict_with_stub_pipeline(self):
        with mock.patch.object(app_module, "load_saved_pipeline", return_value=_StubPipeline()):
            resp = CLIENT.post("/api/v1/predict", json={**FULL_PAYLOAD, "PM2.5": 300})
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["category"], "Severe")  # stub predicts index 5
        self.assertAlmostEqual(body["confidence"], 0.90)
        self.assertEqual(body["city"], "Delhi")
        # PM2.5 is not a model feature but drives the optional measured NAQI:
        # 300 ug/m3 -> Severe band sub-index capped at 500.
        self.assertEqual(body["naqi"]["category"], "Severe")
        self.assertEqual(body["naqi"]["dominant_pollutant"], "PM2.5")

    def test_no_model_503(self):
        with mock.patch.object(app_module, "load_saved_pipeline", return_value=None):
            resp = CLIENT.post("/api/v1/predict", json=FULL_PAYLOAD)
        self.assertEqual(resp.status_code, 503)


class TestLookupApi(unittest.TestCase):
    def test_unknown_city_400(self):
        # build_lookup validates the city before any network/data access.
        resp = CLIENT.get("/api/v1/lookup?city=Atlantis&date=2026-01-01")
        self.assertEqual(resp.status_code, 400)

    def test_bad_date_400(self):
        resp = CLIENT.get("/api/v1/lookup?city=Delhi&date=01-01-2026")
        self.assertEqual(resp.status_code, 400)

    def test_lookup_payload_shape(self):
        fake = {"city": "Delhi", "date": "2026-01-01", "aqi": 428, "category": "Severe",
                "pollutants": [("PM2.5", 260.0, "\u00b5g/m\u00b3")], "ml_category": "Severe"}
        with mock.patch("forecasting.lookup.build_lookup", return_value=fake) as mocked:
            resp = CLIENT.get("/api/v1/lookup?city=Delhi&date=2026-01-01")
        mocked.assert_called_once_with("Delhi", "2026-01-01")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["pollutants"][0]["pollutant"], "PM2.5")
        self.assertEqual(body["pollutants"][0]["value"], 260.0)


if __name__ == "__main__":
    unittest.main()
