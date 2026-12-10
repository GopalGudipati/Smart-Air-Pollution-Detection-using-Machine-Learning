# Level 3.5 — Live/measured origins for the Level-2 forecaster (`/forecast?mode=`)

The Level-2 model (`models_forecast/forecast_model_h{h}.joblib`, trained on CPCB city-median
AQI 2017–2023 + ERA5 weather) can now be run from three forecast origins. Pick via the
**Data mode** dropdown on `/forecast`:

| Mode | Origin | AQI history fed to the model | Weather fed to the model | Status |
|---|---|---|---|---|
| `dataset` (default, unchanged) | 2023-12-31 23:00 | CPCB measured 2017–2023 | ERA5 (training file) | Reproducible benchmark origin |
| `snapshot` | **2026-01-01 05:00 IST** | CPCB **measured** snapshot week aggregated to city-hour median NAQI | ERA5 for that week | ✅ Freshest measured origin available keyless — preferred |
| `live` | **current hour** (cached 30 min) | CAMS-model AQI, last 14 days (NAQI computed from CAMS pollutants) | Open-Meteo weather-forecast history | ⚠️ Experimental demo only — see validation below |

## Verified runs (2026-12-10)
- Snapshot mode, +24h: Delhi measured AQI 429.0 → predicted **346.8 (Very Poor)** at 2026-01-02 05:00; Mumbai 101.5 → **119.7 (Moderate)**. (Level 3.7: extended models — Delhi 378.5, Mumbai 134.6. Level 3.9: 50% persistence blend now applied — Delhi 404.4 Severe, Mumbai 104.8; see `README_LEVEL37.md`/`README_LEVEL39.md`.)
- Live mode, +24h: Delhi CAMS-AQI 118.0 at 2026-12-10 17:00 IST → predicted **179.4 (Moderate)**; Mumbai 156.0 → 157.5 (Moderate). *Values move hourly — rerun to see current ones.*
- Dataset mode unchanged: Delhi 369 → 362.3 (regression-checked).

## CAMS domain-shift validation (why `live` is labelled experimental)
CAMS-derived hourly AQI vs CPCB measured city AQI over the same snapshot week (169 overlapping hours each):

| City | Correlation | RMSE | MAE | Bias (CAMS−CPCB) | Mean CPCB | Mean CAMS |
|---|---|---|---|---|---|---|
| Delhi | 0.25 | 118.8 | 101.7 | −72.0 | 380.7 | 308.7 |
| Mumbai | 0.24 | 107.1 | 81.2 | +55.0 | 125.9 | 180.9 |

Correlation ≈ 0.25 is weak: CAMS (~45 km grid, model) does not track station-measured hourly AQI
closely, and its level is biased differently per city. Feeding it into a CPCB-trained model is a
distribution mismatch — useful as a live demo of the plumbing, **not** a reliable forecast.
The snapshot mode avoids this entirely (measured inputs, same origin-week weather from ERA5).

## Hourly ingestion job
```powershell
python -m forecasting.ingest_hourly                              # snapshot -> data/hourly_snapshot_extended.csv.gz (1,690 rows) + data/ingest_log.json
python -m forecasting.ingest_hourly --refresh-snapshot           # re-download latest-air-quality.parquet first
python -m forecasting.ingest_hourly --validate-cams Delhi Mumbai # re-run CAMS-vs-CPCB validation into the log
```
Schedule hourly with Windows Task Scheduler / cron in a deployment. The job replaces the extended
table from the current snapshot file each run; point it at a future live feed writing the same
schema (`City, Timestamp, AQI, stations_reporting, temp_c, humidity_pct, wind_speed_kph,
wind_direction_deg, pressure_hpa, precipitation_mm`) and `/forecast?mode=snapshot` picks it up.

**CPCB direct-feed probe (2026-12-10):** the `dataRepository/*` endpoints used by
Vonter/india-cpcb-aqi's `fetch.py` now return **HTTP 404** (the CCR portal was redesigned;
`https://airquality.cpcb.gov.in/ccr/` is the new Angular app). Direct per-station year-file
ingestion would need reverse-engineering the new portal's API — fragile for a student project,
so the maintained snapshot parquet remains the measured source. OpenAQ v3 (free key required)
is the documented alternative if a key is available.

## Files
- `forecasting/live_forecast.py` — snapshot hourly builder (per-row NAQI → hourly median), CAMS live builder (CO µg/m³→mg/m³ conversion included), CAMS-vs-CPCB validation
- `forecasting/ingest_hourly.py` — ingestion CLI + `data/ingest_log.json`
- `app.py` `/forecast` — `mode` parameter (dataset/snapshot/live), 30-min live cache, per-mode notes on page
- `templates/forecast.html` — Data mode selector
- `notebooks/04_live_forecast.ipynb` — walkthrough with verified outputs
- `data/hourly_snapshot_extended.csv.gz` — ingested measured snapshot table (10 cities × 169 hours)
