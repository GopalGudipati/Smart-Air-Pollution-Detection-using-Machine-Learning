# Level 3.24 — Forecast JSON API (`GET /api/v1/forecast`)

## What changed
The forecast computation — previously ~100 lines inline in the `/forecast` HTML view — was
extracted verbatim into `_run_forecast(city, mode, horizon, group)` in `app.py`. The HTML page
and the new JSON endpoint now run **exactly the same code**: same model selection (extended
models for snapshot mode), same 0.5·ML + 0.5·persistence blend, same bounded model cache, same
origin-data builders/caches, same CatBoost q10/q90 interval logic. Page-only extras (SVG chart,
multi-city table, CSV export) stayed in the HTML view.

| Endpoint | Behaviour |
|---|---|
| `GET /api/v1/forecast?city=Delhi&horizon=24&mode=dataset&group=general` | `{city, mode, horizon_hours, group, origin_time, target_time, current_aqi, predicted_aqi, predicted_category, advisory, blend{alpha,note}, interval{low,high,note}\|null, mode_note}`. Params: city ∈ `/api/v1/cities`; horizon ∈ 1/24/72/168; mode ∈ dataset/snapshot/live/openaq; group ∈ general/asthma/heart/elderly/children. |
| Errors | `400` — `{"error", "invalid": {param: hint}}` listing **all** bad params at once. `503` forecast model missing, `502` origin data build failed, `404` no usable history (via `ForecastUnavailable`, whose messages are the old view strings verbatim). |

Refactor details: `MODE_NOTES` → module-level `FORECAST_MODE_NOTES`, horizon tuple →
`FORECAST_HORIZONS`, forecasting-features imported as `FORECAST_FEATURES` to avoid clashing
with the Level-1 `FEATURES`. No behaviour change intended or observed (see verification).

## Verification
- **Equivalence with real models/data** (local, test_client): API dataset +24h Delhi =
  current **369.0 → predicted 365.7 Very Poor**, interval 328.4–439.1 — identical to the
  pre-refactor documented values and to the HTML page's big-span number on the same origin;
  snapshot +24h = 429.0 → **409.0 Severe**, `interval: null`; HTML CSV export unchanged
  (`forecast_blended` row carries the same interval bounds).
- **Tests**: 5 new in `tests/test_api.py::TestForecastApi` (param validation, mocked success
  incl. interval/blend/group echo, `ForecastUnavailable`→503 mapping, direct helper
  missing-model raise, HTML-page regression through a mocked helper). **52 total pass**; ruff clean.
- **Notebook**: `notebooks/15_forecast_api.ipynb` executed — dataset +24h/+72h (400.0 Severe),
  snapshot +24h, and the four 400 error shapes.

## Files
- `app.py` — `_run_forecast`, `ForecastUnavailable`, `FORECAST_MODE_NOTES`, `FORECAST_HORIZONS`, `GET /api/v1/forecast`, `LEVEL_VERSION = "3.24"`
- `tests/test_api.py` — `TestForecastApi` + level assert bump
- `notebooks/15_forecast_api.ipynb`, `README_LEVEL324.md` (this file), `README.md` (3.24 row)

## Notes / limitations
- `live` mode remains experimental CAMS output (corr ≈ 0.25 vs CPCB) — `mode_note` says so in
  every API response; `openaq` mode needs `OPENAQ_API_KEY`. Interval only in dataset mode (as on the page).
- The global per-process `STATE` for the upload→preprocess→train flow (Level 1 pages) is still
  shared across visitors — unchanged by design here; per-session storage is a larger refactor.
- Deploying = push to `main` (Render auto-deploys; `/healthz` now reports level 3.24).
