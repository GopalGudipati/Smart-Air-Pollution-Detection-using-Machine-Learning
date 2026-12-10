# Level 3.8 — Full OpenAQ accumulation, production Docker, CI

## A. Ten-city OpenAQ ingestion (measured segment completed)
`python -m forecasting.ingest_openaq` (all cities) — paced to the free tier
(60 req/min, 2,000/hour): 2026-11-26 18:00 … 2026-12-10 16:00 IST (Ahmedabad to 17:00).

| City | City-hours | AQI missing % | Last AQI |
|---|---|---|---|
| Delhi | 335 | 0.0 | 184 |
| Mumbai | 335 | 2.1 | 160 |
| Bengaluru | 335 | 0.0 | 66 |
| Hyderabad | 335 | 12.5 | 72 |
| Chennai | 335 | 10.7 | 97 |
| Kolkata | 335 | 12.5 | 92 |
| Pune | 335 | 14.6 | 136 |
| Ahmedabad | 336 | 0.0 | 76 |
| Lucknow | 335 | 13.1 | 78 |
| Patna | 335 | 13.4 | 148 |

Output: `data/hourly_openaq_extended.csv.gz` (3,351 rows) + `data/openaq_ingest_log.json`.
Run weekly and rename outputs by week to accumulate history; `retrain_extended.py` includes
the segment automatically when present.

## B. All-horizon holdouts on the completed segment
Shipped models (trained ≤2022-08) on future segments they never saw — RMSE vs persistence.
Snapshot-week numbers unchanged from Level 3.6/3.7. New pooled OpenAQ-segment results:

| Horizon | Snapshot week shipped/persistence (n) | OpenAQ 10-city shipped/persistence (n) |
|---|---|---|
| +1h | 22.9 / 22.2 (1680) | **21.2 / 23.4 (2988) — model wins** |
| +24h | 60.5 / 47.7 (1450) | 53.1 / 52.2 (2611) |
| +72h | 87.0 / 63.0 (970) | 73.2 / 68.3 (2174) |
| +168h | 113.0 / 59.1 (10) | 81.3 / 67.2 (1412) |

Pooled across cities, persistence wins at ≥+24h on **both** future segments; the shipped model
wins only at +1h on the OpenAQ segment. (The Delhi-only segment earlier favoured the model at all
horizons — pooling 10 cities reverses that, a useful lesson in city heterogeneity.)
Extended models retrained on the full grid (837,587 city-hours incl. gap): h1 558,902 /
h24 552,953 / h72 549,724 / h168 545,402 usable origins →
`models_forecast/forecast_model_h{h}_extended.joblib`. Snapshot-mode app values now:
Delhi +24h **379.7 Very Poor** (current 429), Mumbai **108.2 Moderate**, Delhi +1h 428.0 Severe.
Dataset mode unchanged (362.3). Full detail: `models_forecast/extended_evaluation.json`.

## C. Production Docker (Gunicorn, verified)
`Dockerfile` now installs Gunicorn (image-only layer, cached) and runs
`gunicorn --workers 1 --threads 8 --timeout 300 app:webapp`.
Single worker is deliberate: OpenAQ pacing/caches are per-process, so more workers would
multiply the API request rate; 300s timeout covers paced first-loads (~146s).
Verified: rebuild, `GET /` 200 in ~2s after start, in-container `POST /forecast`
(dataset Delhi +24h) = **362.3**, data/models present in image, `/app/.env` absent.
```powershell
docker build -t smart-air-pollution:level38 .
docker run -d -p 5000:5000 --env-file .env smart-air-pollution:level38
```
Local Windows dev still uses `python app.py` (Gunicorn is Unix-only; not in `requirements.txt`).

## D. CI
`.github/workflows/tests.yml` — on push/PR: Python 3.12, light deps (`pandas numpy` only —
the 15 unit tests need nothing heavier), `python -m unittest discover -s tests -v`
from `CODE/MODIFIED_CODE`. Same 15 tests pass locally.

## Files
- `forecasting/ingest_openaq.py` (full run), `data/hourly_openaq_extended.csv.gz`, `data/openaq_ingest_log.json`
- `forecasting/retrain_extended.py` (all horizons, OpenAQ segment auto-included), extended models + `extended_evaluation.json`
- `Dockerfile` (Gunicorn), `.github/workflows/tests.yml`, `notebooks/07_full_openaq_and_prod.ipynb`
- Supersedes the Delhi-only proof run and Flask-dev-server Docker step in `README_LEVEL37.md`.
