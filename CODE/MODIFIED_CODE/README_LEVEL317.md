# Level 3.17 — Accumulation completed: weekly archives, extended retrains, extended quantiles

## A. Cumulative OpenAQ accumulation (loader + weekly script)
- `forecasting/retrain_extended.py:load_extended_grid` now also loads `data/archive/hourly_openaq_*.csv.gz`
  (precedence on overlapping timestamps: historical CPCB → snapshot week → current OpenAQ → archives,
  current file wins revisions). Unit-tested (`tests/test_accumulation.py`).
- This cycle: previous segment archived hash-identical to `data/archive/hourly_openaq_2026-W50.csv.gz`
  (3,351 rows), then a fresh full 10-city ingestion (3,347 rows, 2026-11-26 19:00 … 2026-12-10 18:00 IST;
  per-city AQI missing 0–14.7%, log in `data/openaq_ingest_log.json`).
- `scripts/weekly_update.ps1` now archives the previous segment by ISO week before ingesting,
  so weekly runs accumulate instead of overwrite (AST-validated).

## B. Extended retrains on the accumulated grid (837,600 city-hours)
All horizons retrained (558,915 / 552,966 / 549,737 / 545,402 origins for +1/+24/+72/+168h).
Snapshot-week holdouts for shipped models unchanged (60.5 vs 47.7 @+24h etc.); refreshed OpenAQ
window holdouts: shipped vs persistence RMSE +1h 21.3/23.4 · +24h 53.1/52.3 · +72h 73.1/68.3 · +168h 81.0/67.3.
Snapshot-mode app values now: Delhi +24h **409.0 Severe**, Mumbai **105.5 Moderate**, Delhi +1h **428.0 Severe**
(dataset mode unchanged: 365.7 Very Poor). Frozen α=0.5 blend re-evaluated on the refreshed window:
still beats both components at +24h (48.4 vs 52.3/53.1) and +72h (63.6 vs 68.3/73.1).
Caveat: the refreshed OpenAQ window overlaps the previous one by ~98% (shifted by hours + revisions),
so this is a refresh check, not yet a fully independent prospective segment — that arrives with next week's archive.

## C. Extended quantiles (deployment intervals)
`forecasting/quantile_evaluation.py --extended` trains q10/q90 for +24h/+72h on **all** measured origins
(`forecast_model_h{h}_q*_extended.joblib`). Their segment coverages are in-sample diagnostics
(+24h raw 0.79–0.82; +72h 0.78–0.81), explicitly labelled as such in the JSON (`note` field).
The app now preferentially uses extended quantiles in dataset mode and prints an honest note
distinguishing them from the shipped-regime quantiles' measured future coverage (76–80% @24h, 69–77% @72h).
Verified in-app and in Docker (`level317`): Delhi +24h interval **[328.4, 439.1]**, +72h **[391.7, 474.1]**.

## D. Level-1 extended candidate
`forecasting/level1_extended_retrain.py` trains the Level-1 CatBoost pipeline on 29,531 historical
daily rows + 80 snapshot city-days → `models/model_extended.joblib` (candidate only, **app still serves
the shipped model**). Snapshot fit: candidate 0.912 in-sample vs shipped 0.775 future-holdout —
the gap is the in-sample effect, not evidence of superiority; switch only after a newer segment
validates the candidate prospectively. Artifact: `models/level1_extended_evaluation.json`.

## Verification
31/31 unit tests pass; ruff clean; app checks (snapshot/dataset/interval/CSV paths) pass;
Docker `level317` rebuilt and verified in-container (extended interval + note served).
Notebook: `notebooks/13_accumulation_cycle.ipynb` (executed cleanly).
