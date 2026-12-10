# TK123941 — Air Pollution Project: Audit & Next-Level Upgrade Plan

Project: **A Smart Air Pollution Detector Using Machine Learning**
Base paper: *Detection and Prediction of Air Pollution using Machine Learning Models* (IJETT, May 2018)

## 1. What exists today (verified by inspection)

### Code
- `CODE/MODIFIED_CODE/app.py` — Flask app, 137 lines. Routes: `/` `/load` `/view`
  `/preprocess` `/model` `/prediction`. Upload CSV → preprocess → train one of
  Logistic Regression / Random Forest / Decision Tree / CatBoost → predict High/Low.
- `CODE/New air pollution data.ipynb` — 30 cells, the original experiment.
- Templates: old FreeHTML5/Bootstrap-3 template (`static/` has jQuery, 2014-era).
- No `requirements.txt`, no saved model, no tests. Bundled `venv/` is a broken
  Python 3.6 copy from another machine (paths point to `C:/Users/shruti/...`).

### Datasets (`CODE/Dataset/`)
| File | Rows | Cities | Period | Notes |
|---|---|---|---|---|
| `city air pollution data.csv` | 29,531 | 26 | Daily, 2015–2019 | Raw source. PM2.5 missing 15.6%, PM10 37.7%, NH3 35%, Xylene 61.3%, Toluene 27.2%, Benzene 19% |
| `preprocessed.csv` | 6,351 | 9 | 2015–2019 | After `dropna()` |
| `Airpolutifinaldataset.csv` | 6,351 | 9 | 2015–2019 | Near-duplicate of preprocessed.csv |

Columns: City, Date, PM2.5, PM10, NO, NO2, NOx, NH3, CO, SO2, O3, Benzene, Toluene, Xylene (+derived Pollution).

## 2. Critical problems to fix first (examiner will find these)

1. **PM2.5 is fabricated and the label leaks the answer.**
   `df['PM2.5'] = PM10*0.75 - 1.72` (app.py:47, notebook cell 7) throws away the
   *measured* PM2.5, then `Pollution = 1 if PM2.5 > 115` (app.py:48).
   That means `Pollution=1 ⇔ PM10 > 155.6` — a deterministic rule. In the app,
   PM2.5 is also kept as a feature, so the model mostly re-learns its own threshold.
   Any ~99% accuracy is meaningless.

2. **78.5% of data is deleted.** `dropna()` shrinks 29,531 → 6,351 rows and
   26 → 9 cities (Ahmedabad, Mumbai, Chennai, Bengaluru, etc. silently vanish).
   This is selection bias, not cleaning.

3. **Prediction output is inverted in the Flask app.**
   Encoding is `1 = High (>115)`, but app.py:127-130 prints `0 → "High Pollution"`,
   `1 → "Low Pollution"`. The notebook (cell 29) has it correct; the app does not.

4. **Prediction form/template bugs.** `templates/prediction.html` has the field
   name `NO2` twice (lines 109 & 113); the model is retrained from scratch on every
   prediction request and never saved; all errors are swallowed by bare `except:`.

5. **Random train/test split on time-series data** leaks tomorrow into yesterday.
   Adjacent days of the same city land in both sets. Must split by time
   (e.g. train 2015–2018, test 2019).

6. **Only accuracy is reported**, on an imbalanced target (High = 1,475/6,351 = 23.2%;
   always predicting "Low" already scores 76.8%). No precision/recall/F1/confusion matrix.

7. **The base paper's second half is missing.** The 2018 paper does (a) detection
   with logistic regression and (b) **autoregression forecasting of PM2.5** (7-day,
   MSE 27.0). The implemented project dropped forecasting entirely and dropped all
   weather features (temperature, wind, dewpoint, pressure) that the abstract claims are central.

8. **Binary High/Low ≠ Indian AQI.** CPCB's National AQI has 6 categories
   (Good 0–50, Satisfactory 51–100, Moderate 101–200, Poor 201–300,
   Very Poor 301–400, Severe 401–500) computed as the maximum sub-index across
   pollutants. A 115 µg/m³ cut is not a CPCB standard.

9. **Stale data:** 2015–2019 only (pre-COVID, pre-current CPCB CAAQMS network).

## 3. New datasets found online (Dec 2026 search)

### Recommended for training (pick ONE as primary)
| # | Dataset | Coverage | Why / caveat |
|---|---|---|---|
| A | Kaggle: *Air Quality Dataset: Indian Cities (2022-2025)* — `bhautikvekariya21/air-quality-dataset-indian-cities-2022-2025` | Hourly, **842,160 rows, 29 cities, 63 cols** (pollutants + weather + lat/lon), 2022–2025 | Best drop-in replacement: hourly resolution enables lag/rolling features and real forecasting. Licence CC BY-NC-SA 4.0. ~405 MB |
| B | GitHub: `Vonter/india-cpcb-aqi` | 15-min station-level + hourly AQI, sourced from the **official CPCB Data/AQI Repository**, as Parquet / CSV.gz on GitHub Releases | Most official & reproducible, no Kaggle login needed. Licence ODbL-1.0. Includes `fetch.py`/`parse.py` |
| C | Kaggle: *Delhi Air Quality: CPCB Station Data (2010–2026)* — `yug201/delhi-air-quality-cpcb-hourly-2010-2026`, and *Delhi Air Quality Monitoring 2023–2026* (162,096 hourly CAAQMS rows + 57,946 official AQI rows, 7 stations) | Hourly, Delhi only, pollutants + meteorology | Excellent if the project narrows to Delhi (deepest data, official AQI labels). Cite CPCB |

### For live / real-time data in the app
- **CPCB (official):** https://airquality.cpcb.gov.in — CAAQMS Data Repository & AQI Repository; also data.gov.in resource *"Real time Air Quality Index from various locations"* (hourly). Best authority; portal downloads are manual/captcha-limited, so prefer (B) for programmatic access.
- **OpenAQ API v3:** https://docs.openaq.org — free with API key (`X-API-Key` header), global PM2.5/PM10/NO2/SO2/CO/O3 + temp/RH for some locations. ⚠️ v1/v2 endpoints were retired 31 Jan 2025 — use v3 only.
- **Open-Meteo Air Quality API:** https://open-meteo.com/en/docs/air-quality-api — no API key, hourly PM2.5/PM10/NO2/O3/SO2/CO from Copernicus CAMS, up to 7-day forecast for any lat/lon. ⚠️ For India this is the ~45 km CAMS *global model*, not a ground station — label it "model forecast", never present as CPCB measurement. Its companion Weather API (also keyless) is ideal for temperature/humidity/wind features.
- Kaggle *India Air Quality 2025 — 11 Cities (OpenAQ)* (`transformer1/india-air-quality-2025-11-cities-openaq`, CC0) — smaller daily alternative.

> Always record units per column (µg/m³ vs CO in mg/m³) — mixing them silently corrupts AQI sub-indices.

## 4. Recommended next-level design

### Level 1 — Fix & make correct (mandatory, ~1–2 days)
- Use **real measured PM2.5**; never overwrite a measured column with a formula.
- Replace `dropna()` with per-city time-aware imputation (interpolation / median);
  drop only columns missing >~40% (e.g. Xylene in the old data) with justification.
- **Time-based split** (train ≤2018, test 2019 for old data; last 20% of timeline for new).
- Compute proper **Indian NAQI** (CPCB breakpoints, max sub-index) → 6-class target.
- Save a single sklearn **Pipeline** (imputer + scaler + encoder + model) with `joblib`;
  prediction loads it — no retraining per request. Fix inverted label & duplicate form field.
- Report precision/recall/F1/confusion matrix/ROC-AUC with `class_weight="balanced"`.
- Fresh environment: Python 3.11/3.12 + `requirements.txt`; delete the bundled broken venv.
  *(Expected accuracy will drop — that is correct and defensible in a viva.)*

### Level 2 — Real forecasting model (the "next level" core, ~3–5 days)
Reframe the problem back to the base paper, properly:
- **Task:** regress next-24h (and optionally 72h / 7-day) PM2.5 & AQI per city/station,
  from hourly data (Dataset A or B). Keep 6-class AQI classification as a secondary output.
- **Features:** lags (1h, 24h, 7d), rolling means (24h, 7d), calendar (hour, month,
  weekday, season), weather (temp, humidity, wind speed/direction, pressure, rain),
  other pollutants, city/station ID.
- **Models to benchmark:** persistence baseline → Ridge/ARIMA → Random Forest,
  XGBoost/LightGBM/CatBoost regressors → (optional) LSTM. Compare with
  RMSE/MAE/R² under time-series cross-validation; explain with feature importance/SHAP.
- Deliverable: new notebook `02_forecasting.ipynb` + honest comparison table.

### Level 3 — Live product (polish, ~3–5 days)
- FastAPI (or cleaned Flask) + Streamlit/Plotly dashboard: pick city/station →
  current AQI & category, pollutant breakdown, 7-day chart, next-24h forecast,
  station map (lat/lon + Leaflet/Folium), health advisory per category
  (this directly answers the abstract's "lack of personalization" complaint).
- Hourly ingestion job: CPCB via `Vonter/india-cpcb-aqi` releases or OpenAQ v3
  (key in `.env`); weather from Open-Meteo. Store in SQLite (Postgres later).
- `Dockerfile`, README with run instructions, screenshots for documentation/PPT.

### Suggested new structure
```
air-pollution-v2/
  data/raw/  data/processed/
  notebooks/01_eda.ipynb  02_forecasting.ipynb
  src/preprocess.py  train.py  predict.py  fetch_live.py
  app.py  models/model.joblib  requirements.txt  README.md
```

### Timeline
| Phase | Work | Time |
|---|---|---|
| 1 | Fix leakage, imputation, NAQI label, time split, saved pipeline | 1–2 days |
| 2 | Download hourly dataset A/B, EDA, forecasting benchmark | 3–5 days |
| 3 | Live dashboard + API ingestion + Docker | 3–5 days |
| 4 | Rewrite Abstract/Documentation/PPT results & limitations | 1–2 days |

### Explicitly avoid
- LSTM/deep learning on the old 6,351 daily rows (too little data — reviewers notice).
- Presenting CAMS/Open-Meteo model output as measured CPCB data.
- Claiming >95% accuracy on a leaking target; a honest 75–85% F1 / good RMSE with
  correct methodology scores higher in review/viva.
- IoT sensor hardware unless the goal specifically requires it — calibrated low-cost
  sensors vs CPCB reference stations is a research project in itself.

## 5. Sources
- Kaggle Indian Cities 2022–2025: https://www.kaggle.com/datasets/bhautikvekariya21/air-quality-dataset-indian-cities-2022-2025
- GitHub india-cpcb-aqi: https://github.com/Vonter/india-cpcb-aqi
- CPCB portal: https://airquality.cpcb.gov.in · data.gov.in: https://data.gov.in/resource/real-time-air-quality-index-various-locations
- OpenAQ v3 docs: https://docs.openaq.org/about/about
- Open-Meteo Air Quality: https://open-meteo.com/en/docs/air-quality-api
