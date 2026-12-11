# Level 3.26 — Weekly refresh (2026-12-11) + archive-week script fix

## Run summary (`scripts/weekly_update.ps1`, no `-Push`; reviewed then committed manually)
- **Ingest**: OpenAQ measured segment for all 10 cities, 2026-11-27 12:00 → 2026-12-11 09:00–10:00
  IST (334–335 city-hours/city), written to `data/hourly_openaq_extended.csv.gz` (+ ingest log).
- **Archive**: previous segment (Dec-10 ingest) preserved under `data/archive/` (see bug fix below);
  extended grid for retraining = 837,759 rows (CPCB hourly + snapshot week + archived OpenAQ
  segments + current; OpenAQ segment rows 3,343, AQI gap 33.0%).
- **Retrain extended models** (all horizons, origins): +1h 559,028 · +24h 553,086 · +72h 549,857 ·
  +168h 545,524 → `models_forecast/forecast_model_h*_extended.joblib` (dataset-mode base models
  untouched, so dataset forecasts are byte-identical: Delhi +24h still **365.7**).
- **Blend re-evaluation on the newest OpenAQ segment** (frozen α=0.5; RMSE persist / α=0.5 / model):
  +1h 25.2 / **23.3** / 22.6 · +24h 52.4 / **48.9** / 53.4 · +72h 70.6 / **63.6** / 71.1 ·
  +168h 70.9 / **67.9** / 77.6. α=0.5 remains best-or-near-best on the newest measured segment at
  every horizon — the frozen-blend decision stands. (Snapshot-week caveat unchanged: persistence
  still wins there at ≥+24h, shipped RMSE 60.5/87.0/113.0 vs persistence 47.7/63.0/59.1.)
- **Effect on served forecasts**: snapshot-mode Delhi +24h now predicts **404.4 Severe**
  (was 409.0 with the Dec-10 extended model; origin current AQI 429.0 unchanged).

## Bug found & fixed: archive week label
`Get-Date -Format "yyyy-'W'ww"` does not expand `ww` under Windows PowerShell 5.1/.NET Framework
(and `System.Globalization.ISOWeek` does not exist there), so today's run archived to a literal
`hourly_openaq_2026-Www.csv.gz`. Verified by hash that it is the distinct Dec-10 segment (not a
copy of `2026-W50`), renamed it to `hourly_openaq_2026-W50b.csv.gz`, and fixed the script to
compute the ISO week with the Thursday rule (verified: 2026-12-11 → `2026-W50`).
Known remaining quirk (pre-existing design): a second run in the same ISO week skips archiving
because the destination exists — accumulation then relies on the already-archived segment.

## Verification
- Script's own test step: **57 tests OK** (re-run after archive rename + script fix: still OK; ruff clean).
- Local forecast sanity: dataset +24h 365.7 + interval 328.4–439.1 unchanged; snapshot +24h 404.4
  Severe with the retrained extended model; HTML page and CSV export agree with the API.

## Files
- `data/hourly_openaq_extended.csv.gz`, `data/openaq_ingest_log.json`, `data/archive/hourly_openaq_2026-W50b.csv.gz` (new)
- `models_forecast/forecast_model_h1_extended.joblib`, `..._h24_extended`, `..._h72_extended`, `..._h168_extended` (retrained)
- `models_forecast/extended_evaluation.json`, `models_forecast/blend_evaluation.json` (re-evaluated)
- `scripts/weekly_update.ps1` (ISO-week fix), `README_LEVEL326.md` (this file), `README.md` (3.26 row)

App code unchanged this level (`LEVEL_VERSION` stays 3.25; `/healthz` level is therefore still
"3.25" — the deploy signal is the snapshot-forecast value 409.0 → 404.4).
