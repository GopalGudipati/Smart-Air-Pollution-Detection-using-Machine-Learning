# Level 3.92 — CI fix (no-catboost model loads degrade to 503)

## Diagnosis
The GitHub Actions `test` job failed (lint green) while the full local
suite passed. CI deliberately installs only light deps
(pandas/numpy/scikit-learn/joblib/flask — no catboost/pyarrow), so any
path that actually *unpickles* the committed CatBoost pipelines crashes
with `ModuleNotFoundError: catboost`. Reproduced locally by blocking
catboost/pyarrow imports in the test run: unmocked predict/forecast-model
loads 500'd. (Pyarrow is fine — nothing in the app import path needs it;
only catboost matters.)

## Fix (app-level, not test-level)
- `_load_cached_model`: load first, evict only on success, and translate
  `ImportError`/`ModuleNotFoundError` into `ForecastUnavailable(503)`
  ("Saved model could not be loaded … missing ML library, e.g. catboost").
  Failed loads are never cached. Forecast routes already map
  `ForecastUnavailable` to graceful JSON/page messages; quantifier loads
  are inside the existing try/except that drops intervals.
- `load_saved_pipeline`: skips unloadable files and returns None, so
  `/prediction` shows its existing "No trained model found" message and
  `/api/v1/predict` returns its existing 503 — instead of a raw 500.
- `ForecastUnavailable` moved above the loader (was defined mid-file).
- `LEVEL_VERSION` → **3.92**.

## Verification
- **Tests**: new `test_unloadable_model_degrades_to_503` (mocked
  ModuleNotFoundError → 503 + not cached; both saved paths failing → None).
  **136 tests pass** locally, ruff clean.
- **CI-simulation re-run** (catboost/pyarrow blocked): remaining failures
  are (a) `test_level1_cityblind` — a *test-module* import error from its
  own `@skipUnless(find_spec("catboost"))` decorator raising under the
  blocker; in real CI `find_spec` returns None cleanly and the module
  skips as designed, and (b) the oversize-413 test returning 200 under the
  simulator's long-running worker threads (simulation artifact — passes
  in the real suite). Neither is an app defect; the app-level 500s are gone.
- Docs regenerated to 3.92 (136-test dynamic count).

## Files
- `app.py` (loader degradation, class move, level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL392.md` (this file), `README.md` row
