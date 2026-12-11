# Level 3.28 — Prospective Level-1 validation: candidate rejected, shipped model kept

## Question
Should `models/model_extended.joblib` (Level-3.17 candidate: 2015-19 daily + Jan-2026 CPCB
snapshot week) replace the shipped `models/model.joblib`? Its headline snapshot accuracy
(0.9125) is **in-sample** — those 80 rows joined its training set — while the shipped model's
0.775 on the same week is a true future holdout. The candidate's own evaluation note required
prospective validation on a newer segment before any switch. This level runs exactly that.

## Segment & method (`forecasting/level1_prospective_evaluation.py`)
- **Segment**: `data/station_hourly_Delhi.csv.gz` — OpenAQ per-location hourly pollutants,
  Delhi, 2026-11-26→12-10, 30 locations. (The aggregated OpenAQ segment stores only AQI+weather,
  and the CPCB snapshot was re-probed upstream on 2026-12-11: still the Dec-25→Jan-1 week the
  candidate trained on — neither is a usable prospective segment for the classifier.)
- **Rows**: station-day medians with ≥6 PM2.5 hours → **390 rows**, NAQI labels via
  `aqi.compute_aqi` (CO unit guard: file stores mg/m³; µg/m³ files auto-converted).
- **Features**: Level-1 `FEATURES`; unmeasured NO/NOx/NH3/Benzene/Toluene/Xylene are NaN →
  each pipeline median-imputes (identical inputs for both models).
- **Pre-registered rule** (fixed in the script docstring before running): deploy only if the
  candidate beats shipped on prospective accuracy **and** macro-F1 by ≥0.02.

## Result (n=390; majority baseline 0.518 — Very Poor is 202/390)
| Model | Accuracy | F1 (macro) |
|---|---|---|
| Shipped (`model.joblib`) | **0.464** | **0.371** |
| Extended candidate | 0.356 | 0.314 |

Agreement between models 0.841. **Verdict: `keep_shipped_model`** — the candidate is worse on
both pre-registered metrics, so it is **not deployed**; app code and served model are unchanged.
On the full-feature API smoke row both models agree anyway (Very Poor, conf 0.959 vs 0.950).

## Interpretation (honest caveats)
- Both models score below the majority baseline here. Absolute scores are depressed by (a) half
  the features being imputed constants vs complete form/API inputs in production, and (b) winter
  Delhi regime shift from the 2015-19 training distribution. The *comparison* remains valid:
  identical inputs, both models prospective on this segment.
- The candidate's in-sample snapshot fit (0.9125) did not transfer — adding one winter week
  (80 rows) to 29,531 historical rows changed the model mostly toward that week's regime.
- Effective sample size < 390 (station-days within a date are correlated); Delhi only.

## Revisit triggers
Re-run `python -m forecasting.level1_prospective_evaluation` when either exists: a new upstream
CPCB snapshot week (unseen by both models), or a multi-city pollutant-complete prospective
segment (e.g. a pollutant-level OpenAQ ingest). The ≥0.02 both-metrics rule still applies.

## Files
- `forecasting/level1_prospective_evaluation.py` (new), `models/level1_prospective_evaluation.json` (results + verdict)
- `tests/test_level1_prospective.py` (new: station-day construction, PM2.5-hours filter, CO µg→mg guard, scoring)
- `notebooks/17_level1_prospective.ipynb`, `README_LEVEL328.md` (this file), `README.md` (3.28 row)

App unchanged (`LEVEL_VERSION` stays 3.25). Side probes this level: upstream CPCB snapshot
unchanged (2025-12-25→2026-01-01, 543 stations); GitHub Actions status could not be re-verified
anonymously (API 404 without auth; local lint+tests are the gate used here).
