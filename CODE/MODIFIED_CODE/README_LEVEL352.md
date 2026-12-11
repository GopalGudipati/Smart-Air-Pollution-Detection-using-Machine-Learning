# Level 3.52 — Pooled quantile calibration measured honestly

## Gap
Since Level 3.50 the served intervals come from pooled quantiles, but the app/docs still
quoted city-aware-era coverage (76–80% shipped-regime). The pooled quantiles' own coverage
had never been measured.

## What was done (`forecasting/quantile_pooled_evaluation.py`)
Trained pooled **base** quantiles (q10/q90 × 4 horizons, fit only on the pooled
time-split train part) and measured app-identical interval coverage
(`blend_interval(alpha=1.0)` widened to the blended point) on:
- pooled time-split holdout (130 cities) and the original-10 subset,
- snapshot-week origins for the 10 forecast cities (prospective for base models),
- deployed extended quantiles on snapshot origins (in-sample diagnostic).

Base quantiles are saved to the canonical base names (city-aware originals were already
backed up at Level 3.50; the script refuses to run without those backups present).
Results in `models_forecast/quantile_pooled_evaluation.json`:

| Horizon | Pooled test | Core-10 test | Snapshot prospective (base) | Snapshot ext (in-sample) |
|---|---|---|---|---|
| +1h | 0.805 | 0.809 | 0.780 | 0.783 |
| +24h | 0.795 | 0.807 | 0.806 | 0.810 |
| +72h | 0.789 | 0.798 | 0.842 | 0.839 |
| +168h | 0.780 | 0.781 | 0.900 | 0.900 |

Nominal is 0.80: pooled holdout coverage is 78–81% by horizon (honest, near-nominal);
snapshot-week prospective coverage is 78–90% (conservative at +168h, small origin count).
The extended quantiles actually served track the base reference closely on the snapshot
week, with the in-sample caveat stated in the app note.

## App/docs updates
- Interval notes now quote pooled coverage (`quantile_pooled_evaluation.json` preferred,
  legacy `quantile_evaluation.json` fallback): e.g. Delhi dataset +24h reads
  "pooled base quantiles measured 80% coverage on the pooled time-split holdout
  (snapshot-week prospective coverage 81%; README_LEVEL352)".
- Snapshot/OpenAQ caveats reworded to the pooled references (ext quantiles in-sample on
  their training segments; quoted coverage is the pooled base prospective reference).
- `LEVEL_VERSION` → **3.52**; docs regenerated (Delhi pooled interval numbers:
  +24h 368.7 [284.6, 430.1], +72h 377.6 [314.5, 480.3]; limitations/coverage texts updated).

## Verification
- Local API: dataset note shows pooled 80%/81% coverage at +24h; snapshot note prefixes
  correctly with the in-sample caveat. Notebook `25_pooled_quantiles.ipynb` executed.
- 91 tests pass (interval-mock tests cover both note branches' fallback paths); ruff clean.
- Production retest after deploy: healthz 3.52 + dataset note quoted live (session summary).

## Files
- `forecasting/quantile_pooled_evaluation.py`, `models_forecast/quantile_pooled_evaluation.json`
- `models_forecast/forecast_model_h*_q{10,90}.joblib` (pooled base quantiles, canonical names)
- `app.py` (pooled coverage preference + level bump), `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `notebooks/25_pooled_quantiles.ipynb`
- `README_LEVEL352.md` (this file), `README.md` row
