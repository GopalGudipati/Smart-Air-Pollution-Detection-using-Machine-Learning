# Level 3.18 — Quantile intervals completed for all horizons + docs regenerated

## A. Quantile intervals for +1h and +168h (`forecasting/quantile_evaluation.py --horizons 1 168 [--extended]`)
Shipped-regime quantiles (trained ≤2022-08-07) evaluated on unseen segments, nominal 80%:

| Horizon | Level-2 test | Snapshot week | OpenAQ segment | Endpoint-blended (all segments) |
|---|---|---|---|---|
| +1h | 0.81 (width 30) | 0.76 (42) | 0.82 (37) | 0.53–0.58 |
| +168h | 0.73 (95) | 0.50 (187, n=10) | 0.71 (134) | 0.20–0.48 |

Extended quantiles (all measured origins) trained for +1h/+168h as well; segment coverages are
in-sample diagnostics (+168h widened 0.60 snapshot n=10 / 0.83 OpenAQ), labelled in the JSONs.
App: dataset-mode intervals now show at **all horizons** (1/24/72/168) preferring extended quantiles,
widened around the blended point, with the shipped-regime coverage range quoted in the note.
Verified in-app: Delhi +1h point 365.7 interval **[341.6, 369.1]**; +168h point 377.3 interval **[284.7, 432.0]**;
+24h [328.4, 439.1] and +72h [391.7, 474.1] unchanged from Level 3.17.

## B. Submission documents regenerated
`scripts/generate_submission_docs.py` narrative updated (levels range, interval coverage by horizon,
extended-quantile deployment, Docker tag) and re-run: `Air-DOC_UPDATED.docx`, `Final PPT_UPDATED.pptx`
(16 slides, Delhi +24h extended interval cited), `ABSTRACT_UPDATED.docx` refreshed from current artifacts
(docx 105 paragraphs/6 tables; unit-test count read dynamically = 31). Originals still preserved.

## C. Verification
- 31/31 unit tests pass; ruff clean (incl. generator script after format fix in Level 3.15)
- Flask checks: +1h/+168h intervals contain their blended points; +24h regression intact
- Docker rebuilt as `smart-air-pollution:level318` and verified in-container (+72h interval served)
- Release: tagged **v1.1.0** (push of this level) with GitHub release notes

## Files
- `models_forecast/forecast_model_h{1,168}_q{10,90}.joblib` (+ `_extended`), `quantile_evaluation_h{1,168}.json`, `quantile_evaluation_h{1,168}_extended.json`
- `forecasting/quantile_evaluation.py` (multi-horizon, `--extended`), `app.py` (all-horizon dataset intervals)
- Regenerated `DOCUMENTATION/Air-DOC_UPDATED.docx`, `PPT/Final PPT_UPDATED.pptx`, `ABSTRACT/ABSTRACT_UPDATED.docx`
