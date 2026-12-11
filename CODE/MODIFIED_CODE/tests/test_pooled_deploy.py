"""Level-3.51: _deploy_staged backup-once semantics (dummy files, no catboost needed)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from forecasting import train_forecast_allcities as train_mod

PAIRS = [
    ("_pooled.joblib", ".joblib"),
    ("_pooled_extended.joblib", "_extended.joblib"),
    ("_q10_pooled_extended.joblib", "_q10_extended.joblib"),
    ("_q90_pooled_extended.joblib", "_q90_extended.joblib"),
]


def _setup(md: Path, pooled_tag=b"pooled"):
    for h in train_mod.HORIZONS:
        for staging_suffix, canonical_suffix in PAIRS:
            (md / f"forecast_model_h{h}{canonical_suffix}").write_bytes(b"cityaware" + canonical_suffix.encode())
            (md / f"forecast_model_h{h}{staging_suffix}").write_bytes(pooled_tag + canonical_suffix.encode())


class TestDeployStaged(unittest.TestCase):
    def test_first_deploy_backs_up_then_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp)
            _setup(md)
            with mock.patch.object(train_mod, "MODEL_DIR", md):
                deployed = train_mod._deploy_staged()
            self.assertEqual(len(deployed), 16)
            self.assertEqual((md / "forecast_model_h24.joblib").read_bytes(), b"pooled.joblib")
            self.assertEqual((md / "forecast_model_h24_cityaware_backup.joblib").read_bytes(),
                             b"cityaware.joblib")
            self.assertEqual((md / "forecast_model_h72_q90_extended.joblib").read_bytes(),
                             b"pooled_q90_extended.joblib")
            self.assertEqual((md / "forecast_model_h72_q90_extended_cityaware_backup.joblib").read_bytes(),
                             b"cityaware_q90_extended.joblib")

    def test_second_deploy_preserves_original_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp)
            _setup(md)
            with mock.patch.object(train_mod, "MODEL_DIR", md):
                train_mod._deploy_staged()
                _setup(md, pooled_tag=b"pooled-v2")  # fresh staging bytes; canonical now pooled-v1
                # _setup reset canonical to cityaware bytes -- restore pooled-v1 as canonical
                # to simulate the real sequence (canonical holds v1 pooled after deploy 1):
                (md / "forecast_model_h24.joblib").write_bytes(b"pooled.joblib")
                train_mod._deploy_staged()
            self.assertEqual((md / "forecast_model_h24.joblib").read_bytes(), b"pooled-v2.joblib")
            # Backup still holds the ORIGINAL city-aware bytes, never overwritten.
            self.assertEqual((md / "forecast_model_h24_cityaware_backup.joblib").read_bytes(),
                             b"cityaware.joblib")

    def test_missing_staging_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(train_mod, "MODEL_DIR", Path(tmp)):
                with self.assertRaises(FileNotFoundError):
                    train_mod._deploy_staged()


if __name__ == "__main__":
    unittest.main()
