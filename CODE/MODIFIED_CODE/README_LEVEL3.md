# Level 3 — Live Dashboard (`/live`)

A live layer on top of Level 1 (detection) and Level 2 (forecasting). Two free, keyless
sources are used — and **labelled honestly in the UI**, because they are not the same thing:

| Source | What it is | How the page labels it |
|---|---|---|
| Open-Meteo Weather API (fetched at request time) | Current + 7-day hourly weather **forecast** for the city centre | "current conditions", fetched-at timestamp shown |
| Open-Meteo Air Quality API (Copernicus CAMS, fetched at request time) | Current + 7-day hourly PM2.5/PM10/NO2/O3/SO2/CO **model forecast** (~45 km over India) | "CAMS … (model, not measurement)" everywhere |
| CPCB 15-min snapshot `latest-air-quality.parquet` (Vonter/india-cpcb-aqi, ODbL) | **Measured** pollutants + meteo at 543 stations, one week: 2025-12-25 05:15 IST … 2026-01-01 05:15 IST | "CPCB measured snapshot", period + per-station latest times shown; city NAQI from station medians via Level-1 `aqi.py` |

## What the page shows (`/live?city=Delhi`, default Delhi)
1. **Current condition cards** — temperature, humidity, wind, pressure + CAMS PM2.5/PM10/NO₂/O₃, with fetch timestamp.
2. **7-day CAMS PM2.5 chart** — dependency-free server-rendered SVG; missing hours break the line (time axis stays honest).
3. **Leaflet/OpenStreetMap** — marker per city (10 cities fetched in parallel), popup with CAMS PM2.5/temp/humidity; tiles need internet, the table below always works offline-of-tiles.
4. **All-cities table** — current CAMS/weather for the 10 cities, city names link to that city's page.
5. **CPCB measured snapshot card** — measured city NAQI + dominant pollutant + advisory (Level-1 NAQI logic on real latest readings), and the top stations in the city by PM2.5 with their latest measured values/times. Uses each station's latest *usable* (non-all-NaN) reading.
6. **Refresh** — `?refresh=1` button refetches APIs; otherwise responses are cached **30 minutes** (auto-refresh TTL). `python -m forecasting.refresh_live` forces a fetch of all cities and writes `data/live_snapshot.json` (schedule hourly via Task Scheduler/cron in a deployment).

Verified example (2026-12-10 fetch): Delhi CAMS PM2.5 54.9 µg/m³, temp 22.4 °C — while the CPCB snapshot
(Dec 2025–Jan 2026) measured Delhi NAQI 417 Severe (PM2.5 dominant, 40 stations). The contrast is
itself a good viva talking point: CAMS is a smoothed model forecast, CPCB stations are ground truth.

Snapshot NAQI by city (latest usable station readings, winter week): Delhi 417 Severe ·
Kolkata 314 Very Poor · Ahmedabad 234 Poor · Pune 160 Moderate · Patna 168 Moderate ·
Lucknow 152 Moderate · Bengaluru 127 Moderate · Hyderabad 93 Satisfactory ·
Mumbai 92 Satisfactory · Chennai 91 Satisfactory.

## Run
```powershell
cd TK123941\CODE\MODIFIED_CODE
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt     # now includes pyarrow (snapshot parquet)
python app.py                        # http://127.0.0.1:5000/live  (snapshot auto-downloads ~14 MB once)
python -m forecasting.refresh_live   # CLI refresh -> data/live_snapshot.json
```

## Files
- `forecasting/live.py` — Open-Meteo weather+CAMS fetch (parallel all-city current), CPCB snapshot download/normalise/latest-usable-station view, SVG chart, 30-min cache
- `forecasting/refresh_live.py` — hourly-refresh CLI writing `data/live_snapshot.json`
- `templates/live.html` — dashboard (cards, SVG chart, Leaflet map, tables, snapshot station table)
- `app.py` `/live` route (nav link added on the home page)
- `notebooks/03_live_dashboard.ipynb` — runnable walkthrough with verified outputs
- `data/latest-air-quality.parquet` (14 MB, cached), `data/live_snapshot.json`

## Limitations / next steps
1. **Not truly real-time CPCB**: the snapshot file is static (Dec 2025 week). A deployment would
   add OpenAQ v3 (free API key, `X-API-Key` header; v1/v2 retired Jan 2025) or scrape CPCB's
   CAAQMS repository on an hourly job into the same station table — the snapshot code path is
   shaped for that swap (same columns).
2. CAMS covers India at ~45 km: fine for city-scale context/forecast shape, **never** present it as a station reading.
3. The Level-2 forecasting model is not fed live weather here (its training inputs end at the
   dataset's last hour); wiring live ERA5-forecast weather features + fresh CPCB AQI history
   into `/forecast` is the natural Level-3.5 integration.
4. Leaflet tiles/CDN need internet in the *browser*; all data tables/charts are server-rendered.
