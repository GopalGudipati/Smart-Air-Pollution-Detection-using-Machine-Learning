# Level 3.50 — Forecasting for every city with data (130 trained + 283 snapshot)

## Coverage now (mode-honest)
| Mode | Cities | Origin data |
|---|---|---|
| dataset | **130 training cities** (≥1,000 station-days, geocoded) | per-city trailing files (`data/cities_tail/`, last 400h) |
| snapshot | **283 snapshot cities** | measured snapshot week; ERA5 weather for the 10 coordinate cities (unchanged), snapshot-measured meteorology for the rest |
| live (CAMS) / OpenAQ | 10 coordinate cities (unchanged) | need lat/lon |

## Build pipeline (all committed for reproducibility)
1. `forecasting/geocode_cities.py` — Open-Meteo geocoding (IN-filtered, admin1=State,
   documented alias spellings) → `COORDS_EXTRA` for 130/131 qualifying cities
   (Chikkaballapur excluded: no IN hit under any spelling) + `TRAINING_CITIES` in cities.py.
2. `forecasting/build_allcities_dataset.py` — city-hour medians for 130 cities
   (5,906,122 rows → `data/hourly_allcities.csv.gz`, 23.7 MB) + per-city tails.
   **Weather-free pivot**: the first build fetched ERA5 per city-year and hit persistent
   archive-API 429s; a weather-free gate showed ≤2.4% RMSE cost vs with-weather blind
   models, so pooled training uses AQI lag/rolling + calendar features only — no weather
   dependency anywhere in the training path.
3. `forecasting/train_forecast_allcities.py` — pooled city-blind point (base + extended)
   and q10/q90 extended-quantile models per horizon (CatBoost 500×d8, numeric-only
   pipeline), one subprocess per horizon (memory isolation after an OOM crash at +72h),
   per-horizon checkpoint/resume. Staged as `*_pooled*`, evaluated, then deployed below.

## Evaluation (`forecast_allcities_evaluation.json` + `forecast_pooled_subset_evaluation.json`)
Pooled time-split (130-city pool, not comparable to shipped 10-city): +1h 28.3 / +24h 50.3 /
+72h 57.1 / +168h 60.7 RMSE. **Subset decision** (pooled base models on the original 10-city
test, pre-registered rule +24h ≤1.05, all ≤1.10): ratios **1.008 / 1.023 / 1.041 / 1.033 →
pooled_as_canonical**. Snapshot-week +24h origins: pooled-ext 42.9 vs shipped-ext 39.2
(both in-sample) vs shipped-base 60.5 (true holdout reference).

## Deployment
- Canonical `forecast_model_h*` files now hold pooled city-blind models; all 24 shipped
  city-aware files preserved as `*_cityaware_backup.joblib` (rollback = rename back).
- Serving: dataset mode loads the requested city's tail file (400 rows — the ranked
  multi-city table loads all 130 tails, still trivial vs the previous whole-file load);
  legacy 10-city file remains as fallback. Validation is mode-aware in HTML + API
  (dataset→130 training, snapshot→283, live/OpenAQ→10 coordinate), with per-mode 400 hints.
- Served values changed accordingly (recorded): Delhi dataset +24h **368.7** (was 365.7),
  interval [284.6, 430.1]; Delhi snapshot +24h **404.7** (was 404.4), interval [278.1, 479.7].
  New-city proofs: Agartala snapshot 86.0 → 75.3 Satisfactory [33.4, 95.6];
  Yamuna Nagar (largest non-forecast training city) dataset 196.0 → 208.4 Poor.

## Tests (87 total)
New: snapshot-met weather conversions + trailing-space city matching; mode-aware API
validation (snapshot-only city accepted/rejected per mode); pooled forecast pipeline
city-invariance. Existing mocked HTML/API tests unchanged in behaviour.

## Files
- `forecasting/geocode_cities.py`, `build_allcities_dataset.py`, `train_forecast_allcities.py`,
  `evaluate_pooled_subset.py`, `cities.py` (COORDS_EXTRA/TRAINING_CITIES), `data.py` (COORDS_ALL),
  `live_forecast.py` (snapshot-met weather + strip matching)
- `data/hourly_allcities.csv.gz`, `data/cities_tail/*.csv.gz` (130 files)
- `models_forecast/` canonical pooled models + `*_cityaware_backup.joblib` + 2 evaluation JSONs
- `app.py` (tail serving, mode-aware validation, dropdowns, level → 3.50)
- `tests/test_aqi_features.py`, `tests/test_api.py`, `tests/test_level1_cityblind.py`
- `notebooks/24_allcities_forecast.ipynb`, docs regen, `README_LEVEL350.md`, `README.md` row

## Fixup (same level, second commit)
Pre-deploy review caught a trailing-space defect: the source City `Kurukshetra ` (space
suffix) had propagated into `COORDS_EXTRA`/`TRAINING_CITIES` keys and its tail filename,
while validation/dropdowns use stripped names — dataset mode for that city would have
404'd. Fixed by stripping City values in the geocoder, the dataset builder, the committed
`cities.py` block, `hourly_allcities.csv.gz` and the tail file (renamed), plus a regression
test (`test_dataset_mode_accepts_stripped_training_city`). Verified locally end-to-end:
Kurukshetra dataset +24h 129.0 → 145.2 Moderate.
