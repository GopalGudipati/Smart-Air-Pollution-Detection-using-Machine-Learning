# Level 3.32 — Docker build CI workflow

## Change
New `.github/workflows/docker.yml`: on every push/PR it builds the production image
(`CODE/MODIFIED_CODE`, same Dockerfile Render deploys) and smoke-tests it in-container:
1. `/healthz` must return 200 with a `"level"` field (30 s curl timeout, 36×5 s retry budget).
2. `/api/v1/forecast?city=Delhi&horizon=24&mode=dataset` must return `predicted_aqi` +
   `predicted_category` (180 s budget — first call loads the hourly dataset + models).
Job timeout 20 min; containers are logged and force-removed either way. A broken Dockerfile,
requirements regression, or model/data artifact loss now fails CI before it can fail a deploy.

## Local verification (identical steps, pre-push)
- `docker build -t smart-air-pollution:level332 .` — success (24.6 MB context; `.venv/`
  918 MB and `.env` excluded by `.dockerignore`; pip layers cached locally, cold in CI).
- `docker run -d -p 5000:5000 -e FLASK_DEBUG=0 …` (Gunicorn as in production):
  - `/healthz` → 200, level **3.31**, all artifacts present, `openaq_configured: false`
    (correct: no env passed; `.env` is never baked into the image),
  - `/api/v1/cities` → 200 (10 cities),
  - dataset forecast → **365.7 Very Poor**, interval [328.4, 439.1] — identical to host/app.
- Container removed after smoke. Ruff clean; docs regenerated (CI texts updated, ranges → 3.32,
  `/healthz` app level correctly remains **3.31**; content checks pass).

*Caveat*: the Actions run itself could not be observed from here (the repository's Actions API
returns 404 to unauthenticated requests), so the first CI execution is visible only in the
repo's Actions tab. The workflow steps are verbatim mirrors of the locally verified commands.

## Files
- `.github/workflows/docker.yml` (new)
- `scripts/generate_submission_docs.py` (CI/docker texts) + regenerated `ABSTRACT/DOCUMENTATION/PPT/*_UPDATED.*`
- `README_LEVEL332.md` (this file), `README.md` (3.32 row)

App code unchanged (`LEVEL_VERSION` stays 3.31). No notebook this level (CI-only change;
verification output is quoted above and in the commit/CI logs).
