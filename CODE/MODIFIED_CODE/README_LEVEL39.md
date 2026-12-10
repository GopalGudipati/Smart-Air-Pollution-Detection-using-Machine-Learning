# Level 3.9 — Blended forecasts (ML + persistence), robust across regimes

## Why
Future-segment holdouts (Levels 3.6–3.8) showed the ML model beats persistence on the
2022–23 test segment but **loses to persistence at ≥+24h on both future segments**
(snapshot week and pooled OpenAQ). A convex blend `α·ML + (1−α)·persistence`
(persistence = current AQI) is the classic robust compromise — this level evaluates it honestly.

## Protocol
- **α tuned only on the past:** argmin RMSE on the Level-2 test segment (origins ≥2022-08-07,
  ≤2023-12-31; models never trained there) → **α = 0.9 at every horizon**.
- That frozen α is then evaluated on the two future segments (snapshot week, OpenAQ 10-city).
- Per-segment oracle α reported as an upper-bound diagnostic only.

## Results (RMSE; α=0 persistence, α=1 model)

| Horizon | Segment (n) | α=0 | **α=0.5** | α=0.9 (past-tuned) | α=1 |
|---|---|---|---|---|---|
| +1h | Level-2 test (120849) | 19.6 | 17.7 | 17.1 | 17.1 |
| +1h | Snapshot (1680) | 22.2 | **21.6** | 22.5 | 22.9 |
| +1h | OpenAQ (2988) | 23.4 | 21.7 | **21.2** | 21.2 |
| +24h | Level-2 test (120356) | 43.5 | 39.1 | **38.1** | 38.2 |
| +24h | Snapshot (1450) | **47.7** | 48.3 | 57.4 | 60.5 |
| +24h | OpenAQ (2611) | 52.2 | **48.4** | 51.5 | 53.1 |
| +72h | Level-2 test (119766) | 57.0 | 48.4 | **46.0** | 46.2 |
| +72h | Snapshot (970) | **63.0** | 64.4 | 81.4 | 87.0 |
| +72h | OpenAQ (2174) | 68.3 | **63.6** | 70.3 | 73.2 |
| +168h | Level-2 test (118719) | 63.5 | 53.0 | **49.9** | 50.0 |
| +168h | Snapshot (10) | **59.1** | 80.5 | 106.0 | 113.0 |
| +168h | OpenAQ (1412) | **67.2** | **67.2** | 77.6 | 81.3 |

**Finding:** past-tuned α=0.9 does not transfer (snapshot +24h: 57.4 vs persistence 47.7).
The **equal blend α=0.5** is near-best on every segment/horizon (costs ≤3 RMSE vs the model
on the 2022–23 segment; beats *both* components on OpenAQ +24h/+72h; ≈persistence on the
snapshot week) — except +168h snapshot n=10, where every method is unreliable.
Oracle future αs are 0.2–0.5 (except +1h OpenAQ 0.9), consistent with α≈0.5 robustness.
Caveat: α=0.5 as deployment default is a *retrospective* choice across these three segments;
the prospective test is the next future segment (run `forecasting/ingest_openaq.py` weekly,
then re-evaluate this script's frozen α=0.5 on it).

## App wiring
`/forecast` wraps whichever base model it resolves (shipped / extended / OpenAQ-frame shipped)
in `forecasting.blend.BlendedForecaster(alpha=0.5)` at runtime — no extra model files.
Verified values now served: dataset Delhi +24h **365.7 Very Poor** (model 362.3, persistence 369);
snapshot Delhi +24h **404.4 Severe** (extended 379.7, persistence 429); snapshot Mumbai +24h
**104.8 Moderate**; snapshot Delhi +1h **428.5 Severe**. The page prints the blend note with every result.

## Reproduce
```powershell
python -m forecasting.blend_evaluation   # writes models_forecast/blend_evaluation.json
python -m unittest discover -s tests -v  # 19 tests incl. blend wrapper (tests/test_blend.py)
```
Docker image rebuilt and re-verified with the blend (in-container dataset forecast above).

## Files
- `forecasting/blend_evaluation.py`, `models_forecast/blend_evaluation.json`
- `forecasting/blend.py` (`BlendedForecaster`), `tests/test_blend.py`
- `app.py` `/forecast` blend wiring, `templates/forecast.html` blend note
- `notebooks/08_blended_forecasts.ipynb`
