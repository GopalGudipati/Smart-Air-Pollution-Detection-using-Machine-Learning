# Level 3.22 — Deployed on Render + 512MB memory hardening

## Live deployment
- **URL:** https://smart-air-pollution-detection.onrender.com (Render free web service `smart-air-pollution-detection`, Docker/Gunicorn from `render.yaml` Blueprint, auto-deploys on push to `main`)
- Verified live: homepage lookup form, `POST /lookup` Delhi 2026-01-01 → **428 Severe (CPCB snapshot)**, dataset forecast 365.7 + interval, snapshot forecast 409.0 (after this level's fix)
- Free tier sleeps after ~15 min idle; first request after wake takes ~30-60s (model/data load). Singapore/Oregon region as provisioned by Render account defaults — latency varies.

## The 502 incident and fix
First snapshot-mode forecast on Render returned **502** (worker not responding). Reproduced locally
under `docker run --memory=512m`: the request sequence lookup→dataset→snapshot peaked at
**456–503 MiB / 512 MiB** — the free-tier cap. Causes: float64 cached datasets (580k-row hourly +
360k-row snapshot) plus unbounded joblib model caching in `_FORECAST_CACHE`.

Fixes (no model/behaviour change):
- Hourly dataset read with float32 numeric columns + category City (`app.py` forecast route)
- Snapshot load downcasts numerics to float32 and City/State/Station Name/Station ID to category
  (`forecasting/live.py:_normalise_snapshot`)
- Forecast model cache capped at 3 pipelines with oldest-first eviction (`app.py:_load_cached_model`)
- `MALLOC_ARENA_MAX=2` was tried and **reverted** (worsened peak to 512/512MiB in local stats)

Re-test under a hard 512 MB cap (local Docker, worst-case sequence in one container):
lookup 200 → dataset forecast 200 → snapshot forecast 200 (12.7s) → `/live` with env key 200 (33.5s,
OpenAQ table + station extremes served); retained RSS after snapshot step ~353 MiB.
32 unit tests + ruff still pass (snapshot daily medians unaffected at float32 precision for labels).

## OpenAQ key on Render (one manual step remaining)
The deployed service currently shows the "Not configured" note on `/live` because
`OPENAQ_API_KEY` is not set in Render's environment yet. To enable live OpenAQ stations + lookup:

1. Render dashboard → service `smart-air-pollution-detection` → **Environment**
2. **Add Environment Variable:** key `OPENAQ_API_KEY`, value = the key from your local
   `CODE/MODIFIED_CODE/.env` (open that file yourself and paste — never commit it, never share it in chat)
3. Save (Render redeploys with the new env) → `/live` then shows the measured OpenAQ table,
   and `/lookup` can use OpenAQ for arbitrary past dates

Until then every page works via CPCB snapshot (local file in image) + CAMS/Open-Meteo (keyless).

## Files
- `app.py` (downcast hourly read, `_load_cached_model` eviction cap), `forecasting/live.py` (snapshot downcast)
- `render.yaml`, `CODE/MODIFIED_CODE/fly.toml`, `DEPLOY.md` (from the deployment-ready commit; Dockerfile `$PORT` binding verified on Render)
- `README_LEVEL322.md` (this file)
