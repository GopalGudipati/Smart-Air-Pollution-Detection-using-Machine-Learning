# Level 3.11 — Multi-city forecasts, personalised advisories, α confirmation

## A. Worst-case α confirmation (`forecasting/blend_alpha_analysis.py`)
From `blend_evaluation.json` (no refitting): for each horizon, α's worst ratio across the
three segments (RMSE(α) / best component's RMSE in that segment):

| Horizon | α=0.5 worst | Best α (worst-case) | α=0.9 worst |
|---|---|---|---|
| +1h | 1.034 | 0.8 → 1.003 | 1.017 |
| +24h | **1.022 (optimal)** | 0.5 → 1.022 | 1.204 |
| +72h | **1.048 (optimal)** | 0.5 → 1.048 | 1.292 |
| +168h | 1.362 | 0.2 → 1.172 | 1.794 |

α=0.5 is worst-case optimal at +24h/+72h, within 3% at +1h, and deviates only at +168h —
where the snapshot segment has n=10 origins, too fragile to tune on. **Decision: keep the
universal α=0.5** (no app change). Artifact: `models_forecast/blend_alpha_analysis.json`.

## B. Multi-city forecast table (`/forecast`, dataset/snapshot modes)
Ranked blended forecasts for all 10 cities at the selected horizon
(`forecasting/multi_city.py:predict_all_cities`, sorted by predicted AQI desc).
Live/OpenAQ/CAMS modes stay single-city (per-city API fetches would multiply paced calls).
Verified (dataset Delhi +24h request): **Delhi 369.0 → 365.7 Very Poor** · Patna 171.5 → 216.3 ·
Kolkata 187.0 → 202.1 · … (all 10 cities ranked, snapshot mode likewise with extended models).

## C. Personalised health advisories
`/forecast` gained a **Health profile** selector (General / Asthma / Heart condition / Elderly /
Children). `aqi.advisory_for(category, group)` prepends a group-specific note to the CPCB-style
category advisory — addressing the original abstract's "lack of personalization" complaint.
E.g. Severe + Asthma → "Asthma: keep your reliever inhaler handy… Avoid outdoor exertion…".
All 5 groups × 6 categories covered by unit tests.

## D. Verification
- **24 unit tests pass** (`python -m unittest discover -s tests -v`): +5 new (multi-city ranking,
  advisory coverage/prefixes, chart tests were Level 3.10)
- Flask checks: dataset mode (table ranked desc, asthma text, chart+365.7), snapshot mode
  (elderly text, table, 404.4) — all pass
- Docker rebuilt as `smart-air-pollution:level311` and verified in-container
  (multi-city table, asthma advisory, blended 365.7 all served)

## Files
- `forecasting/multi_city.py`, `forecasting/blend_alpha_analysis.py` (+ `models_forecast/blend_alpha_analysis.json`)
- `aqi.py` (`SENSITIVE_GROUPS`, `advisory_for`), `app.py` + `templates/forecast.html` (group select, cities table)
- `tests/test_multi_city.py`, `notebooks/10_multicity_and_advisories.ipynb`
