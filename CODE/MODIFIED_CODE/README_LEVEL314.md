# Level 3.14 — Completed evaluation matrix (Level-1 future holdout + +72h intervals)

## A. Level-1 classifier on future measured days (`forecasting/level1_future_evaluation.py`)
The shipped Level-1 model (daily CPCB 2015–2019, time split at 2019-11-07) applied unchanged to
**city-day medians from the Jan-2026 CPCB snapshot week** (80 city-days, 10 cities — a genuine
future holdout in a different season/regime):

- **Accuracy 0.775** (majority baseline 0.613), **F1 (macro) 0.476**
- Per-city accuracy: Bengaluru/Chennai/Hyderabad/Mumbai 1.00 · Ahmedabad/Delhi/Kolkata/Lucknow 0.75 · Pune 0.50 · Patna 0.25
- Per-class F1: Satisfactory 1.00 · Moderate 0.82 · Very Poor 0.63 · Poor 0.40 · Severe 0.00 (support=2) · Good — (support=0)
- Category mix that week: Moderate 49, Satisfactory 17, Poor 6, Very Poor 6, Severe 2, Good 0

Interpretation: the 2015–19 classifier generalizes respectably to 2026 city-days, with the
expected degradation on rare/extreme classes and Patna. No retrain was done (80 rows would be
noise against 29,531 training rows) — when more snapshot/OpenAQ weeks accumulate, append their
city-days and retrain `train.py` on the extended daily table; the helper
`forecasting/live_forecast.py:snapshot_daily_city_pollutants` produces exactly that schema.
Full artifact: `models/level1_future_evaluation.json`. **App unchanged** (still serves the shipped model).

## B. Quantile intervals extended to +72h (`forecasting/quantile_evaluation.py --horizons 24 72`)
Same protocol as Level 3.12 (trained ≤2022-08-07; evaluated on unseen segments):

| Horizon | Segment | Raw coverage | Mean width | Endpoint-blended coverage | Widened coverage |
|---|---|---|---|---|---|
| +72h | Level-2 test (119766) | 0.77 | 91 | 0.46 | 0.77 |
| +72h | Snapshot week (970) | 0.69 | 143 | 0.51 | 0.69 |
| +72h | OpenAQ segment (2174) | 0.74 | 130 | 0.45 | 0.74 |

Coverage decays with horizon and regime (69–77% at +72h vs 76–80% at +24h) — the app prints the
measured range from `quantile_evaluation_h72.json` next to the interval. Endpoint blending again
collapses coverage (0.45–0.51), reconfirming raw quantiles widened to the blended point.
Models: `forecast_model_h72_q{10,90}.joblib`. **App:** dataset mode now shows intervals at
**+24h and +72h** (verified Delhi +72h: point 400.0, interval **[400.0, 489.9]**; +24h unchanged [365.7, 467.2]).

## C. CSV export unchanged; Docker re-verified as `smart-air-pollution:level314`
In-container dataset +72h interval and +24h regression (365.7) verified.

## Files
- `forecasting/level1_future_evaluation.py`, `models/level1_future_evaluation.json`, `forecasting/live_forecast.py` (`snapshot_daily_city_pollutants`)
- `forecasting/quantile_evaluation.py` (multi-horizon), `models_forecast/forecast_model_h72_q{10,90}.joblib`, `quantile_evaluation_h72.json`
- `app.py` (interval horizons 24/72), `tests/test_aqi_features.py` (+snapshot-daily test; suite now **28 tests**)
- `notebooks/12_completed_evaluation_matrix.ipynb`
