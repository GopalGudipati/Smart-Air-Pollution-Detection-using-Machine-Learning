"""Level-3.23 API tests: /healthz, /api/v1/*, security headers (Flask test client, mocked model/lookup).

Runs in the light CI job too: the Level-1 pipeline is stubbed, so no CatBoost/pyarrow
unpickling happens here -- CI only needs flask added (see .github/workflows/tests.yml).
"""
import gzip
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import app as app_module
from forecasting.cities import SNAPSHOT_CITIES, TRAINING_CITIES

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
            self.assertEqual(body["level"], "3.92")
            self.assertIn("timestamp", body)
            self.assertIn("level1_model_present", body["artifacts"])

    def test_security_headers(self):
        resp = CLIENT.get("/healthz")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", resp.headers.get("Content-Security-Policy", ""))
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
        # Level 3.77: HTML pages are private/no-cache (per-request results),
        # while /healthz above keeps the stricter no-store.
        self.assertEqual(CLIENT.get("/").headers.get("Cache-Control"), "private, no-cache")

    def test_csp_script_nonce(self):
        # Level 3.80: script-src uses a per-request nonce (no unsafe-inline);
        # every inline script tag carries that same nonce; styles keep it.
        resp = CLIENT.get("/")
        csp = resp.headers.get("Content-Security-Policy", "")
        m = re.search(r"'nonce-([0-9a-f]+)'", csp)
        self.assertIsNotNone(m)
        script_src = next(s for s in csp.split(";") if s.strip().startswith("script-src"))
        self.assertNotIn("unsafe-inline", script_src)
        style_src = next(s for s in csp.split(";") if s.strip().startswith("style-src"))
        self.assertIn("unsafe-inline", style_src)  # Leaflet inline styles still need it
        body_nonces = re.findall(r'<script nonce="([^"]+)"', resp.data.decode("utf-8", "replace"))
        self.assertGreaterEqual(len(body_nonces), 2)
        self.assertTrue(all(n == m.group(1) for n in body_nonces))

    def test_csp_fonts_removed_and_hsts_gate(self):
        # Level 3.63: no template loads webfonts (system stack since 3.54),
        # so the CSP must not allowlist Google Fonts hosts; HSTS follows the
        # FLASK_SECURE_COOKIES deployment gate (off locally, on Render).
        csp = CLIENT.get("/").headers.get("Content-Security-Policy", "")
        self.assertNotIn("fonts.googleapis.com", csp)
        self.assertNotIn("fonts.gstatic.com", csp)
        self.assertIsNone(CLIENT.get("/").headers.get("Strict-Transport-Security"))
        with mock.patch.object(app_module, "_HSTS_ENABLED", True):
            resp = CLIENT.get("/")
        self.assertIn("max-age=31536000", resp.headers.get("Strict-Transport-Security", ""))
        self.assertIn("includeSubDomains", resp.headers.get("Strict-Transport-Security", ""))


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
        # Level 3.47: lookup covers every snapshot city, not just the coordination set.
        self.assertIn("Agartala", body["snapshot_cities"])
        self.assertEqual(len(body["snapshot_cities"]), 283)
        self.assertEqual(len(body["lookup_cities"]), 283)
        self.assertIn("Delhi", body["lookup_cities"])
        # Level 3.50: pooled training cities for dataset-mode forecasting.
        self.assertEqual(body["training_cities"], TRAINING_CITIES)
        self.assertGreaterEqual(len(body["training_cities"]), 100)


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

    def test_prediction_form_lists_all_lookup_cities(self):
        # Level 3.48: detection form offers every lookup city (283), not just training cities.
        resp = CLIENT.get("/prediction")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_data(as_text=True)
        self.assertIn('<option value="Agartala"', body)
        self.assertGreaterEqual(body.count("<option"), 283)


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

    def test_lookup_place_global(self):
        # Level 3.85: ?place= routes to the worldwide path, city untouched.
        fake = {"city": "London, United Kingdom", "date": "2026-01-01", "aqi": 40, "category": "Good",
                "pollutants": [("PM2.5", 12.0, "µg/m³")], "is_global": True,
                "place": {"name": "London", "lat": 51.5, "lon": -0.12, "country": "United Kingdom"}}
        with mock.patch("forecasting.lookup.build_lookup_global", return_value=fake) as mocked:
            resp = CLIENT.get("/api/v1/lookup?place=London&date=2026-01-01")
        self.assertEqual(resp.status_code, 200)
        mocked.assert_called_once_with("London", "2026-01-01")
        self.assertEqual(resp.get_json()["place"]["name"], "London")


def _fake_forecast_result(**overrides):
    stamps = pd.date_range("2023-12-30", periods=200, freq="h")
    city_rows = pd.DataFrame({"Timestamp": stamps, "AQI": [150.0] * 200})
    last = pd.DataFrame({"Timestamp": [stamps[-1]],
                         "target_timestamp": [stamps[-1] + pd.Timedelta(hours=24)],
                         "AQI_current": [150.0]})
    result = {"city": "Delhi", "mode": "dataset", "horizon": 24, "group": "general",
              "pipeline": None, "city_rows": city_rows, "last": last, "predicted": 321.54,
              "category": "Very Poor", "interval": (280.0, 360.0), "interval_note": "fake note",
              "blend_note": "fake blend", "advisory": "fake advisory"}
    result.update(overrides)
    return result


class TestForecastApi(unittest.TestCase):
    """Level 3.24: GET /api/v1/forecast + the shared _run_forecast helper (mocked computation)."""

    def test_validation_lists_all_problems(self):
        resp = CLIENT.get("/api/v1/forecast?city=Atlantis&horizon=7&mode=magic&group=aliens")
        self.assertEqual(resp.status_code, 400)
        invalid = resp.get_json()["invalid"]
        self.assertEqual(set(invalid), {"city", "horizon", "mode", "group"})

        resp = CLIENT.get("/api/v1/forecast?horizon=soon")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("horizon", resp.get_json()["invalid"])

    def test_forecast_success_mocked(self):
        with mock.patch.object(app_module, "_run_forecast", return_value=_fake_forecast_result()):
            resp = CLIENT.get("/api/v1/forecast?city=Delhi&horizon=24&mode=dataset&group=asthma")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["predicted_aqi"], 321.5)
        self.assertEqual(body["predicted_category"], "Very Poor")
        self.assertEqual(body["current_aqi"], 150.0)
        self.assertEqual(body["blend"]["alpha"], 0.5)
        self.assertEqual(body["interval"], {"low": 280.0, "high": 360.0, "note": "fake note"})
        self.assertEqual(body["group"], "asthma")

    def test_ranked_table_cached_per_mode_horizon(self):
        # Level 3.83: predict_all_cities runs once per (mode, horizon); the
        # second POST (any city) reuses the cached ranking.
        for key in [k for k in app_module._FORECAST_CACHE if str(k).startswith("cities_table:")]:
            app_module._FORECAST_CACHE.pop(key)
        calls = []

        def fake_predict(frames, pipeline, horizon=24):
            calls.append(horizon)
            return []

        with mock.patch.object(app_module, "_run_forecast", return_value=_fake_forecast_result()), \
             mock.patch("forecasting.multi_city.predict_all_cities", side_effect=fake_predict):
            r1 = CLIENT.post("/forecast", data={"city": "Delhi", "horizon": "24",
                                                  "mode": "dataset", "group": "general"})
            r2 = CLIENT.post("/forecast", data={"city": "Mumbai", "horizon": "24",
                                                  "mode": "dataset", "group": "general"})
            r3 = CLIENT.post("/forecast", data={"city": "Delhi", "horizon": "72",
                                                  "mode": "dataset", "group": "general"})
        self.assertTrue(all(r.status_code == 200 for r in (r1, r2, r3)))
        self.assertEqual(calls, [24, 72])

    def test_forecast_place_global_live(self):
        # Level 3.86: ?place= resolves to coords and routes to _run_forecast
        # in live mode; the resolved place is echoed in the payload.
        place = {"name": "London", "lat": 51.5, "lon": -0.12, "country": "United Kingdom"}
        with mock.patch("forecasting.geo.resolve_place", return_value=place), \
             mock.patch.object(app_module, "_run_forecast", return_value=_fake_forecast_result()) as run:
            resp = CLIENT.get("/api/v1/forecast?place=London&mode=live&horizon=24")
        self.assertEqual(resp.status_code, 200)
        run.assert_called_once_with("London, United Kingdom", "live", 24, "general", coords=(51.5, -0.12))
        self.assertEqual(resp.get_json()["place"]["name"], "London")

    def test_forecast_place_dataset_rejected(self):
        place = {"name": "London", "lat": 51.5, "lon": -0.12, "country": "United Kingdom"}
        with mock.patch("forecasting.geo.resolve_place", return_value=place):
            resp = CLIENT.get("/api/v1/forecast?place=London&mode=dataset&horizon=24")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("mode", resp.get_json()["invalid"])
        # HTML path carries the same guidance as a page message.
        with mock.patch("forecasting.geo.resolve_place", return_value=place), \
             mock.patch.object(app_module, "_run_forecast") as run:
            resp = CLIENT.post("/forecast", data={"place": "London", "mode": "dataset",
                                                    "horizon": "24", "group": "general"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Worldwide places support the live (CAMS) and OpenAQ modes", resp.data)
        run.assert_not_called()

    def test_forecast_unavailable_maps_status(self):
        exc = app_module.ForecastUnavailable("Forecast model not found.", status=503)
        with mock.patch.object(app_module, "_run_forecast", side_effect=exc):
            resp = CLIENT.get("/api/v1/forecast?city=Delhi&horizon=24&mode=dataset")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.get_json()["error"], "Forecast model not found.")

    def test_run_forecast_missing_model_raises_503(self):
        # Direct helper test: with no model files on disk it must fail before any data load.
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(app_module, "FORECAST_MODEL_DIR", Path(tmp)):
                with self.assertRaises(app_module.ForecastUnavailable) as ctx:
                    app_module._run_forecast("Delhi", "dataset", 24)
        self.assertEqual(ctx.exception.status, 503)
        self.assertIn("train_forecast", str(ctx.exception))

    def test_snapshot_mode_gets_interval(self):
        # Level 3.29 integration: _run_forecast in snapshot mode attaches an extended-
        # quantile interval with the coverage caveat. Point stub=300, q10=250, q90=350,
        # current AQI=200 -> blended point 0.5*300+0.5*200=250, interval [250, 350].
        stamps = pd.date_range("2025-12-25", periods=200, freq="h")
        frame = pd.DataFrame({"City": "Delhi", "Timestamp": stamps, "AQI": [200.0] * 200,
                              "temp_c": [20.0] * 200, "humidity_pct": [50.0] * 200,
                              "wind_speed_kph": [5.0] * 200})

        class _Stub:
            def __init__(self, value):
                self.value = value

            def predict(self, features):
                return np.array([[self.value]])

        loaded = []

        def fake_load(path):
            name = str(path)
            stub = _Stub(250.0) if "q10" in name else _Stub(350.0) if "q90" in name else _Stub(300.0)
            app_module._FORECAST_CACHE[path] = stub
            loaded.append(path)
            return stub

        app_module._FORECAST_CACHE.pop("snapshot_frame:Delhi", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                for suffix in ("forecast_model_h24_extended.joblib",
                               "forecast_model_h24_q10_extended.joblib",
                               "forecast_model_h24_q90_extended.joblib"):
                    (tmp_path / suffix).touch()
                with mock.patch.object(app_module, "FORECAST_MODEL_DIR", tmp_path), \
                     mock.patch.object(app_module, "_load_cached_model", side_effect=fake_load), \
                     mock.patch("forecasting.live_forecast.build_snapshot_frame", return_value=frame):
                    result = app_module._run_forecast("Delhi", "snapshot", 24)
        finally:
            for path in loaded:
                app_module._FORECAST_CACHE.pop(path, None)
            app_module._FORECAST_CACHE.pop("snapshot_frame:Delhi", None)
        self.assertEqual(result["predicted"], 250.0)
        self.assertEqual(result["interval"], (250.0, 350.0))
        self.assertIn("Snapshot origin:", result["interval_note"])
        self.assertIn("not prospectively validated", result["interval_note"])

    def test_openaq_mode_gets_interval(self):
        # Level 3.31 integration: _run_forecast in openaq mode attaches an extended-
        # quantile interval with the OpenAQ coverage caveat (same stub geometry as the
        # snapshot test: point stub 300, q10 250, q90 350, current 200 -> point 250).
        stamps = pd.date_range("2026-11-27", periods=200, freq="h")
        frame = pd.DataFrame({"City": "Delhi", "Timestamp": stamps, "AQI": [200.0] * 200,
                              "temp_c": [20.0] * 200, "humidity_pct": [50.0] * 200,
                              "wind_speed_kph": [5.0] * 200})

        class _Stub:
            def __init__(self, value):
                self.value = value

            def predict(self, features):
                return np.array([[self.value]])

        loaded = []

        def fake_load(path):
            name = str(path)
            stub = _Stub(250.0) if "q10" in name else _Stub(350.0) if "q90" in name else _Stub(300.0)
            app_module._FORECAST_CACHE[path] = stub
            loaded.append(path)
            return stub

        app_module._FORECAST_CACHE.pop("openaq_frame:Delhi", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                for suffix in ("forecast_model_h24.joblib",
                               "forecast_model_h24_q10_extended.joblib",
                               "forecast_model_h24_q90_extended.joblib"):
                    (tmp_path / suffix).touch()
                with mock.patch.object(app_module, "FORECAST_MODEL_DIR", tmp_path), \
                     mock.patch.object(app_module, "_load_cached_model", side_effect=fake_load), \
                     mock.patch("forecasting.openaq.build_openaq_frame", return_value=frame):
                    result = app_module._run_forecast("Delhi", "openaq", 24)
        finally:
            for path in loaded:
                app_module._FORECAST_CACHE.pop(path, None)
            app_module._FORECAST_CACHE.pop("openaq_frame:Delhi", None)
        self.assertEqual(result["predicted"], 250.0)
        self.assertEqual(result["interval"], (250.0, 350.0))
        self.assertIn("OpenAQ origin:", result["interval_note"])
        self.assertIn("not prospectively validated", result["interval_note"])

    def test_snapshot_mode_accepts_snapshot_only_city(self):
        # Level 3.50: snapshot mode covers all 283 snapshot cities, not just the 10 trained.
        snapshot_only = sorted(set(SNAPSHOT_CITIES) - set(TRAINING_CITIES))[0]
        with mock.patch.object(app_module, "_run_forecast", return_value=_fake_forecast_result()):
            resp = CLIENT.get(f"/api/v1/forecast?city={snapshot_only}&horizon=24&mode=snapshot")
        self.assertEqual(resp.status_code, 200)

    def test_dataset_mode_accepts_stripped_training_city(self):
        # Level 3.50 fixup: source City "Kurukshetra " has a trailing space; the
        # stripped name must validate against TRAINING_CITIES (dataset mode).
        with mock.patch.object(app_module, "_run_forecast", return_value=_fake_forecast_result()):
            resp = CLIENT.get("/api/v1/forecast?city=Kurukshetra&horizon=24&mode=dataset")
        self.assertEqual(resp.status_code, 200)

    def test_live_and_dataset_reject_snapshot_only_city(self):
        snapshot_only = sorted(set(SNAPSHOT_CITIES) - set(TRAINING_CITIES))[0]
        for mode in ("live", "dataset"):
            with self.subTest(mode=mode):
                resp = CLIENT.get(f"/api/v1/forecast?city={snapshot_only}&horizon=24&mode={mode}")
                self.assertEqual(resp.status_code, 400)
                self.assertIn("city", resp.get_json()["invalid"])

    def test_html_forecast_page_still_renders(self):
        # Regression guard for the extraction: the HTML view consumes the helper result
        # (mode=openag skips the multi-city table, which needs real per-city frames).
        fake = _fake_forecast_result(mode="openaq")
        with mock.patch.object(app_module, "_run_forecast", return_value=fake):
            resp = CLIENT.post("/forecast", data={"city": "Delhi", "mode": "openaq",
                                                   "horizon": "24", "group": "general"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"321.5", resp.data)
        # Level 3.38: the interval block must render when the helper returns one
        # (real-models HTML snapshot probe verified locally; this keeps it in CI).
        self.assertIn(b"80% prediction interval", resp.data)
        self.assertIn(b"280.0", resp.data)
        self.assertIn(b"fake note", resp.data)


class TestRequestSizeLimit(unittest.TestCase):
    """Level 3.44 (kept at 3.66): oversize POST bodies get a friendly 413 (worker bound)."""

    def test_unloadable_model_degrades_to_503(self):
        # Level 3.92: a pickle needing an absent library (catboost in the
        # light CI env) must 503 gracefully, never 500.
        missing = Path("model_definitely_missing_xyz.joblib")
        app_module._FORECAST_CACHE.pop(missing, None)
        with mock.patch.object(app_module.joblib, "load",
                               side_effect=ModuleNotFoundError("No module named 'catboost'")):
            with self.assertRaises(app_module.ForecastUnavailable) as ctx:
                app_module._load_cached_model(missing)
            self.assertEqual(ctx.exception.status, 503)
            self.assertNotIn(missing, app_module._FORECAST_CACHE)  # failure never cached
        # Both saved paths unloadable -> None (the degradation predict relies on).
        with mock.patch.object(app_module, "_load_cached_model",
                               side_effect=app_module.ForecastUnavailable("x", status=503)):
            self.assertIsNone(app_module.load_saved_pipeline())

    def test_oversize_request_rejected_413(self):
        resp = CLIENT.post("/prediction", data={"payload": "x" * (17 * 1024 * 1024)})
        self.assertEqual(resp.status_code, 413)
        self.assertIn(b"Request too large: maximum size is 16 MB", resp.data)


class TestRouteSweep(unittest.TestCase):
    """Level 3.41: every GET page route renders; orphan legacy template pages stay gone."""

    def test_get_routes_ok(self):
        for path in ("/", "/lookup", "/prediction", "/forecast"):
            with self.subTest(path=path):
                self.assertEqual(CLIENT.get(path).status_code, 200)

    def test_legacy_template_pages_removed(self):
        # about/contact/services were generic FreeHTML5 demo templates with no routes
        # and no links from app pages (production sweep 2026-12-11); deleted at 3.41.
        for path in ("/about", "/contact", "/services"):
            with self.subTest(path=path):
                self.assertEqual(CLIENT.get(path).status_code, 404)

    def test_pipeline_pages_and_extra_buttons_removed(self):
        # Level 3.66: Upload/View/Preprocess/Model pages+routes and the
        # Export CSV / Refresh live data buttons are gone (user-requested
        # declutter); core pages and the dark-mode toggle remain.
        for path in ("/load", "/view", "/preprocess", "/model"):
            with self.subTest(path=path):
                self.assertEqual(CLIENT.get(path).status_code, 404)
        for name in ("load.html", "view.html", "preprocess.html", "model.html"):
            self.assertFalse((app_module.BASE_DIR / "templates" / name).exists(), name)
        base = (app_module.BASE_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        for label in ('"/load", "Upload"', '"/view", "View"',
                      '"/preprocess", "Preprocess"', '"/model", "Model"'):
            self.assertNotIn(label, base)
        self.assertIn("themeToggle", base)  # dark-mode toggle kept
        forecast_tpl = (app_module.BASE_DIR / "templates" / "forecast.html").read_text(encoding="utf-8")
        self.assertNotIn("Export CSV", forecast_tpl)
        live_tpl = (app_module.BASE_DIR / "templates" / "live.html").read_text(encoding="utf-8")
        self.assertNotIn("Refresh live data", live_tpl)
        sitemap = CLIENT.get("/sitemap.xml").data
        for gone in (b"/load", b"/view", b"/preprocess", b"/model"):
            self.assertNotIn(gone, sitemap)

    def test_ops_files_have_no_removed_route_refs(self):
        # Level 3.76: weekly automation, Docker, CI, render.yaml and DEPLOY
        # must not reference the routes deleted at 3.66 (word-boundary
        # matched so /models/... paths are not false positives).
        repo = app_module.BASE_DIR.parent.parent
        ops_files = [app_module.BASE_DIR / "scripts" / "weekly_update.ps1",
                     app_module.BASE_DIR / "Dockerfile",
                     repo / "render.yaml",
                     repo / "DEPLOY.md",
                     *sorted((repo / ".github" / "workflows").glob("*.yml"))]
        pattern = re.compile(r"(?<![\w])/(?:load|view|preprocess|model)(?![\w])")
        for path in ops_files:
            with self.subTest(file=path.name):
                self.assertFalse(pattern.search(path.read_text(encoding="utf-8")), path)
        gen = (app_module.BASE_DIR / "scripts" / "generate_submission_docs.py").read_text(encoding="utf-8")
        self.assertNotIn("upload-based Level-1 flow", gen)
        self.assertNotIn("level345", gen)

    def test_no_legacy_html_hrefs_in_templates(self):
        # Level 3.43: surviving templates must not link to *.html files (the pre-Flask
        # template used index.html etc.; those hrefs 404 -- found on 4 pages' navs).
        for template in sorted((app_module.BASE_DIR / "templates").glob("*.html")):
            with self.subTest(template=template.name):
                self.assertIsNone(re.search(r'href="[^"]*\.html"',
                                            template.read_text(encoding="utf-8")))

    def test_custom_404_page_and_api_json(self):
        resp = CLIENT.get("/definitely-not-here")
        self.assertEqual(resp.status_code, 404)
        self.assertIn(b"Page not found: /definitely-not-here", resp.data)
        resp = CLIENT.get("/api/v1/nope")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.get_json()["error"], "Not found: /api/v1/nope")

    def test_favicon_204(self):
        self.assertEqual(CLIENT.get("/favicon.ico").status_code, 204)

    def test_gzip_compression(self):
        # Level 3.62: gzip only when accepted, only for bodies >= 1 KB;
        # decompressed body must be byte-identical to the identity response.
        plain = CLIENT.get("/")
        self.assertNotIn("gzip", plain.headers.get("Content-Encoding", ""))
        gz = CLIENT.get("/", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(gz.headers.get("Content-Encoding"), "gzip")
        self.assertIn("Accept-Encoding", gz.headers.get("Vary", ""))
        # Nonces are per-request (3.80), so compare with nonce values normalized.
        def strip(b):
            return re.sub(rb'nonce="[^"]+"', b'nonce="X"', b)
        self.assertEqual(strip(gzip.decompress(gz.data)), strip(plain.data))
        self.assertLess(len(gz.data), len(plain.data) // 2)
        # Static files arrive as passthrough file iterators and must compress too.
        css_plain = CLIENT.get("/static/css/app.css")
        css_gz = CLIENT.get("/static/css/app.css", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(css_gz.headers.get("Content-Encoding"), "gzip")
        self.assertEqual(gzip.decompress(css_gz.data), css_plain.data)
        small = CLIENT.get("/healthz", headers={"Accept-Encoding": "gzip"})
        self.assertNotIn("gzip", small.headers.get("Content-Encoding", ""))

    def test_live_stages_run_concurrently(self):
        # Level 3.64: dashboard/all-cities/snapshot/OpenAQ stages run on
        # parallel worker threads (recorded idents), page still renders.
        idents = []

        def _slow(value):
            def _fn(*a, **k):
                idents.append(threading.get_ident())
                time.sleep(0.05)
                return value
            return _fn

        hourly = pd.DataFrame({"Timestamp": pd.to_datetime(["2026-12-11 00:00", "2026-12-11 01:00"]),
                               "pm2_5_cams": [10.0, 12.0]})
        dashboard = {"hourly": hourly,
                     "weather_current": {"temperature_2m": 20.0, "relative_humidity_2m": 40.0,
                                         "wind_speed_10m": 5.0, "surface_pressure": 1000.0},
                     "aq_current": {"pm2_5": 10.0, "pm10": 15.0, "nitrogen_dioxide": 3.0, "ozone": 4.0},
                     "fetched_at": "x"}
        with mock.patch("forecasting.live.get_city_dashboard", side_effect=_slow(dashboard)), \
             mock.patch("forecasting.live.fetch_all_cities_current", side_effect=_slow([])), \
             mock.patch("forecasting.live.load_snapshot", side_effect=_slow(object())), \
             mock.patch("forecasting.live.snapshot_city_view", side_effect=_slow(None)), \
             mock.patch("forecasting.openaq.is_configured", return_value=True), \
             mock.patch("forecasting.openaq.fetch_city_latest_table", side_effect=_slow([])):
            resp = CLIENT.get("/live?city=Delhi")
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(set(idents)), 3)

    def test_live_place_dashboard(self):
        # Level 3.87: ?place= geocodes and drives the coords dashboard +
        # nearby-station OpenAQ table; snapshot/station cards key off the label.
        place = {"name": "London", "lat": 51.5, "lon": -0.12, "country": "United Kingdom"}
        hourly = pd.DataFrame({"Timestamp": pd.to_datetime(["2026-12-11 00:00", "2026-12-11 01:00"]),
                               "pm2_5_cams": [10.0, 12.0]})
        dashboard = {"hourly": hourly,
                     "weather_current": {"temperature_2m": 9.0, "relative_humidity_2m": 70.0,
                                         "wind_speed_10m": 4.0, "surface_pressure": 1005.0},
                     "aq_current": {"pm2_5": 12.0, "pm10": 18.0, "nitrogen_dioxide": 8.0, "ozone": 30.0},
                     "fetched_at": "x"}
        empty_snap = pd.DataFrame({"City": [], "Station Name": [],
                                   "Timestamp": pd.Series(dtype="datetime64[ns]")})
        with mock.patch("forecasting.geo.resolve_place", return_value=place), \
             mock.patch("forecasting.live.get_city_dashboard_coords", return_value=dashboard) as dash_mock, \
             mock.patch("forecasting.live.fetch_all_cities_current", return_value=[]), \
             mock.patch("forecasting.live.load_snapshot", return_value=empty_snap), \
             mock.patch("forecasting.openaq.is_configured", return_value=True), \
             mock.patch("forecasting.openaq.fetch_latest_table_coords", return_value=[]) as latest_mock:
            resp = CLIENT.get("/live?place=London")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"London, United Kingdom", resp.data)
        # Level 3.88: place marker also lands in the map's tojson payload.
        self.assertGreaterEqual(resp.data.count(b"London, United Kingdom"), 2)
        dash_mock.assert_called_once_with(51.5, -0.12, "London, United Kingdom", force=False)
        latest_mock.assert_called_once()

    def test_live_openaq_auth_error_is_friendly(self):
        # Level 3.89: a 401 from OpenAQ surfaces as actionable guidance,
        # not a raw "HTTP Error 401: Unauthorized".
        hourly = pd.DataFrame({"Timestamp": pd.to_datetime(["2026-12-11 00:00"]), "pm2_5_cams": [10.0]})
        dashboard = {"hourly": hourly,
                     "weather_current": {"temperature_2m": 9.0, "relative_humidity_2m": 70.0,
                                         "wind_speed_10m": 4.0, "surface_pressure": 1005.0},
                     "aq_current": {"pm2_5": 12.0, "pm10": 18.0, "nitrogen_dioxide": 8.0, "ozone": 30.0},
                     "fetched_at": "x"}
        empty_snap = pd.DataFrame({"City": [], "Station Name": [],
                                   "Timestamp": pd.Series(dtype="datetime64[ns]")})
        with mock.patch("forecasting.live.get_city_dashboard", return_value=dashboard), \
             mock.patch("forecasting.live.fetch_all_cities_current", return_value=[]), \
             mock.patch("forecasting.live.load_snapshot", return_value=empty_snap), \
             mock.patch("forecasting.openaq.is_configured", return_value=True), \
             mock.patch("forecasting.openaq.fetch_city_latest_table",
                        side_effect=Exception("HTTP Error 401: Unauthorized")):
            resp = CLIENT.get("/live?city=Delhi")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"quota is exhausted", resp.data)
        self.assertNotIn(b"HTTP Error 401", resp.data)

    def test_live_place_unresolvable_message(self):
        empty_snap = pd.DataFrame({"City": [], "Station Name": [],
                                   "Timestamp": pd.Series(dtype="datetime64[ns]")})
        with mock.patch("forecasting.geo.resolve_place", return_value=None), \
             mock.patch("forecasting.live.get_city_dashboard_coords") as dash_mock, \
             mock.patch("forecasting.live.fetch_all_cities_current", return_value=[]), \
             mock.patch("forecasting.live.load_snapshot", return_value=empty_snap), \
             mock.patch("forecasting.openaq.is_configured", return_value=False):
            resp = CLIENT.get("/live?place=NowhereZZZ")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Could not find place", resp.data)
        dash_mock.assert_not_called()

    def test_robots_and_sitemap(self):
        # Level 3.58: crawlers' unconditional requests no longer 404.
        resp = CLIENT.get("/robots.txt")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"User-agent: *", resp.data)
        self.assertIn(b"Sitemap:", resp.data)
        resp = CLIENT.get("/sitemap.xml")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"<urlset", resp.data)
        for path in (b"/lookup", b"/forecast", b"/live", b"/prediction"):
            self.assertIn(path, resp.data)
        # SVG favicon asset linked from base.html.
        resp = CLIENT.get("/static/favicon.svg")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"AQI", resp.data)
        home = CLIENT.get("/")
        self.assertIn(b"favicon.svg", home.data)

    def test_a11y_fixes_present(self):
        # Level 3.57 Lighthouse fixes: btn contrast vars, prose-link underline,
        # solid focus outline, Leaflet hit areas; toggle name set by JS sync().
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("--btn-bg: #155e75", css)
        self.assertIn("--btn-bg: #0369a1", css)
        self.assertIn("background: var(--btn-bg)", css)
        self.assertIn("p a:not(.btn)", css)
        self.assertIn(".leaflet-marker-icon.leaflet-interactive", css)
        self.assertIn("outline: 3px solid var(--accent)", css)
        base = (app_module.BASE_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertNotIn('aria-label="Toggle dark mode"', base)
        self.assertIn("toggle dark mode", base)

    def test_theme_three_way_system(self):
        # Level 3.79: Light/Dark/Auto with live OS following; CSS-span labels
        # keyed by data-theme-mode; theme-color metas follow resolved theme.
        base = (app_module.BASE_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn("dataset.themeMode", base)
        self.assertIn("'system'", base)
        self.assertIn("mq.addEventListener('change', apply)", base)
        self.assertIn('id="themeColorLight"', base)
        self.assertIn('id="themeColorDark"', base)
        # Level 3.84: symbols, not names — three inline SVG glyphs in spans.
        self.assertEqual(base.count("<svg"), 3)
        self.assertIn('class="t-auto"', base)
        self.assertNotIn("Light theme</span>", base)
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme-mode="system"] .theme-toggle .t-auto', css)
        self.assertIn('html[data-theme-mode="dark"] .theme-toggle .t-dark', css)

    def test_live_map_uses_esri_tiles(self):
        # Level 3.59: OSM tile servers 403-blocked automated traffic and CARTO
        # free tiles require an API key; Esri Canvas basemaps are key-free and
        # theme-aware. CSP must allowlist the Esri tile host (and only it).
        live = (app_module.BASE_DIR / "templates" / "live.html").read_text(encoding="utf-8")
        self.assertIn("server.arcgisonline.com", live)
        # Level 3.78: SRI on every CDN asset (2 css + 2 js), with crossorigin.
        self.assertEqual(live.count('integrity="sha384-'), 4)
        self.assertEqual(live.count('crossorigin="anonymous"'), 4)
        self.assertIn("World_Dark_Gray_Base", live)
        self.assertIn("World_Light_Gray_Base", live)
        self.assertIn("{z}/{y}/{x}", live)  # Esri order, not the usual {z}/{x}/{y}
        self.assertNotIn("tile.openstreetmap.org", live)
        self.assertNotIn("basemaps.cartocdn.com", live)
        resp = CLIENT.get("/")
        csp = resp.headers.get("Content-Security-Policy", "")
        self.assertIn("server.arcgisonline.com", csp)
        self.assertNotIn("tile.openstreetmap.org", csp)
        self.assertNotIn("basemaps.cartocdn.com", csp)

    def test_asset_versioning_and_map_hints(self):
        # Level 3.60: ?v=<level> on static assets (12h cache safety); Leaflet
        # deferred with DOMContentLoaded init; preconnect to the tile host.
        resp = CLIENT.get("/")
        self.assertIn(f"css/app.css?v={app_module.LEVEL_VERSION}".encode(), resp.data)
        self.assertIn(f"favicon.svg?v={app_module.LEVEL_VERSION}".encode(), resp.data)
        live = (app_module.BASE_DIR / "templates" / "live.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="preconnect" href="https://server.arcgisonline.com">', live)
        self.assertIn('<script defer src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"', live)
        self.assertIn("addEventListener('DOMContentLoaded'", live)

    def test_live_map_clustering(self):
        # Level 3.61: dense pins cluster (no overlapping hit boxes); plain
        # layerGroup fallback if the plugin fails; pin CSS img-scoped so
        # cluster divIcons keep their own 44px anchor.
        live = (app_module.BASE_DIR / "templates" / "live.html").read_text(encoding="utf-8")
        self.assertIn("leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js", live)
        self.assertIn("markerClusterGroup", live)
        self.assertIn("L.layerGroup()", live)
        self.assertIn("map-cluster", live)
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("img.leaflet-marker-icon.leaflet-interactive", css)
        self.assertIn(".map-cluster", css)

    def test_theme_toggle_swaps_map_basemap(self):
        # Level 3.67: clicking the dark-mode toggle swaps the Esri tile layer
        # live (no reload); reduced-motion kills transitions/animations too.
        live = (app_module.BASE_DIR / "templates" / "live.html").read_text(encoding="utf-8")
        self.assertIn("themeToggle", live)
        self.assertIn("tileUrlForTheme", live)
        self.assertIn("removeLayer", live)
        self.assertIn("applyTileTheme", live)  # 3.79: also on OS theme change
        self.assertIn("osTheme.addEventListener('change'", live)
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("transition: none !important", css)
        self.assertIn("animation: none !important", css)

    def test_layout_overhaul_present(self):
        # Level 3.68: 1240px shell, no-wrap header, split result rows,
        # wide home cards, taller map (CSS) + split wrappers in templates.
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("max-width: 1240px", css)
        self.assertIn(".split", css)
        self.assertIn(".grid-cards", css)
        self.assertIn("#map { height: 440px", css)
        for name in ("lookup.html", "forecast.html"):
            tpl = (app_module.BASE_DIR / "templates" / name).read_text(encoding="utf-8")
            self.assertIn('class="split"', tpl, name)
        index = (app_module.BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertIn("grid grid-cards", index)

    def test_detect_numeric_inputs(self):
        # Level 3.72: all 11 pollutant fields are numeric inputs (browser
        # validation + mobile numeric keyboards), no free-text inputs left.
        tpl = (app_module.BASE_DIR / "templates" / "prediction.html").read_text(encoding="utf-8")
        self.assertEqual(tpl.count('type="number" min="0" step="any" inputmode="decimal"'), 11)
        # Only the free-text city input remains text (3.85 worldwide datalist).
        self.assertEqual(tpl.count('<input type="text"'), 1)

    def test_mobile_header_structure(self):
        # Level 3.69: toggle is a .nav-inner child AFTER </nav> (so <=980px
        # CSS can put brand+toggle on row 1, links scrolling on row 2), and
        # the 220px field basis is disabled in the <=720px column form.
        base = (app_module.BASE_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertLess(base.index("</nav>"), base.index('id="themeToggle"'))
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".site-header nav { order: 3; width: 100%", css)
        self.assertIn(".field { flex-basis: auto; }", css)

    def test_print_stylesheet_present(self):
        # Level 3.70: print hides chrome/forms/map, forces light variables
        # (incl. from dark theme) and chart-class fills, unbreaks cards.
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        print_block = css[css.index("@media print"):]
        self.assertIn(".site-header", print_block)
        self.assertIn("display: none !important", print_block)
        self.assertIn(':root[data-theme="dark"]', print_block)
        self.assertIn("--bg: #ffffff", print_block)
        self.assertIn(".chart-panel", print_block)
        self.assertIn(".card:has(#map)", print_block)
        self.assertIn("break-inside: avoid", print_block)

    def test_upstream_timeouts_bounded_and_forced_colors(self):
        # Level 3.81: request-path Open-Meteo timeouts are 15-20s (not 60-120s);
        # forced-colors media block present for Windows High Contrast users.
        live_src = (app_module.BASE_DIR / "forecasting" / "live.py").read_text(encoding="utf-8")
        self.assertIn("pool.submit(_fetch_json, weather_url, 15)", live_src)
        lf_src = (app_module.BASE_DIR / "forecasting" / "live_forecast.py").read_text(encoding="utf-8")
        self.assertIn('_fetch_json(url, timeout=20)', lf_src)
        data_src = (app_module.BASE_DIR / "forecasting" / "data.py").read_text(encoding="utf-8")
        self.assertIn("timeout=15", data_src)
        self.assertNotIn("timeout=120", data_src)
        openaq_src = (app_module.BASE_DIR / "forecasting" / "openaq.py").read_text(encoding="utf-8")
        self.assertIn("timeout=30", openaq_src)  # Level 3.82: was 90s in _get
        self.assertNotIn("timeout=90", openaq_src)
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("@media (forced-colors: active)", css)

    def test_no_legacy_static_assets(self):
        # Level 3.65: the FreeHTML5 bundle (sass/js/fonts/images/legacy css)
        # was deleted; templates may reference only app.css + favicon.svg.
        static = app_module.BASE_DIR / "static"
        for gone in ("sass", "js", "fonts", "images"):
            self.assertFalse((static / gone).exists(), gone)
        for gone in ("style.css", "bootstrap.css", "icomoon.css", "flexslider.css"):
            self.assertFalse((static / "css" / gone).exists(), gone)
        self.assertTrue((static / "css" / "app.css").exists())
        self.assertTrue((static / "favicon.svg").exists())
        referenced = set()
        for tpl in (app_module.BASE_DIR / "templates").glob("*.html"):
            referenced.update(re.findall(r"filename='([^']+)'", tpl.read_text(encoding="utf-8")))
        self.assertEqual(referenced, {"css/app.css", "favicon.svg"})

    def test_home_top_cities_strip(self):
        # Level 3.56: homepage hero carries snapshot top/bottom city chips.
        resp = CLIENT.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Highest AQI", resp.data)
        self.assertIn(b"Chittoor", resp.data)  # worst city in committed home_top_cities.json
        self.assertIn(b"chip-aqi", resp.data)
        self.assertIn(b'value="Delhi" selected', resp.data)  # Level 3.83 preselect

    def test_lookup_result_has_severity_meter(self):
        fake = {"city": "Delhi", "date": "2026-01-01", "aqi": 428, "category": "Severe",
                "dominant": "PM2.5", "advisory": "Stay indoors.", "source_label": "CPCB measured snapshot",
                "stations_reporting": 40, "hours": 168, "ml_category": "Very Poor",
                "ml_agrees": False, "pollutants": [("PM2.5", 260.0, "µg/m³")], "weather": None}
        with mock.patch("forecasting.lookup.build_lookup", return_value=fake):
            resp = CLIENT.post("/lookup", data={"city": "Delhi", "date": "2026-01-01"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"aqi-meter", resp.data)
        self.assertIn(b"result-card", resp.data)

    def test_dark_mode_wiring_present(self):
        # Level 3.55: toggle + persisted/OS init in base, dark palette + chart overrides in CSS.
        base = (app_module.BASE_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn('id="themeToggle"', base)
        self.assertIn("localStorage", base)
        self.assertIn("prefers-color-scheme: dark", base)
        css = (app_module.BASE_DIR / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn('[data-theme="dark"]', css)
        self.assertIn(".chart-forecast", css)

    def test_no_legacy_template_chrome(self):
        # Level 3.54 UI rewrite: no FreeHTML5/gtco/modern-ui leftovers in any template.
        for template in sorted((app_module.BASE_DIR / "templates").glob("*.html")):
            with self.subTest(template=template.name):
                text = template.read_text(encoding="utf-8")
                for marker in ("gtco-", "modern-ui.css", "FreeHTML5", "jquery"):
                    self.assertNotIn(marker, text)


if __name__ == "__main__":
    unittest.main()
