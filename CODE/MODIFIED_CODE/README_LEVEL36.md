# Level 3.6 — Extended-history retrain + OpenAQ v3 live stations

## Part A — Retrain Level-2 on extended measured history (`forecasting/retrain_extended.py`)

**Future-holdout evaluation (headline, honest):** the shipped Level-2 +24h model (trained on
targets ≤ 2022-08-07) was applied unchanged to the unseen CPCB snapshot week
(2025-12-25…2026-01-01, 1,450 origins, measured). Result:

| Model on snapshot week (+24h) | RMSE | MAE | R² (pooled) |
|---|---|---|---|
| Shipped CatBoost (2017–2023 regime) | **60.5** | 44.7 | 0.604 |
| Persistence (current AQI) | **47.7** | 32.4 | 0.754 |

The model **underperforms persistence** in this future severe winter week. Diagnostics:
restricting to origins ≥ +48h into the week (short lags available) gives model 56.9 vs
persistence 45.0; ≥ +96h gives 58.2 vs 52.6 — so the gap is not only the imputed 168h lag
(missing for all snapshot origins due to the 2024–25 data gap), it is regime shift +
the model's shrinkage toward training-regime conditional means during a stable extreme episode.
Per-city RMSE (model vs persistence): Delhi 55.1 vs 67.4 (model wins) · Chennai 40.8 vs 46.8 (wins) ·
Ahmedabad 37.4 vs 36.0 · Bengaluru 16.4 vs 15.3 · Kolkata 65.8 vs 63.7 · Pune 65.2 vs 60.9 ·
Mumbai 21.0 vs 16.3 · Hyderabad 28.5 vs 7.0 · Lucknow 92.3 vs 70.3 · Patna 109.1 vs 38.3.
(Per-city R² over a single week is not meaningful — within-week variance is tiny for stable cities.)

**Retrained extended model:** same CatBoost pipeline refit on all 550,342 usable measured origins
(2017–2023 + snapshot week) → `models_forecast/forecast_model_h24_extended.joblib`.
Its snapshot-week RMSE (39.9) is **in-sample** (that week was in training) and is *not* a skill
claim; it is the updated deployment model. Origin check (last snapshot hour): Delhi current 429 →
shipped 346.8 vs extended **390.6**; Mumbai 101.5 → shipped 119.7 vs extended 119.2.
Full numbers: `models_forecast/extended_evaluation.json`. Reproduce everything with
`python -m forecasting.retrain_extended`. As more snapshot weeks are ingested
(`forecasting/ingest_hourly.py`), rerun this script: each new week first serves as a future
holdout for the previous model, then joins training.

## Part B — OpenAQ v3 truly-live stations (`forecasting/openaq.py`)

**Setup (2 minutes, free):**
1. Sign up at <https://explore.openaq.org> → Settings → copy your API key.
2. Either ` $env:OPENAQ_API_KEY = "key" ` (PowerShell, current shell) or copy `.env.example` to
   `.env` next to `app.py` and paste the key. `.env` is gitignored — never commit it.
3. Restart `python app.py`. Verify with `python -m forecasting.openaq --city Delhi`.

**What it does with a key:**
- `/live` → "OpenAQ live stations" card: latest measured values (PM2.5/PM10/NO₂…, local AQI + category) from up to 12 nearest OpenAQ locations within 25 km of the city, cached 30 min.
- `/forecast` → new **OpenAQ mode**: last 14 days of hourly OpenAQ measurements near the city → city-hour median pollutants → NAQI → Level-2 features (+ live weather history) → +h forecast from the latest measured hour. This is the measured counterpart of the experimental CAMS live mode.
- Endpoints (v3 only, verified vs live OpenAPI spec): `GET /v3/locations?coordinates=&radius=&iso=IN&parameters_id=2`, `GET /v3/locations/{id}/latest`, `GET /v3/sensors/{id}/hours?datetime_from=&datetime_to=`, header `X-API-Key`. Caps: 3 location pages, nearest 30 locations for history.
- Units: per-sensor units honoured — µg/m³ passes through; ppm/ppb gases converted to µg/m³ via molar mass (24.45 L/mol); CO converted µg→mg for NAQI.

**Verified live with a real key (2026-12-10):** the project's key was supplied via `.env`
(gitignored; `.env.example` kept as placeholder — never put a real key in a tracked file).
Delhi `/live` returned 12 fresh stations (latest readings 09:45–11:30 UTC that day, e.g.
Talkatora Garden PM2.5 68.5 AQI 129 Moderate; R K Puram PM2.5 201 AQI 363 Very Poor), and
`/forecast?mode=openaq` forecast Delhi from the 16:00 IST measured origin (AQI 287) to
**233.2 Poor at +24h**. Two real-world defects found and fixed during this test:
(1) `/latest` returns years-old readings for retired locations — now filtered to readings
within 24h (checked on both `datetimeLast` and the actual latest timestamps), duplicates by
station name collapsed; (2) sequential sensor fetching took 224s for one forecast — now
8-worker parallel (21s; `/live` 17s → 8s). Hourly values can revise as late station data
arrives, so re-fetching the same origin hour later may give a slightly different AQI.
Without a key the UI shows setup instructions instead of crashing (also tested), and parsing/
conversion logic is covered by 9 mock unit tests: `python -m unittest tests.test_openaq -v`.

## Files
- `forecasting/retrain_extended.py`, `models_forecast/forecast_model_h24_extended.joblib`, `models_forecast/extended_evaluation.json`
- `forecasting/openaq.py`, `tests/test_openaq.py`, `tests/__init__.py`, `.env.example`, `.env` (gitignored, local only)
- `app.py` (`/live` OpenAQ card, `/forecast` openaq mode), `templates/live.html`, `templates/forecast.html`
- `notebooks/05_extended_and_openaq.ipynb`
