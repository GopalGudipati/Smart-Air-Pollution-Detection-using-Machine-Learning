# Level 3.7 — Extended retrain (all horizons) + OpenAQ accumulation + Docker

## A. All-horizon future holdouts & extended retrain (`forecasting/retrain_extended.py`)

Segments on one continuous hourly grid per city: CPCB 2017–2023 + CPCB snapshot week
(2025-12-25…2026-01-01) + OpenAQ Delhi segment (2026-11-26…2026-12-10, 336 city-hours,
via `forecasting/ingest_openaq.py`). Shipped models were trained on targets ≤ 2022-08-07,
so both later segments are genuine future holdouts for them. RMSE (shipped model vs persistence):

| Horizon | Snapshot week (n) shipped / persistence | OpenAQ Delhi segment (n) shipped / persistence |
|---|---|---|
| +1h | 22.9 / 22.2 (n=1680) | 31.3 / 33.9 (n=335) |
| +24h | 60.5 / 47.7 (n=1450) | 96.4 / 108.4 (n=312) |
| +72h | 87.0 / 63.0 (n=970) | 109.9 / 131.2 (n=264) |
| +168h | 113.0 / 59.1 (n=10, caveat: 1 origin/city) | 139.2 / 142.9 (n=168) |

Reading: on the pooled snapshot week persistence beats the shipped model at every horizon
(severe stable regime + imputed 168h lag across the 2024–25 gap); on the volatile Delhi-only
OpenAQ fortnight the shipped model beats persistence at every horizon. Forecast skill is
regime-dependent — the honest headline (see Level 3.6 for per-city detail). Extended CatBoost
models retrained per horizon on ~544–556k usable measured origins each:
`models_forecast/forecast_model_h{h}_extended.joblib` (their snapshot/OpenAQ metrics are
in-sample; see `models_forecast/extended_evaluation.json`).

**App wiring:** `/forecast` in **snapshot mode now uses the extended model** for the chosen
horizon when present (dataset/live/openaq modes still use the shipped models, preserving the
benchmark behaviour). Verified: snapshot Delhi +24h **378.5 Very Poor** (current 429),
Mumbai **134.6 Moderate**; dataset mode unchanged (362.3).

## B. OpenAQ accumulation ingestion (`forecasting/ingest_openaq.py`)
```powershell
python -m forecasting.ingest_openaq                 # all 10 cities (several minutes, paced)
python -m forecasting.ingest_openaq --cities Delhi  # single city (~1-3 min first run)
```
Writes `data/hourly_openaq_extended.csv.gz` + `data/openaq_ingest_log.json`; the retrain script
picks the segment up automatically. Proof run this session: Delhi 336 city-hours,
2026-11-26 17:00 … 2026-12-10 16:00 IST, AQI missing 0.0%. Rename outputs weekly
(e.g. `hourly_openaq_YYYY-WW.csv.gz`) to accumulate a long measured history, then retrain —
each new segment first serves as a future holdout for the previous models.

**Rate-limit safety (free tier 60/min, 2,000/hour per key):** request starts paced to
~54/min globally, 429/5xx retry with `Retry-After`/backoff, locations cached 30 min,
frame builder restricted to nearest 15 fresh locations × AQI-relevant sensors.
First-load times in the app: `/live` OpenAQ table ~34s, `/forecast` OpenAQ mode ~146s,
then served from the 30-minute cache. (An unpaced 8-worker burst hit HTTP 429 in testing —
that failure mode is what the pacing fixes.)

## C. Tests
`python -m unittest discover -s tests -v` — **15 tests**: NAQI boundaries/dominant pollutant,
forecast-feature leakage alignment (target/lags/rolling exact on synthetic data), time-split
disjointness, snapshot hourly aggregation, OpenAQ conversions/parsing/freshness/no-key behaviour.

## D. Docker (verified)
```powershell
cd CODE\MODIFIED_CODE
docker build -t smart-air-pollution:level37 .
docker run -d -p 5000:5000 --env-file .env smart-air-pollution:level37   # --env-file optional (OpenAQ)
```
Verified 2026-12-10: image builds; container serves `GET /` 200 after ~10s startup and
`POST /forecast` (dataset Delhi +24h) returns 362.3 inside the container; `/app/.env` is
**absent** from the image (`.dockerignore` excludes it and both venvs). `FLASK_HOST`/`FLASK_DEBUG`
env vars control binding (defaults `127.0.0.1`/debug on for local dev; Dockerfile sets `0.0.0.0`/off).

## Files
- `forecasting/retrain_extended.py` (all-horizon holdouts + retrains), `forecasting/ingest_openaq.py`
- `models_forecast/forecast_model_h*_extended.joblib`, `models_forecast/extended_evaluation.json`
- `data/hourly_openaq_extended.csv.gz`, `data/openaq_ingest_log.json`
- `Dockerfile`, `.dockerignore`, `tests/test_aqi_features.py` (+ existing `test_openaq.py`)
- `notebooks/06_extended_all_horizons.ipynb`
