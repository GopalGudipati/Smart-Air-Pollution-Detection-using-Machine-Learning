# Level-1 Fix — what changed and how to run

## Critical fixes
| Original bug | Fix |
|---|---|
| PM2.5 overwritten as `PM10*0.75-1.72`, label derived from it (leakage) | Real measured PM2.5 used for NAQI; PM2.5 excluded from model features (`ml_pipeline.py`, `aqi.py`) |
| `dropna()` deleted 78.5% of rows, 17/26 cities | Per-city median imputation; rows kept unless no AQI can be computed |
| Prediction printed inverted (`0` = "High Pollution") | Predicts CPCB NAQI category name directly (Good…Severe) + health advisory |
| Binary target at PM2.5 > 115 | Official Indian NAQI: max sub-index across PM2.5/PM10/SO2/NO2/CO/O3/NH3, 6 categories |
| Random train/test split on time series | Time split: most recent 20% of dates = test |
| Only accuracy, on an imbalanced target | Accuracy + precision/recall/F1 (macro) + confusion matrix, `class_weight="balanced"` |
| DecisionTree retrained per prediction request, nothing saved | Single sklearn Pipeline saved with joblib (`models/model.joblib`) |
| Duplicate `NO2` form field; city as magic integers | Form fixed; city selected by name; date input added |
| Broken Python 3.6 `venv/` copied from another PC; no requirements file | Use a fresh Python 3.11/3.12 venv + `requirements.txt` (old venv can be deleted) |

Note: accuracy will be lower than the old inflated ~99% — that is expected and correct,
because the old number measured a deterministic formula, not learning.

## Run (offline training, recommended)
```powershell
cd TK123941\CODE\MODIFIED_CODE
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python train.py            # Random Forest; add --all to benchmark all 4 algorithms
python app.py              # http://127.0.0.1:5000  (prediction page uses models/model.joblib)
```
`python train.py --all` writes confusion matrices + metrics to `models/metrics.json`
and the cleaned data (real PM2.5 + AQI columns) to `data/preprocessed_v2.csv`.

## Run (through the website, original flow)
1. `python app.py` → Upload Dataset (`../Dataset/city air pollution data.csv`)
2. Preprocess (split % = test size; split is by date) → Model (choose algorithm)
3. Prediction: pick city + date, enter PM10/NO/NO2/NOx/NH3/CO/SO2/O3/Benzene/Toluene/Xylene.
   PM2.5 is intentionally not asked for — see `ml_pipeline.py` docstring.

## Verified results (train.py --all, time-split test = most recent 20% of dates)
Rows kept: **29,531 / 29,531, all 26 cities** (Xylene flagged high-missing and imputed, not dropped).
NAQI counts: Good 2,472 · Satisfactory 9,383 · Moderate 10,276 · Poor 3,405 · Very Poor 3,036 · Severe 959.
Split cutoff 2019-11-07 → train 23,643 / test 5,888 rows.

| Algorithm | Accuracy | F1 (macro) | Precision (macro) | Recall (macro) |
|---|---|---|---|---|
| Logistic Regression | 0.714 | 0.576 | 0.554 | 0.674 |
| Random Forest | 0.871 | 0.751 | 0.813 | 0.737 |
| Decision Tree | 0.815 | 0.692 | 0.684 | 0.719 |
| **CatBoost (selected, best F1)** | 0.869 | **0.772** | 0.744 | 0.814 |

These honest numbers replace the old inflated accuracy obtained from the leaked synthetic PM2.5.
Full confusion matrices are in `models/metrics.json`.

## Files
- `aqi.py` — CPCB NAQI breakpoints, sub-index interpolation, categories, advisories
- `ml_pipeline.py` — cleaning/imputation, time split, pipelines, metric helpers
- `train.py` — reproducible offline training + metrics + saved model
- `app.py` — Flask routes (same URLs as before)
- `models/` — `model.joblib`, `metrics.json` (created by training)
- `data/preprocessed_v2.csv` — cleaned dataset with NAQI label columns
