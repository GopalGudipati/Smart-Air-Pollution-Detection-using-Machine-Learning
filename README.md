# Smart Air Pollution Detection using Machine Learning

Detection, forecasting, and live monitoring of air pollution (Indian cities) —
built on the 2018 IJETT base paper *"Detection and Prediction of Air Pollution
using Machine Learning Models"*, then corrected and extended through four levels.

## Levels in this repo

| Level | What it does | Entry point |
|---|---|---|
| **1 — Detection (fixed)** | Predicts the official CPCB **NAQI category** (Good…Severe) from a row of pollutants. Fixes the original bugs: fabricated PM2.5 (`PM10*0.75−1.72`), target leakage, `dropna()` deleting 78.5% of rows, random time-series split, inverted prediction output. | `/prediction`, `CODE/MODIFIED_CODE/train.py` |
| **2 — Hourly forecasting** | Direct multi-horizon AQI forecasting (+1h/+24h/+72h/+168h) on CPCB hourly AQI (city-median, 10 cities, 2017–2023) + Open-Meteo ERA5 weather. CatBoost best at every horizon: +24h RMSE **38.3**, R² 0.81 vs persistence 43.7. | `/forecast`, `forecasting/train_forecast.py`, `notebooks/02_forecasting.ipynb` |
| **3 — Live dashboard** | Current weather + CAMS air-quality model forecast (labelled as model), Leaflet map, 7-day chart, and a CPCB **measured** station snapshot with per-city NAQI. | `/live`, `forecasting/live.py` |
| **3.5 — Live forecast origins** | Runs the Level-2 model from fresh origins: CPCB measured snapshot (Jan 2026) or experimental live CAMS (today), with a quantified CAMS-vs-CPCB validation (corr ≈ 0.25 — live mode is labelled experimental). Hourly ingestion job included. | `/forecast` Data mode, `forecasting/ingest_hourly.py` |
| **3.6 — Extended retrain + OpenAQ** | Future-holdout evaluation on the Jan-2026 week (persistence beats the shipped model there — regime shift), extended retrained model, and OpenAQ v3 client for truly live ground stations (free key via `.env`, mock-tested). | `forecasting/retrain_extended.py`, `forecasting/openaq.py`, `tests/` |
| **3.7 — All-horizon extended + Docker** | Extended retrains for all horizons with snapshot + OpenAQ-segment holdouts, OpenAQ accumulation ingestion (rate-limit-paced), 15 unit tests, verified Docker image. | `forecasting/ingest_openaq.py`, `Dockerfile`, `tests/` |
| **3.8 — Full accumulation + production** | 10-city OpenAQ segment ingested and retrained on; pooled holdouts (persistence wins ≥+24h); Gunicorn production Docker (verified); GitHub Actions CI. | `README_LEVEL38.md`, `.github/workflows/`, `notebooks/07_*.ipynb` |
| **3.9 — Blended forecasts** | α·ML + (1−α)·persistence evaluated across three segments/horizons: past-tuned α=0.9 fails to transfer, equal blend α=0.5 is robust — now wired into `/forecast`. | `forecasting/blend_evaluation.py`, `forecasting/blend.py`, `notebooks/08_*.ipynb` |
| **3.10 — Chart + automation + CI verified** | `/forecast` chart with prediction marker; weekly update script (ingest→retrain→blend re-eval→test→push); GitHub Actions runs verified green. | `scripts/weekly_update.ps1`, `notebooks/09_*.ipynb` |
| **3.11 — Multi-city + personalised advisories** | Ranked all-city blended forecasts on `/forecast`, health-profile advisories (asthma/heart/elderly/children), worst-case α analysis confirming 0.5. | `forecasting/multi_city.py`, `notebooks/10_*.ipynb` |
| **3.12 — Prediction intervals + CSV export** | CatBoost q10/q90 intervals for +24h (76–80% coverage on future segments; endpoint-blending shown to destroy coverage), shown in dataset mode; CSV export of forecasts. | `forecasting/quantile_evaluation.py`, `notebooks/11_*.ipynb` |
| **3.13 — Submission docs refreshed** | Updated documentation, PPT (16 slides) and abstract generated programmatically from the metrics artifacts; originals preserved. | `scripts/generate_submission_docs.py`, `DOCUMENTATION/Air-DOC_UPDATED.docx`, `PPT/Final PPT_UPDATED.pptx` |
| **3.14 — Evaluation matrix completed** | Level-1 classifier on future Jan-2026 days (77.5% acc); +72h quantile intervals (69–77% coverage) in app. | `forecasting/level1_future_evaluation.py`, `notebooks/12_*.ipynb` |
| **3.15 — Lint + visual QA** | Ruff enforced in CI (65 findings fixed); browser visual QA of all pages with contrast/nav/map-fit fixes. | `pyproject.toml`, `.github/workflows/tests.yml` (lint job) |
| **3.16 — Disk cache + Lighthouse 100s** | Persistent OpenAQ disk cache (30-min TTL, survives restarts); Lighthouse Accessibility/Best-Practices/SEO all 1.00 on `/forecast`. | `forecasting/openaq.py`, `README_LEVEL316.md` |
| **3.17 — Accumulation completed** | Weekly OpenAQ archives accumulate into retrains; extended quantiles (+24h/+72h) deployed with honest coverage notes; Level-1 extended candidate evaluated (not yet deployed). | `forecasting/ingest_openaq.py`, `notebooks/13_*.ipynb` |
| **3.18 — Intervals for all horizons + docs regenerated** | Quantile intervals at +1h/+168h too (coverage 69–82% by horizon/segment); submission docs regenerated from final artifacts. Tagged **v1.1.0**. | `forecasting/quantile_evaluation.py`, `scripts/generate_submission_docs.py` |
| **3.19 — Station-level analysis** | Per-location OpenAQ series preserved (Delhi: 30 stations, median within-city hourly IQR 78 AQI) with a `/live` station-extremes card; docs regenerated again. | `forecasting/station_ingest.py`, `README_LEVEL319.md` |
| **3.20 — UI polish** | Shared `modern-ui.css` for legacy pages (contrast, solid inputs), `lang`/aria-labels (Lighthouse `/prediction` 0.79→1.00 accessibility), consistent navs everywhere, view-header visibility fix. Tagged **v1.3.0**. | `static/css/modern-ui.css`, `README_LEVEL320.md` |
| **3.21 — Location+date lookup** | Homepage/`/lookup` asks only city + date; system fetches CPCB snapshot/OpenAQ/CAMS itself (labelled) and reports NAQI, pollutants, weather, ML prediction. Tagged **v1.4.0**. | `forecasting/lookup.py`, `templates/lookup.html` |
| **3.22 — Deployed on Render + 512MB hardening** | Live at smart-air-pollution-detection.onrender.com; bounded model cache + float32 dataset loads fix free-tier OOM/502s. | `README_LEVEL322.md`, `render.yaml`, `DEPLOY.md` |
| **3.23 — JSON API + production hardening** | `/healthz` lightweight probe (Render/Fly health checks), `/api/v1/lookup` + `/api/v1/predict` + `/api/v1/cities` JSON twins of the HTML flows, security headers/CSP, cached Level-1 pipeline, secure-by-default debug. | `app.py`, `tests/test_api.py`, `notebooks/14_json_api.ipynb`, `README_LEVEL323.md` |
| **3.24 — Forecast JSON API** | Forecast computation extracted to shared `_run_forecast()`; `GET /api/v1/forecast` JSON twin of `/forecast` (HTML chart/multi-city/CSV stay page-only). Verified identical numbers (dataset +24h 365.7, snapshot 409.0). | `app.py`, `tests/test_api.py`, `notebooks/15_forecast_api.ipynb`, `README_LEVEL324.md` |
| **3.25 — Per-visitor session state** | Upload→preprocess→train flow isolated per visitor (server-side dicts keyed by signed cookie token, bounded to 8 sessions) instead of one global `STATE`; session-trained pipeline takes precedence on `/prediction`. | `app.py`, `tests/test_api.py`, `notebooks/16_session_isolation.ipynb`, `README_LEVEL325.md` |
| **3.26 — Weekly refresh 2026-12-11** | `weekly_update.ps1` cycle: fresh OpenAQ segment (10 cities to Dec-11), extended models retrained all horizons (snapshot +24h now 404.4), blend re-evaluated (α=0.5 frozen stands); fixed broken ISO-week archive label (`2026-Www`). | `scripts/weekly_update.ps1`, `models_forecast/*_extended.joblib`, `README_LEVEL326.md` |
| **3.27 — Submission docs regenerated** | Abstract/documentation/PPT regenerated from current metrics artifacts (57 tests, Dec-11 retrain numbers, Render/API/sessions/lookup covered; stale 3.19-era texts + one self-contradicting PPT bullet fixed). | `scripts/generate_submission_docs.py`, `DOCUMENTATION/Air-DOC_UPDATED.docx`, `PPT/Final PPT_UPDATED.pptx`, `README_LEVEL327.md` |
| **3.28 — Level-1 prospective validation** | Extended candidate vs shipped model on a truly unseen segment (Delhi station-days, Nov–Dec 2026): candidate loses on both pre-registered metrics (acc 0.356 vs 0.464) → **not deployed**; shipped model kept. | `forecasting/level1_prospective_evaluation.py`, `models/level1_prospective_evaluation.json`, `notebooks/17_level1_prospective.ipynb`, `README_LEVEL328.md` |
| **3.29 — Snapshot-mode intervals** | 80% prediction intervals now also shown for snapshot origins (all horizons, extended quantiles) with an explicit not-prospectively-validated coverage caveat; dataset mode unchanged (365.7 / [328.4, 439.1]). Docs regenerated to match. | `app.py`, `tests/test_api.py`, `notebooks/18_snapshot_intervals.ipynb`, `README_LEVEL329.md` |
| **3.30 — All-city station data** | Station-level OpenAQ preserved for all 10 cities (142 locations; `/live` station cards everywhere; ≥24h ranking fix) + pooled multi-city prospective Level-1 check: candidate loses again (0.683/0.541 vs shipped 0.720/0.595, n=1,761) → shipped kept. | `forecasting/station_ingest.py`, `forecasting/level1_prospective_evaluation.py`, `data/station_*.json`, `notebooks/19_all_city_stations.ipynb`, `README_LEVEL330.md` |
| **3.31 — OpenAQ-mode intervals** | 80% intervals now also for OpenAQ origins (all horizons, same caveat pattern); intervals cover all measured origins, live CAMS deliberately excluded; submission docs regenerated to 3.31. | `app.py`, `tests/test_api.py`, `notebooks/20_openaq_intervals.ipynb`, `README_LEVEL331.md` |
| **3.32 — Docker build CI** | New GitHub Actions workflow builds the production image on every push/PR and smoke-tests `/healthz` + a real forecast call in-container (locally verified end-to-end: 365.7 in-container) so deploy breakage fails CI first. | `.github/workflows/docker.yml`, `README_LEVEL332.md` |
| **3.33 — Station-history accumulation** | Every station ingest now archives the previous segment (`data/station_archive/`, seeded for all 10 cities) and `load_station_history()` serves deduped multi-segment history — the prerequisite for any future station-level forecaster (not trained yet, 14 days is too short). | `forecasting/station_ingest.py`, `data/station_archive/`, `notebooks/21_station_accumulation.ipynb`, `README_LEVEL333.md` |
| **3.34 — Station refresh in weekly cycle** | `weekly_update.ps1` gains a per-city-tolerant station-ingest step (`-SkipStations` to bypass) so archived station history accumulates on every weekly run. Task-Scheduler auto-push deliberately not enabled without explicit instruction. | `scripts/weekly_update.ps1`, `README_LEVEL334.md` |
| **3.35 — Weekly Task Scheduler enabled** | `\SmartAirPollutionWeekly` created + verified: Mondays 07:00 runs `weekly_update.ps1 -Push` (ingest incl. stations → retrain → blend re-eval → tests gate → commit/push). First run Mon 2026-12-14. | Task Scheduler (machine state), `README_LEVEL335.md` |
| **3.36 — E2E upload-flow tests + pandas-3 date fix** | First end-to-end coverage of `/load→/preprocess→/model→/prediction` (with artifact backup/restore) caught a real bug: pandas-3 `dayfirst` inference corrupts ISO dates (swap + 60% NaT drops) — fixed with ISO8601-first parsing. 68 tests. | `ml_pipeline.py`, `tests/test_e2e_flow.py`, `README_LEVEL336.md` |
| **3.37 — Dependency bounds + warning audit** | Tested-major upper bounds in requirements/Dockerfile/CI (the pandas-3 date bug entered via unbounded pins); full suite clean under Future/Deprecation-as-errors; Docker image rebuilt + smoked under the pins. | `requirements.txt`, `Dockerfile`, `.github/workflows/tests.yml`, `README_LEVEL337.md` |
| **3.38 — Pre-flight verification** | Live probes before first automated weekly run: HTML snapshot-interval rendering works (now CI-asserted) and the weekly station loop tolerates a failing city (warns, continues, succeeds on the next). No behaviour change. | `tests/test_api.py`, `README_LEVEL338.md` |
| **3.39 — Push-branch simulation: silent-failure fix** | Sandboxed the real weekly script end-to-end: caught `-Push` printing success after a failed push (no exit checks). Fixed with `$LASTEXITCODE` checks + `push origin HEAD`, proven by positive and negative sandbox runs. OpenAQ lookup fallback also verified live (source=openaq, 327). | `scripts/weekly_update.ps1`, `README_LEVEL339.md` |
| **3.40 — Production sweep: 429 retry + Secure cookie** | Live sweep found Open-Meteo 429s on Render's shared IP failing live-mode/CAMS fetches: `_fetch_json` gains bounded 429/5xx retry (5 mocked tests); session cookie gains env-gated `Secure` (on in render.yaml). Lookup-OpenAQ, session isolation, Patna card all verified live. | `forecasting/live.py`, `app.py`, `render.yaml`, `README_LEVEL340.md` |
| **3.41 — Production route sweep: orphans removed** | Full-route sweep on Render (all app routes 200, security headers confirmed present behind Cloudflare casing); deleted orphan FreeHTML5 demo templates (`about/services/contact.html`, no routes/links) + route-sweep tests lock it in. | `templates/`, `tests/test_api.py`, `README_LEVEL341.md` |
| **3.42 — Scheduled-task hardening** | `\SmartAirPollutionWeekly` patched via task XML: `StartWhenAvailable` + `WakeToRun` + battery toggles off (verified unchanged schedule/next-run Mon 2026-12-14 07:00); `/live` OpenAQ measured-table branch verified live on Render. | Task Scheduler (machine state), `README_LEVEL342.md` |
| **3.43 — Navigation integrity** | Dead legacy `index.html` nav links fixed on 4 pages (were 404s), friendly 404 handler (lookup page / JSON for `/api/*`), 204 favicon route; template href scan + 404 tests lock it in. | `templates/`, `app.py`, `tests/test_api.py`, `README_LEVEL343.md` |
| **3.44 — Upload size cap** | 16 MB `MAX_CONTENT_LENGTH` + friendly 413 handler bounds upload memory on the 512 MB worker (largest legit dataset ~2.1 MB); multi-city forecast table rendering verified. | `app.py`, `tests/test_api.py`, `README_LEVEL344.md` |
| **3.45 — Last-paths verification sweep** | Future-date CAMS lookup + past-date OpenAQ lookup verified locally; production HTML snapshot-interval, CSV export, and `/live?refresh=1` verified live. HTML OpenAQ mode degraded gracefully (shared-key 429 quota) — no code changes needed. | `README_LEVEL345.md` |
| **3.46 — Repository hygiene audit** | Secrets scan over 345 tracked files: 0 hits (only `.env.example` tracked); repo ~101 MiB with largest file 17.9 MB; stale Docker example tags refreshed in DEPLOY.md + docs generator. | `DEPLOY.md`, `scripts/generate_submission_docs.py`, `README_LEVEL346.md` |
| **3.47 — Lookup for every snapshot city** | Lookup now covers all **283 CPCB-snapshot cities** (measured week) with clear out-of-week errors; ML label suppressed for untrained cities; `/api/v1/cities` gains snapshot/lookup lists. Forecasting honestly stays at the 10 trained cities. | `forecasting/cities.py`, `forecasting/lookup.py`, `app.py`, `notebooks/22_lookup_all_cities.ipynb`, `README_LEVEL347.md` |
| **3.48 — City-blind detection (every city)** | Retrained Level-1 without the City feature: **beats** the city-aware model on both time-split (F1 0.781 vs 0.772) and prospective multi-city (0.740 vs 0.721) → deployed as `model.joblib` (shipped backed up). Prediction form lists all 283 cities; identical output for any city input. | `forecasting/level1_cityblind_evaluation.py`, `models/model.joblib`, `templates/prediction.html`, `notebooks/23_cityblind_detection.ipynb`, `README_LEVEL348.md` |
| **3.49 — All-cities forecast gate** | Audit: CPCB source has 248 cities (131 with ≥1,000 station-days); city-blind forecasters pass the pre-registered gate (RMSE ratios 0.997–1.038 vs city-aware) and Open-Meteo geocoding works for coords — expansion to all trained cities is justified (built in 3.50). | `forecasting/forecast_cityblind_evaluation.py`, `models_forecast/forecast_cityblind_evaluation.json`, `README_LEVEL349.md` |
| **3.50 — Forecasting for every city with data** | Pooled city-blind forecasters trained on **130 cities** (weather-free after ERA5 429 pivot; subset ratios 1.008–1.041 vs shipped → deployed as canonical, shipped backed up). Dataset mode serves 130 cities from per-city tails; snapshot mode serves all **283** via snapshot-met weather; mode-aware validation. | `forecasting/train_forecast_allcities.py`, `data/cities_tail/`, `models_forecast/`, `notebooks/24_allcities_forecast.ipynb`, `README_LEVEL350.md` |
| **3.51 — Weekly cycle retrains pooled models** | Caught by review: `weekly_update.ps1` still ran `retrain_extended`, which would have silently overwritten pooled canonicals with city-aware ones. Weekly step now runs `train_forecast_allcities --deploy` (backup-once semantics, unit-tested). | `forecasting/train_forecast_allcities.py`, `scripts/weekly_update.ps1`, `tests/test_pooled_deploy.py`, `README_LEVEL351.md` |
| **3.52 — Pooled quantile calibration** | Trained pooled base quantiles and measured honest coverage (pooled holdout 78–81%, snapshot prospective 78–90% by horizon vs nominal 80%); app interval notes now quote pooled evidence instead of city-aware-era numbers. | `forecasting/quantile_pooled_evaluation.py`, `models_forecast/quantile_pooled_evaluation.json`, `app.py`, `notebooks/25_pooled_quantiles.ipynb`, `README_LEVEL352.md` |
| **3.53 — Snapshot-week skill by city group** | Pooled-extended forecasts beat persistence in **every** group on snapshot origins (core-10 43.7<47.6, training-other 62.3<69.2, snapshot-only 59.4<65.9 RMSE; in-sample diagnostic, labelled as such) — all-cities serving is justified with eyes open. | `forecasting/evaluate_snapshot_skill.py`, `models_forecast/snapshot_skill_evaluation.json`, `notebooks/26_snapshot_skill.ipynb`, `README_LEVEL353.md` |
| **3.54 — Entire UI rewritten** | All 9 pages rebuilt on a shared `base.html` + hand-rolled `app.css` design system (FreeHTML5/Bootstrap-3/jQuery chrome and `modern-ui.css` retired; SVG chart recoloured for light theme). Contracts preserved (92 tests incl. chrome scan); browser QA of every page with zero console errors. | `templates/base.html`, `templates/*.html`, `static/css/app.css`, `forecasting/live.py`, `README_LEVEL354.md` |
| **3.55 — Dark mode** | Persisted toggle in the nav (OS `prefers-color-scheme` default, no-flash head init), full dark palette incl. AQI category colours, and SVG chart class overrides so charts stay legible in both themes. Browser-verified (toggle, persistence, chart) with zero console errors. | `templates/base.html`, `static/css/app.css`, `forecasting/live.py`, `README_LEVEL355.md` |
| **3.56 — UI polish: home strip + severity meters** | Homepage hero gains highest/cleanest snapshot city chips (committed generated JSON), lookup/forecast result cards gain gradient AQI severity meters + category-accent borders, zebra tables. Browser-verified in dark mode. | `app.py`, `templates/index.html`, `static/css/app.css`, `forecasting/build_home_top.py`, `README_LEVEL356.md` |
| **3.57 — Lighthouse accessibility fixes** | Re-audit of rewritten UI: button contrast vars (dark primary 4.10:1→5.93:1, hover 2.14:1→7.56:1), in-prose link underlines, theme-toggle accessible name contains visible label, enlarged Leaflet marker hit areas. Lighthouse 100/100/100 on home (light+dark) and 7 other pages; /live 97 (one overlapping dense-cluster marker pair). | `static/css/app.css`, `templates/base.html`, `README_LEVEL357.md` |
| **3.58 — robots.txt + sitemap + favicon** | Crawler requests no longer 404: `/robots.txt` (API disallowed, absolute sitemap pointer), `/sitemap.xml` for the 9 public pages, hand-drawn SVG "AQI" favicon asset, theme-color metas. Lighthouse still 100/100/100. | `app.py`, `static/favicon.svg`, `templates/base.html`, `README_LEVEL358.md` |
| **3.59 — Live-map tiles fixed** | OSM tile servers 403-blocked the dashboard map (CARTO free tiles now demand an API key); switched to key-free, theme-aware Esri Canvas basemaps (Light/Dark Gray, `{z}/{y}/{x}`), CSP hosts updated. Browser-verified in both themes, zero console errors. | `templates/live.html`, `app.py`, `README_LEVEL359.md` |
| **3.60 — Cache-busting + deferred Leaflet** | Static assets carry `?v=<level>` (context processor) so the 12h static cache can't mask a deploy; Leaflet JS deferred with DOMContentLoaded init; preconnect to the Esri tile host. Browser-verified (10/10 tiles, zero console errors). | `app.py`, `templates/base.html`, `templates/live.html`, `README_LEVEL360.md` |
| **3.61 — Map marker clustering** | Dense pins cluster into 44px theme-accented badges (plain-marker fallback if the plugin CDN fails) — fixes the last Lighthouse failure: /live goes 97→**100 accessibility**, so every page now scores 100/100/100. Pin hit-area CSS scoped to `img` markers. | `templates/live.html`, `static/css/app.css`, `README_LEVEL361.md` |
| **3.62 — Gzip compression** | Stdlib-gzip `after_request` for ≥1 KB text-like bodies (home 18.5→4.7 KB, CSS 12.4→3.8 KB, cities JSON 8.2→1.9 KB), incl. passthrough static files; weak `-gzip` ETags + `Vary`. Pre-flight recheck: weekly task Ready (first run Mon 2026-12-14 07:00); Docker CI still unverifiable locally (no `gh`). | `app.py`, `README_LEVEL362.md` |
| **3.63 — Security headers round 2** | Env-gated HSTS (`max-age=31536000; includeSubDomains`, same `FLASK_SECURE_COOKIES` gate as Secure cookies) and CSP Google-Fonts hosts removed (no template loads webfonts since 3.54). Measured cold `/live` 5.8s → flagged for parallel fetch next. | `app.py`, `README_LEVEL363.md` |
| **3.64 — Parallel /live stages + OpenAQ cap** | Dashboard/all-cities/snapshot/OpenAQ now run concurrently (errors/messages unchanged; OpenAQ pacing lock keeps quota safe) and latest-table candidates capped 24→12 (each pays the 1.1s pacing slot; mock-counted). Cold total now bounded by slowest stage, not the sum. | `app.py`, `forecasting/openaq.py`, `README_LEVEL364.md` |
| **3.65 — Legacy static bundle deleted** | Orphaned FreeHTML5 assets (sass/js/fonts/images/legacy css, 2.28 MB) removed after a zero-reference audit; `static/` now holds exactly the two files templates use (`app.css`, `favicon.svg`), guarded by a template-reference scan test. | `static/`, `tests/test_api.py`, `README_LEVEL365.md` |
| **3.66 — Pipeline UI removed** | User-requested declutter: Upload/View/Preprocess/Model pages, nav entries, routes and per-visitor session/upload machinery deleted (Detect supersedes the step flow); Forecast Export CSV and Live Refresh buttons + handlers removed. Nav: Home/Lookup/Detect/Forecast/Live Dashboard + dark toggle. | `app.py`, `templates/`, `README_LEVEL366.md` |
| **3.67 — Live basemap swap + reduced motion** | Toggling dark mode on /live now swaps the Esri basemap layer live (no reload); `prefers-reduced-motion` now also disables transitions/animations. Post-declutter Lighthouse re-audit: home/forecast/live all 100/100/100. | `templates/live.html`, `static/css/app.css`, `README_LEVEL367.md` |

Full details, verified result tables, and limitations per level:
`CODE/MODIFIED_CODE/README_LEVEL1.md`, `README_LEVEL2.md`, `README_LEVEL3.md`, `README_LEVEL35.md`
(and the original audit/upgrade plan in `UPGRADE_PLAN.md`).

## Quick start

```powershell
cd CODE\MODIFIED_CODE
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py        # http://127.0.0.1:5000  ( /prediction · /forecast · /live )
# Dev convenience (auto-reload + debugger):  $env:FLASK_DEBUG=1; python app.py
```

Or with Docker (verified, Gunicorn): `docker build -t smart-air-pollution:level38 .` then
`docker run -d -p 5000:5000 --env-file .env smart-air-pollution:level38`.

## Deploy

One-click free deploy via the included Render Blueprint (`render.yaml`) — see **[DEPLOY.md](DEPLOY.md)**
(Render steps, Fly.io alternative, Docker-anywhere; set `OPENAQ_API_KEY` in the platform dashboard).

**Live:** https://smart-air-pollution-detection.onrender.com (Render free tier — sleeps when idle,
first request after wake takes ~30–60s. Set `OPENAQ_API_KEY` in the service's Environment tab to enable
live OpenAQ stations; see `README_LEVEL322.md`.)

Trained models are committed (`models/`, `models_forecast/`), so the app runs
out of the box. To retrain: `python train.py --all` (Level 1) and
`python -m forecasting.train_forecast --horizon 24` (Level 2; data downloads
itself, cached under `data/`).

## Data sources (all free, no API key)

- **CPCB** hourly AQI + 15-minute snapshot via `Vonter/india-cpcb-aqi` (ODbL; originated from CPCB repositories)
- **Open-Meteo** archive/forecast APIs (ERA5 weather; CAMS air-quality model — always labelled as model output, never as station measurements)
- Original daily dataset (2015–2019, 26 cities) in `CODE/Dataset/`

## Repository structure

```
ABSTRACT/  BASE PAPER/  DOCUMENTATION/  PPT/  DEVELOPER REPORT/   (original project documents)
CODE/
  Dataset/                     original daily CSVs (2015-2019)
  New air pollution data.ipynb original experiment notebook
  MODIFIED_CODE/               the upgraded Flask app (Levels 1-3.5)
    app.py  aqi.py  ml_pipeline.py  train.py
    forecasting/               Level-2/3/3.5 data, features, training, live layer
    notebooks/                 02 forecasting · 03 live dashboard · 04 live forecast · 05 extended+OpenAQ · 06 all-horizon extended · 07 full OpenAQ+prod · 08 blended · 09 chart+automation · 10 multi-city · 11 intervals · 12 evaluation matrix · 13 accumulation · 14 JSON API · 15 forecast API · 16 sessions · 17 Level-1 prospective · 18 snapshot intervals · 19 all-city stations · 20 OpenAQ intervals · 21 station accumulation · 22 lookup all cities · 23 city-blind detection · 24 all-cities forecast · 25 pooled quantiles · 26 snapshot skill
    templates/  static/  models/  models_forecast/  data/
```
