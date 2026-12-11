# Level 3.23 — JSON API + production hardening

## What changed
The deployed app (Level 3.22) was HTML-forms only, re-unpickled the Level-1 model on every
prediction, and used `/lookup` as the Render health-check path. Level 3.23 makes it
machine-consumable and probe-safe without changing any model or page behaviour:

| Endpoint | Behaviour |
|---|---|
| `GET /healthz` (alias `/api/v1/healthz`) | Liveness probe: status, level, IST timestamp, OpenAQ-configured flag, on-disk artifact presence. Loads **no** model/dataset, so a probe cannot OOM the 512 MB worker. `render.yaml` + `fly.toml` health checks now point here. |
| `GET /api/v1/cities` | The 10 forecast cities + centroid coordinates. |
| `GET /api/v1/lookup?city=Delhi&date=2026-01-01` | JSON twin of `/lookup` (same `build_lookup()` report; pollutants as objects). `400` bad city/date, `404` no source has data. Date defaults to today (IST). |
| `POST /api/v1/predict` | JSON twin of the `/prediction` form (saved Level-1 pipeline): `{city, date, PM10, NO, NO2, NOx, NH3, CO, SO2, O3, Benzene, Toluene, Xylene}` → `{category, confidence, advisory}`. Units µg/m³ except CO mg/m³ (same as training data/form). Optional `PM2.5` (excluded from features — leakage) additionally returns the measured `naqi {aqi, category, dominant_pollutant}`. `400` missing/invalid fields (listed), `503` no model. |

## Hardening (same commit)
- **Cached Level-1 pipeline**: `/prediction` + API now share the bounded `_load_cached_model`
  cache (max 3 joblibs) instead of `joblib.load` per request; the `/model` route evicts the
  `last_model.joblib` cache entry after retraining so a stale pipeline can never be served.
- **Security headers** on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`,
  `Permissions-Policy: geolocation=(), microphone=(), camera=()`, and a CSP allowing exactly
  what the templates already load (Leaflet/OSM tiles, Google Fonts, unpkg) plus
  `frame-ancestors 'none'`. API/health responses get `Cache-Control: no-store`.
- **Secure-by-default debug**: `FLASK_DEBUG` now defaults to `0` (was `1`); local devs opt in
  with `$env:FLASK_DEBUG=1`. Docker/Render already set `0`.
- Shared `_predict_category()` helper now backs both the HTML form and the API (single
  prediction code path; the old inline block was removed).
- pandas-3 `Timestamp.dayofweek` deprecation fixed in both routes via `_day_of_week()`
  (`day_of_week` with fallback, mirroring `ml_pipeline.add_features`).

## Verification
- `tests/test_api.py` (11 new tests, 47 total): healthz shape + headers, cities, predict
  validation/503/stub-pipeline success incl. optional NAQI, lookup 400s + payload shape.
  CI light job now installs `flask` (pipelines stubbed — no CatBoost/pyarrow needed).
- Ruff clean under the existing `pyproject.toml` rules.
- Live smoke (local server): `/healthz`, `/api/v1/cities`, `POST /api/v1/predict` with the
  real saved model, `GET /api/v1/lookup?city=Delhi&date=2026-01-01` → 428 Severe (CPCB snapshot).

## Files
- `app.py` — API routes, `_predict_category`, `_evict_cached_model`, security headers, debug default
- `tests/test_api.py` — new; `.github/workflows/tests.yml` — flask in light test deps
- `render.yaml`, `fly.toml`, `DEPLOY.md` — `/healthz` health checks
- `notebooks/14_json_api.ipynb`, `README.md` (3.22 + 3.23 rows), `README_LEVEL323.md` (this file)

## Notes / limitations
- The forecast computation stays HTML-only for now (its logic lives in the `/forecast` view;
  extracting it into a shared helper is the natural Level 3.24). The submission DOCX/PPTX were
  intentionally not regenerated — the API is additive and metrics are unchanged.
- Unchanged and still true: Level-1 model metrics (CatBoost 86.9% acc, macro-F1 0.77 on the
  2019 time-split test), blended forecast = 0.5·ML + 0.5·persistence, CAMS labelled as model
  output everywhere. Deploying = push to `main` (Render auto-deploys).
