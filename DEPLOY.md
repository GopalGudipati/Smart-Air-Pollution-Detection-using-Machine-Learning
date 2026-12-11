# Deploying Smart Air Pollution Detection

The app is container-ready (Dockerfile + Gunicorn in `CODE/MODIFIED_CODE/`). Two free/cheap paths:

## Option A — Render (recommended, free tier)
1. Create / sign in to a free account at <https://dashboard.render.com> (the GitHub button works with your `GOPAL715` account).
2. **New → Blueprint** → connect `GOPAL715/Smart-Air-Pollution-Detection-using-Machine-Learning` → **Apply**.
   Render reads `render.yaml` at the repo root (Docker service on the free plan, health check `/healthz` —
   the Level 3.23 lightweight probe that loads no model/dataset).
   If the Blueprint wizard asks for runtime/path manually instead: Runtime = Docker,
   Dockerfile Path = `./CODE/MODIFIED_CODE/Dockerfile`, Docker Build Context = `./CODE/MODIFIED_CODE`.
3. In the service's **Environment** tab, set `OPENAQ_API_KEY` to your OpenAQ key (same value as your local `.env`).
   Without it the site still works — `/live` shows the setup note and `/lookup` falls back to CPCB snapshot/CAMS.
4. Wait for the first deploy (Docker build ~5–10 min). Your URL will be
   `https://smart-air-pollution-detection.onrender.com` (Render may add a suffix if the name is taken).
5. Verify: open the URL → homepage city+date form → submit Delhi, 2026-01-01 → expect **428 Severe, CPCB measured snapshot**;
   then `/forecast` (dataset Delhi +24h → 365.7 Very Poor) and `/live`.

Free-plan notes: the service sleeps after ~15 min idle; the first request after sleep takes ~50s while it wakes
(model/data load). Health check path `/healthz` (Level 3.23; loads no model/dataset) keeps deploys honest. No cron/background jobs run on Render —
the weekly accumulation (`scripts/weekly_update.ps1`) stays a local/Task-Scheduler job.

## Option B — Fly.io (needs flyctl + payment method on file)
From `CODE/MODIFIED_CODE/`: `fly auth login`, `fly apps create smart-air-pollution-detection`
(name must be globally unique — add a suffix if taken), `fly secrets set OPENAQ_API_KEY=<key>`, `fly deploy`.
Config is in `CODE/MODIFIED_CODE/fly.toml` (Singapore region, 1 GB shared machine, auto-stop when idle).

## Option C — Docker anywhere
```powershell
cd CODE\MODIFIED_CODE
docker build -t smart-air-pollution:level345 .
docker run -d -p 5000:5000 --env-file .env smart-air-pollution:level345   # --env-file optional (OpenAQ)
```
The image binds via `$PORT` (default 5000), so it also drops onto Render/Fly/Railway-style platforms unchanged.
`.env` is excluded from the image by `.dockerignore` — pass secrets via the platform's env settings, never baked in.

## After deploying, updating
Push to `main` → Render/Fly redeploy automatically (if auto-deploy is on). For model/data refreshes, run
`scripts/weekly_update.ps1 -Push` locally (ingest → retrain → re-evaluate → tests → commit/push) and the
platform picks up the new artifacts.
