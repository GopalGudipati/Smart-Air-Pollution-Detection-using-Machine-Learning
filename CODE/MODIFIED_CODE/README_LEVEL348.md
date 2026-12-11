# Level 3.48 — City-blind detection: the detector now works for every city

## Problem
The shipped Level-1 detector one-hot encoded City (26 training cities). For any other
city the vector was all-zero — an unlabelled fallback — and the prediction form hard-listed
only those 26 cities. Detection was effectively unavailable outside them.

## Evaluation first (`forecasting/level1_cityblind_evaluation.py`, pre-registered rule)
Identical CatBoost pipeline minus the City feature (`ColumnTransformer(remainder="drop")`
over `NUMERIC_FEATURES`, so it still accepts FEATURES-shaped frames with any City string).
Deploy rule fixed beforehand: time-split macro-F1 within 0.03 of shipped **and**
prospective multi-city accuracy within 0.02.

| Evaluation | Shipped (city-aware) | City-blind |
|---|---|---|
| Time split (test 5,888, ≤2019-11-07 cutoff) | acc 0.869 / F1 0.772 | **acc 0.877 / F1 0.781** |
| Prospective multi-city station-days (n=1,769, unseen by both) | acc 0.721 / F1 0.596 | **acc 0.740 / F1 0.618** |

The City feature was pure overfitting — dropping it improves both evaluations. Verdict:
**deploy_cityblind_universal** (rule met with margin on both criteria, in the winning direction).

## Deployment
- `models/model.joblib` ← city-blind pipeline (served by `/prediction`, `/api/v1/predict`,
  and lookup's ML label). Previous shipped model preserved as
  `models/model_cityaware_backup.joblib`; candidate artifact kept as `model_cityblind.joblib`.
- Prediction form now lists all 283 lookup cities (Jinja loop over `LOOKUP_CITIES`);
  the API accepts any city string with identical pollutant-driven output
  (verified: Delhi ≡ Agartala ≡ Atlantis → same category + confidence).
- Lookup's Level-3.47 ML suppression **removed**: the city-blind label is meaningful for
  every city (measured NAQI remains the primary display; e.g. Agartala measured Good/47
  with ML "Severe" reflects model error on partial inputs, not a city artifact).
- Session-trained models via `/model` remain city-aware (they learn from the uploaded
  data's cities) — only the shipped default detector is city-blind.
- `LEVEL_VERSION` → **3.48**; docs regenerated (83-test count dynamic; F1/accuracy and
  prospective numbers quoted from `level1_cityblind_evaluation.json`).

## Tests (83 total)
- New `tests/test_level1_cityblind.py`: exact invariance of predictions+probabilities
  across known/unknown/invented cities (skipped in light CI — no CatBoost there).
- Prediction form lists Agartala + ≥283 options; lookup Agartala ML label present;
  healthz level assert updated. Ruff clean.

## Files
- `forecasting/level1_cityblind_evaluation.py`, `models/model.joblib` (replaced),
  `models/model_cityaware_backup.joblib`, `models/model_cityblind.joblib`,
  `models/level1_cityblind_evaluation.json`
- `app.py` (form cities + level), `templates/prediction.html` (option loop),
  `forecasting/lookup.py` (suppression removed)
- `tests/test_level1_cityblind.py`, `tests/test_api.py`, `tests/test_lookup.py`
- `notebooks/23_cityblind_detection.ipynb`, docs regen, `README_LEVEL348.md`, `README.md` row
