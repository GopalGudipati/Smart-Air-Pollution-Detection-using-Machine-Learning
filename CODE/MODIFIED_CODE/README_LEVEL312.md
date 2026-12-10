# Level 3.12 — Prediction intervals (quantile regression) + CSV export

## Quantile models (`forecasting/quantile_evaluation.py`)
CatBoost quantile regressors (q10/q90, 500 trees) for the **+24h** horizon, trained on exactly
the shipped model's training segment (targets ≤ 2022-08-07, 434,990 origins), so all three
evaluation segments are genuine holdouts for them too:

| Segment (n) | Raw q10–q90 coverage (nominal 80%) | Mean width | Endpoint-blended (α=0.5) coverage | Widened-to-point coverage |
|---|---|---|---|---|
| Level-2 test 2022–23 (120356) | **0.80** | 75 | 0.50 | 0.80 |
| Snapshot week (1450) | **0.76** | 104 | 0.53 | 0.76 |
| OpenAQ segment (2611) | **0.77** | 95 | 0.51 | 0.77 |

**Key methodological finding:** naively blending interval endpoints with persistence
(`0.5·q + 0.5·current`) halves the width and destroys coverage (→ ~0.51). The deployed form is
therefore the **raw quantile interval widened to include the blended point forecast**
(`forecasting/blend.py:blend_interval(..., alpha=1.0, point=...)`), which preserves the
76–80% coverage. Quantile models saved as `models_forecast/forecast_model_h24_q{10,90}.joblib`;
full metrics (incl. pinball losses) in `models_forecast/quantile_evaluation.json`.

## App (`/forecast`)
- **Dataset mode, +24h only:** shows "80% prediction interval: X–Y AQI" under the blended point,
  with the measured coverage range (76–80%) read live from `quantile_evaluation.json`.
  Verified Delhi: point 365.7, interval **[365.7, 467.2]** (point at the lower edge because the
  blended forecast sits below the model's q10 — the widening guarantees containment).
  Other horizons/modes show no interval (quantile models exist only for shipped-regime +24h).
- **Export CSV:** the Export button re-runs the same POST and returns
  `forecast_{city}_{mode}_h{h}.csv`: last 168 observed hours + the blended forecast row
  (with interval columns when available). Verified: 170 lines, header + `forecast_blended` row.

## Tests
27 unit tests (`python -m unittest discover -s tests -v`), including `blend_interval`
(widening to point, crossed-quantile sorting/clipping, NaN fallback).

## Files
- `forecasting/quantile_evaluation.py`, `models_forecast/forecast_model_h24_q10.joblib`, `_q90.joblib`, `quantile_evaluation.json`
- `forecasting/blend.py` (`blend_interval`), `app.py` (interval + export branches), `templates/forecast.html`
- `notebooks/11_prediction_intervals.ipynb`
- `Dockerfile` unchanged (rebuilt/re-verified as `smart-air-pollution:level312`)
