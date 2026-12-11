# Level 3.51 — Weekly cycle retrains pooled models (silent-overwrite hazard fixed)

## The hazard (caught by review before Monday's first automated run)
`scripts/weekly_update.ps1` still invoked `forecasting.retrain_extended`, which writes
**city-aware** models to the canonical serving names (`forecast_model_h*_extended.joblib`).
Since Level 3.50 those names hold the pooled city-blind models — Monday's unattended run
would have silently overwritten them, degrading snapshot-mode forecasts for 273 non-core
cities to the city-aware zero-city fallback while everything still "worked".

## Fix
- `forecasting/train_forecast_allcities.py` gains `--deploy` + `_deploy_staged()`:
  copies staging (`*_pooled*`) models to canonical serving names, backing up each
  canonical city-aware file to `*_cityaware_backup.joblib` **the first time only**
  (the Level-3.50 backups are never overwritten by later weekly deploys). Missing
  staging files raise instead of deploying partially. Parent mode deploys after all
  horizons; `--horizon N --deploy` deploys just that horizon.
- CatBoost import moved inside `build_pooled_pipeline` (lazy, `ml_pipeline` precedent)
  so the deploy helper is importable in the light CI job.
- `weekly_update.ps1`: retrain step now runs
  `python -m forecasting.train_forecast_allcities --deploy` (title/header updated).
  `blend_evaluation` afterwards now evaluates the actually-served pooled models —
  more correct than before. `retrain_extended.py` remains for historical holdout
  evaluation only; `extended_evaluation.json` is no longer refreshed weekly.

## Verification
- New `tests/test_pooled_deploy.py` (3 tests, no CatBoost needed): first deploy backs up
  originals byte-for-byte and copies staging; second deploy updates canonicals while
  preserving the original city-aware backup; missing staging raises `FileNotFoundError`.
- `weekly_update.ps1` PowerShell parse check passes; the pooled training path itself was
  proven end-to-end at Level 3.50 (this level changes only *which* script the weekly
  cycle invokes and the staging→canonical deploy step).
- 91 tests total pass; ruff clean. Docs regenerated to 3.51 (app level stays **3.50** —
  no app-code change; the serving models' provenance is what changed).

## Files
- `forecasting/train_forecast_allcities.py` (`_deploy_staged`, `--deploy`, lazy CatBoost import)
- `scripts/weekly_update.ps1` (pooled retrain step + header notes)
- `tests/test_pooled_deploy.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL351.md` (this file), `README.md` row
