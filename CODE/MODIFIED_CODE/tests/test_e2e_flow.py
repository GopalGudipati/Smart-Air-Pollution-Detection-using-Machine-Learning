"""Level-3.36 end-to-end test: /load -> /view -> /preprocess -> /model -> /prediction in one session.

These routes had no automated coverage (the session rewiring in Level 3.25 touched all of
them). Uses a small deterministic synthetic dataset (3 cities x 120 days) and Logistic
Regression so it runs in seconds in the light CI job. The routes write artifacts
(models/metrics.json, models/last_model.joblib, data/preprocessed_v2.csv); the test backs
them up byte-for-byte and restores them in a finally block, so the working tree is untouched.
"""
import io
import unittest

import numpy as np
import pandas as pd

import app as app_module

COLUMNS = ["City", "Date", "PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
           "Benzene", "Toluene", "Xylene"]
PREDICT_FORM = {"city": "Delhi", "date": "2024-03-15", "PM10": "240", "NO": "25", "NO2": "95",
                "NOx": "115", "NH3": "18", "CO": "2.8", "SO2": "24", "O3": "38",
                "Benzene": "3.5", "Toluene": "9", "Xylene": "2.5"}


def _synthetic_csv_bytes():
    rng = np.random.RandomState(42)
    dates = pd.date_range("2024-01-01", periods=120, freq="D").strftime("%Y-%m-%d")
    frames = []
    for city, pm25_mean in (("Delhi", 160.0), ("Mumbai", 70.0), ("Chennai", 50.0)):
        n = len(dates)
        pm25 = np.clip(rng.normal(pm25_mean, pm25_mean * 0.25, n), 5, None)
        frame = pd.DataFrame({
            "City": city, "Date": dates, "PM2.5": pm25,
            "PM10": np.clip(pm25 * 1.4 + rng.normal(0, 8, n), 5, None),
            "NO": np.clip(pm25 * 0.15 + rng.normal(0, 3, n), 0.1, None),
            "NO2": np.clip(pm25 * 0.4 + rng.normal(0, 6, n), 0.1, None),
            "NOx": np.clip(pm25 * 0.5 + rng.normal(0, 7, n), 0.1, None),
            "NH3": np.clip(rng.normal(8, 3, n), 0.1, None),
            "CO": np.clip(rng.normal(1.2, 0.4, n), 0.05, None),
            "SO2": np.clip(rng.normal(15, 5, n), 0.1, None),
            "O3": np.clip(rng.normal(40, 15, n), 1, None),
            "Benzene": np.clip(rng.normal(2, 1, n), 0.05, None),
            "Toluene": np.clip(rng.normal(5, 2, n), 0.05, None),
            "Xylene": np.clip(rng.normal(1, 0.5, n), 0.05, None),
        })
        frames.append(frame)
    csv_text = pd.concat(frames, ignore_index=True)[COLUMNS].to_csv(index=False)
    return io.BytesIO(csv_text.encode())


def _backup(path):
    return path.read_bytes() if path.exists() else None


def _restore(path, data):
    if data is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(data)


class TestUploadTrainPredictFlow(unittest.TestCase):
    def test_full_flow_in_one_session(self):
        artifacts = {
            app_module.METRICS_FILE: _backup(app_module.METRICS_FILE),
            app_module.LAST_MODEL: _backup(app_module.LAST_MODEL),
            app_module.DATA_DIR / "preprocessed_v2.csv": _backup(app_module.DATA_DIR / "preprocessed_v2.csv"),
        }
        sessions_before = set(app_module._SESSION_STATES)
        client = app_module.webapp.test_client()
        try:
            resp = client.post("/load", data={"file": (_synthetic_csv_bytes(), "synthetic.csv")},
                               content_type="multipart/form-data")
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Data Loaded Successfully (360 rows", resp.data)

            resp = client.get("/view")
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Delhi", resp.data)

            resp = client.post("/preprocess", data={"split": "20"})
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Preprocessed: kept 360/360 rows from 3 cities", resp.data)
            self.assertIn(b"Time split at", resp.data)

            resp = client.post("/model", data={"algo": "1"})  # Logistic Regression (fast, CI-safe)
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Logistic Regression", resp.data)
            self.assertIn(b"Model saved; it will be used on the Prediction page.", resp.data)
            self.assertTrue(app_module.LAST_MODEL.exists())

            # Same session: prediction uses the freshly trained session pipeline.
            resp = client.post("/prediction", data=PREDICT_FORM)
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Predicted AQI Category:", resp.data)

            # Fresh visitor (no session pipeline): falls back to the saved last_model file.
            fresh = app_module.webapp.test_client()
            resp = fresh.post("/prediction", data=PREDICT_FORM)
            self.assertEqual(resp.status_code, 200)
            self.assertIn(b"Predicted AQI Category:", resp.data)
        finally:
            for path, data in artifacts.items():
                _restore(path, data)
            app_module._evict_cached_model(app_module.LAST_MODEL)
            for token in set(app_module._SESSION_STATES) - sessions_before:
                app_module._SESSION_STATES.pop(token, None)

    def test_preprocess_requires_upload_in_same_session(self):
        # A different visitor who never uploaded must be refused (Level 3.25 isolation),
        # even though another session's flow exists in principle.
        fresh = app_module.webapp.test_client()
        resp = fresh.post("/preprocess", data={"split": "20"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"upload the required dataset first", resp.data)
        resp = fresh.post("/model", data={"algo": "1"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"upload and preprocess a dataset first", resp.data)


if __name__ == "__main__":
    unittest.main()
