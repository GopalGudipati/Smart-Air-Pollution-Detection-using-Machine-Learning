# Level 2 — Hourly AQI Forecasting

Restores (and upgrades) the base paper's missing second half: **forecasting future PM/AQI
instead of only classifying the present**. Level 1 (detection, NAQI category from a single
row's pollutants) is unchanged and still available at `/prediction`.

## Task
Direct multi-horizon forecasting: at origin hour *t*, predict city-median AQI at
*t + horizon* for horizon ∈ {1h, 24h, 72h, 168h} with one model per horizon.

## Data (new, downloaded automatically — no account or API key needed)
| Source | What | Coverage |
|---|---|---|
| CPCB hourly AQI via `Vonter/india-cpcb-aqi` (`data/cpcb-aqi.csv.gz`, ODbL-1.0, from CPCB's AQI Repository) | Official hourly AQI per station → **median across stations per city-hour** | 2017-01-01…2023-12-31, 10 cities, 579,656 city-hours, AQI missing 4.0% |
| Open-Meteo Archive API (ERA5 reanalysis, no key) | Hourly temp, humidity, wind speed/direction, pressure, precipitation at each city centroid | Same period, weather missing 0.0% |

Cities: Delhi, Mumbai, Bengaluru, Hyderabad, Chennai, Kolkata, Pune, Ahmedabad, Lucknow, Patna.
Cached files: `data/cpcb-aqi.csv.gz` (17 MB, raw) and `data/hourly_city_aqi_weather.csv.gz` (7 MB, built dataset).
Each city is reindexed to a complete hourly grid so lag features are exact-hour shifts.

## Features (leakage-checked: everything ≤ origin *t*)
AQI lags 1/2/3/6/12/24/48/168h · rolling 24h & 168h mean/std · 1h/24h differences ·
stations reporting · weather at *t* + 24h weather rolling means · hour/month ·
target-time day-of-week/weekend · city (one-hot).

## Results (test = most recent 20% of timeline, cutoff 2022-08-07; train 434,990 / test 121,014 rows at +24h)

| Horizon | Persistence RMSE | Ridge RMSE | HistGradientBoosting RMSE | CatBoost RMSE (best) | Best R² |
|---|---|---|---|---|---|
| +1h | 19.7 | 19.0 | 17.2 | 17.2 | 0.962 |
| +24h | 43.7 | 39.7 | 38.5 | **38.3** | 0.809 |
| +72h | 57.1 | 48.0 | 46.7 | 46.2 | 0.723 |
| +168h | 63.6 | 52.1 | 50.7 | 50.1 | 0.675 |

MAE at +24h: persistence 26.3 → CatBoost 24.6. CatBoost is best at every horizon.
Skill vs persistence grows with horizon (−21% RMSE at +168h), because persistence decays
while lag/rolling/weather/calendar structure remains informative — a good viva point.
Per-city +24h RMSE (CatBoost vs persistence): Delhi 57.7 vs 67.0 · Patna 47.8 vs 54.2 ·
Pune 46.9 vs 53.5 · Lucknow 44.9 vs 49.8 · Ahmedabad 36.5 vs 42.8 · Kolkata 36.6 vs 41.1 ·
Mumbai 28.5 vs 32.1 · Chennai 28.4 vs 32.9 · Bengaluru 18.7 vs 20.8 · Hyderabad 16.7 vs 18.2.
Full per-city tables: `models_forecast/forecast_metrics.json`. Notebook: `notebooks/02_forecasting.ipynb`.

Demo (last dataset hour): Delhi AQI 369 at 2023-12-31 23:00 → predicted 362.3 (Very Poor) at +24h.

## Run
```powershell
cd TK123941\CODE\MODIFIED_CODE
.\.venv\Scripts\Activate.ps1
python -m forecasting.train_forecast                    # +24h (dataset cached after first run)
python -m forecasting.train_forecast --horizon 72       # any of 1 / 24 / 72 / 168
python -m forecasting.train_forecast --rebuild          # refetch CPCB + weather
python app.py                                           # http://127.0.0.1:5000/forecast
```
Outputs per horizon: `models_forecast/forecast_model_h{h}.joblib` (2 MB each, best model only).

## Files
- `forecasting/data.py` — CPCB download, city-hour median aggregation, Open-Meteo weather fetch (per-year, cached)
- `forecasting/features.py` — leakage-safe lags/rolling/calendar features, gap-aware time split, AQI→category
- `forecasting/train_forecast.py` — persistence/Ridge/HistGB/CatBoost benchmark, per-city metrics, demo forecast
- `forecasting/cities.py` — the 10 cities + centroids used for weather
- `app.py` `/forecast` + `templates/forecast.html` — pick city/horizon → predicted AQI + category + advisory + last 24h observed
- `notebooks/02_forecasting.ipynb` — narrative notebook with the verified result tables

## Limitations (state these in the report — examiners respect honesty)
1. The hourly-AQI file ends **2023-12-31**; CPCB 15-minute pollutant+meteo data exists per year
   (~500 MB/year) in the same repo's Releases — the natural next data upgrade for pollutant-level features.
2. ERA5 weather is **reanalysis**, not a forecast; a live system should swap in Open-Meteo weather *forecasts* at predict time.
3. The `/forecast` page forecasts from the **last hour of the cached dataset**, labelled as such — not a live forecast.
4. City-median AQI hides within-city hotspots (station-level forecasting is a further extension).
