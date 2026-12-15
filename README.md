# Smart Air Pollution Detector

**Know your air — for any city, town or village on Earth, in seconds.**

Check measured air pollution for a place and date, grade your own pollutant
readings with AI, forecast the next week hour-by-hour, and watch live stations
on a world map. Free to use, no sign-up, works on phone and desktop.

**Live app:** https://smart-air-pollution-detection.onrender.com

---

## Try it now (no installation)

1. Open the [live app](https://smart-air-pollution-detection.onrender.com).
2. On the home page pick **Delhi** and **2026-01-01**, then press
   **Get Air Quality** — you'll see **428, Severe**, the pollutants behind it,
   the weather that day, and what the AI model predicted.
3. Or scroll to **"Anywhere in the world"**, type `London` (or any village
   name, or coordinates like `51.5007,-0.1246`), and look.

Nothing to install, nothing to pay. The first visit after a quiet period can
take up to a minute while the free server wakes up — after that it's fast.

## What you can do

| Page | What it does | Good for |
|---|---|---|
| **Lookup** | Measured air quality for a city + date (India, or anywhere) | "How bad was the air yesterday?" |
| **Detect** | Predict the AQI category from pollutant readings you type/paste | Sensors, homework, hypotheticals |
| **Forecast** | AQI prediction 1–168 hours ahead, with an 80% interval and ranked city table | Planning the week |
| **Live Dashboard** | Live weather, model air quality, station map and measured stations | Right now, where you are |
| **JSON API** | The same answers as machine-readable data | Apps, scripts, research |

There is deliberately no account, no uploads, and no clutter — just those
four pages, plus a theme button (sun / moon / monitor icons, top right).

## Step-by-step guides

### 1. Look up air quality for any place — Lookup page

**For places in India**

1. Choose a city (283 cities for the measured snapshot week) and a date.
2. Press **Get Air Quality**.
3. Read the big number and category, the severity meter (0–500), the dominant
   pollutant, a health advisory, and the source label underneath — it always
   says whether the numbers are *measured* or *modelled*.

**For anywhere else in the world**

1. In the **"Anywhere in the world"** box, type a city, town or village name
   (e.g. `London`, `Corris`), or raw coordinates like `51.5007,-0.1246`.
2. Pick a date and search.
3. You'll get the Indian NAQI grade **and** a US EPA AQI beside it, the
   nearest-station distance when stations were used, and the weather.

Under the hood, lookup tries sources in order and labels the winner:
CPCB measured snapshot (India, snapshot week) → nearby OpenAQ ground stations
(distance-weighted) → the global CAMS air-quality model.

### 2. Understand your result

AQI is the worst pollutant sub-index, scaled 0–500 (Indian NAQI):

| AQI range | Category | Plain-English advice |
|---|---|---|
| 0–50 | **Good** | Air is acceptable — enjoy the outdoors. |
| 51–100 | **Satisfactory** | Sensitive people should avoid long, hard outdoor exertion. |
| 101–200 | **Moderate** | Lung/heart conditions, children and elderly: limit exertion. |
| 201–300 | **Poor** | Sensitive groups stay in; wear an N95 if you must go out. |
| 301–400 | **Very Poor** | Avoid outdoor exertion; windows closed. |
| 401–500 | **Severe** | Stay indoors, windows closed, purifier if you have one. |

On the Forecast page you can also pick a health profile (asthma, heart,
elderly, children) and the advice is personalised.

### 3. Detect the category from your own readings — Detect page

1. Type any city name (start typing — Indian cities are suggested, anything
   else works too).
2. Enter the pollutant concentrations you measured (units are shown next to
   each field; CO is mg/m³, everything else µg/m³).
3. Press **Predict** — you get the category plus the model's confidence.

PM2.5 is deliberately **not** asked for: in the training data the official
category is computed *from* PM2.5, so feeding it in would let the model cheat
instead of learn. It estimates the grade from PM10 and the gases instead.
(The Lookup page still shows you measured PM2.5 whenever stations report it.)

### 4. Forecast the coming week — Forecast page

Pick a city (or a worldwide **Place**), a horizon (**+1h, +24h, +72h, +168h**),
a health profile, and a data mode:

| Mode | Origin | Use it when… |
|---|---|---|
| **Dataset** | Last hour of the 2017–2023 CPCB training data | You want the long-history behaviour (130 cities) |
| **Snapshot** | Last hour of the measured Jan-2026 CPCB week (283 cities) | You want the freshest *measured* origin |
| **Live** | Right now, from the CAMS model (~45 km grid) | You want today — experimental, labelled as such |
| **OpenAQ** | Live ground stations near the city | You want measured stations (needs the server's API key) |

You'll get the predicted AQI and category, a chart, a ranked table of
cities, and — for measured modes — an **80% prediction interval**: in honest
past hold-out tests, about 8 in 10 similar forecasts landed inside it. The
page always shows the honest caveat for each mode; the CAMS "live" mode
intentionally shows no interval, because putting a confidence band on a
model-of-a-model would mislead.

Worldwide places support the **Live** and **OpenAQ** modes. Dataset/Snapshot
models are trained on Indian data and say so if you try them elsewhere.

### 5. Live Dashboard

- Pick one of the 10 dashboard cities from the dropdown, **or** type any
  place worldwide into the Place field.
- Current weather + CAMS air quality cards, a 7-day PM2.5 chart (model —
  labelled), a world map with clustered station pins (your place gets its
  own marker and popup), the all-cities table, live OpenAQ stations near
  you, and — for Indian cities — the measured CPCB snapshot card.

### 6. Themes and printing

- The icon button (top right) cycles **sun = Light → moon = Dark →
  monitor = Auto**. Auto follows your device's appearance and updates live,
  including the map. Hovering shows the current mode as a tooltip.
- Press **Ctrl/Cmd+P** on any result page to print a clean report — menus,
  forms and the map are hidden and the page prints light-on-white even from
  dark mode.

## API for developers

Base URL (live): `https://smart-air-pollution-detection.onrender.com`.
Everything is JSON, no key required.

| Endpoint | What it does |
|---|---|
| `GET /healthz` | Status + app level + artifact checks |
| `GET /api/v1/cities` | City lists the app knows |
| `GET /api/v1/lookup?city=Delhi&date=2026-01-01` | India lookup report |
| `GET /api/v1/lookup?place=London&date=2026-01-01` | Worldwide lookup report |
| `POST /api/v1/predict` | Grade one set of readings (JSON body, see below) |
| `GET /api/v1/forecast?city=Delhi&horizon=24&mode=snapshot` | Forecast for an Indian city |
| `GET /api/v1/forecast?place=London&mode=live&horizon=24` | Forecast for any place |

```bash
curl "https://smart-air-pollution-detection.onrender.com/api/v1/lookup?place=London&date=2026-01-01"
curl "https://smart-air-pollution-detection.onrender.com/api/v1/forecast?city=Delhi&horizon=24&mode=snapshot"
curl -X POST https://smart-air-pollution-detection.onrender.com/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"city":"Delhi","date":"2026-01-01","PM10":180,"NO":20,"NO2":90,"NOx":110,
       "NH3":15,"CO":2.5,"SO2":30,"O3":40,"Benzene":3,"Toluene":8,"Xylene":2}'
```

Errors are explicit JSON: `400` lists every invalid field, `404` means no
data source has that place/date, `502` means an upstream source couldn't be
built, `503` means the model isn't on the server.

## Run it on your own computer

You need Python 3.12. From this repo:

```powershell
cd CODE\MODIFIED_CODE
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py          # http://127.0.0.1:5000
```

(macOS/Linux: `source .venv/bin/activate` instead of the Activate.ps1 line.)

Optional: put `OPENAQ_API_KEY=…` in `CODE/MODIFIED_CODE/.env` (see live
templates) to enable measured OpenAQ stations worldwide. Without it, lookup
and the dashboard fall back to the CPCB snapshot / CAMS model and say so.

With Docker (Gunicorn, verified):

```powershell
cd CODE\MODIFIED_CODE
docker build -t smart-air-pollution:latest .
docker run -d -p 5000:5000 --env-file .env smart-air-pollution:latest
```

To deploy your own copy free on Render (or Fly.io/Docker anywhere), follow
**[DEPLOY.md](DEPLOY.md)** — it uses the included `render.yaml` Blueprint.
Trained models are committed, so a fresh deploy works out of the box.

## Data sources, models, and honest limitations

- **CPCB snapshot (measured)** — one week, 2025-12-25 → 2026-01-01, 283
  Indian cities. Superb for that week; it is not live telemetry and the
  pages label it as such.
- **OpenAQ (measured)** — live ground stations worldwide, combined by
  distance weighting for arbitrary places. Needs the server's free API key.
- **CAMS (model)** — Copernicus air-quality model via Open-Meteo, covering
  the whole planet on a ~45 km grid. Useful everywhere, but it is *model
  output, not a street-level measurement* (vs CPCB stations its correlation
  is only ≈0.25) — every page labels it "model".
- **ERA5/Open-Meteo weather** — historical and live weather for context.
- **Detector** — a CatBoost classifier trained on CPCB daily data with a
  proper time-based split; it is *city-blind* (pollutants only), which is
  why it works for places it has never seen.
- **Forecast** — pooled CatBoost models per horizon over 130 training
  cities, blended 50/50 with persistence (the blend was the robust choice
  across every regime evaluated), plus calibrated 80% intervals. Forecasts
  get less certain the further out they go — that's what the interval is for.

Original daily dataset (2015–2019, 26 cities) lives in `CODE/Dataset/`.

## Troubleshooting

| Problem | What to try |
|---|---|
| "Could not find place" | Check the spelling, try a nearby bigger town, or enter coordinates like `51.5007,-0.1246`. |
| "No air-quality data available" | Try a recent date — CAMS archive covers recent years, forecasts the next 7 days. Ocean/rural spots with no stations still get CAMS in most cases. |
| Live page is slow the first time | Free-tier servers sleep; the first request wakes the app (and loads models). Later visits are cached for 30 minutes. |
| OpenAQ card says the key is rejected/quota exhausted | Set a valid free `OPENAQ_API_KEY` (see Run locally). Everything else keeps working via CAMS. |
| Theme seems stuck | Cycle the icon button to **Auto** (monitor) to follow your device, or pick sun/moon to force one. |
| Forecast says choose a listed city (worldwide place) | Dataset/Snapshot are India-only — switch the mode to **Live** or **OpenAQ**. |

## Project layout

```
CODE/MODIFIED_CODE/          the app (Flask)
  app.py                     routes, API, security headers, theme/caching plumbing
  aqi.py                     Indian NAQI computation + health advisories
  forecasting/
    geo.py                   place-name → coordinates resolver
    lookup.py                location+date reports (India + worldwide, IDW)
    aqi_us.py                US EPA AQI for worldwide results
    live.py                  Open-Meteo/CAMS dashboard layer + SVG charts
    live_forecast.py         forecast origin builders (snapshot/live)
    openaq.py                OpenAQ v3 client (paced, cached, SWR)
    features.py / blend.py   forecast features + persistence blending
    train_forecast*.py       pooled model training
  ml_pipeline.py             Level-1 detector training/preprocessing
  train.py                   retrain the detector
  templates/  static/        the five pages + design system (app.css)
  models/  models_forecast/  trained artifacts (committed)
  tests/                     unit tests (no network, no API key needed)
scripts/weekly_update.ps1    weekly refresh: ingest → retrain → evaluate → test → push
```

## Development

```powershell
cd CODE/MODIFIED_CODE
.\.venv\Scripts\python.exe -m unittest discover -s tests   # full suite, all mocked/offline
.\.venv\Scripts\python.exe -m ruff check .                 # lint (CI enforces it)
```

- Submission documents (abstract, documentation, PPT) regenerate from the
  metrics artifacts with `python scripts/generate_submission_docs.py`.
- The analysing notebooks live in `CODE/MODIFIED_CODE/notebooks/`
  (02–26: forecasting, blending, intervals, APIs, worldwide expansion).
- Every change lands as a numbered level with its own report in
  `CODE/MODIFIED_CODE/README_LEVEL*.md`; the full changelog is in
  **[LEVEL_HISTORY.md](LEVEL_HISTORY.md)**. The app reports its current
  level at `GET /healthz`.

## History in one paragraph

Built from the 2018 IJETT base paper after a line-by-line audit found
critical defects (fabricated PM2.5, target leakage, a shuffled time-series
split, inverted output, a broken bundled environment). Level 1 fixes the
detector; Level 2 adds hourly forecasting; Level 3 adds the live dashboard,
the JSON API, per-visitor safety, and a public deployment — then expands
coverage city-by-city across India and finally to *any place on Earth*, with
themes and print support. The original documents are preserved in `ABSTRACT/`,
`DOCUMENTATION/`, `BASE PAPER/`, `DEVELOPER REPORT/` and `PPT/`.
