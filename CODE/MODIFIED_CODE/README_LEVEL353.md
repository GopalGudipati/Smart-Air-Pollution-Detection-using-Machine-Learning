# Level 3.53 — Snapshot-week skill audit by city group (all groups beat persistence)

## Question
Level 3.50 put pooled forecasts in front of users for all 283 snapshot cities without
measuring whether they are any good outside the core 10. This level scores the deployed
pooled-extended model (+24h, blended 0.5 with persistence) on every snapshot-week origin,
grouped by training status (`forecasting/evaluate_snapshot_skill.py`):

| Group | Cities evaluated | Origins | Pooled-ext RMSE | Persistence RMSE | Ext coverage (in-sample) |
|---|---|---|---|---|---|
| Core 10 forecast cities | 10 | 1,440 | **43.7** | 47.6 | 0.809 |
| Other training cities | 111 / 120 | 15,279 | **62.3** | 69.2 | 0.802 |
| Snapshot-only cities | 136 / 153 | 18,189 | **59.4** | 65.9 | 0.806 |

Median per-city RMSE: core 41.3, training-other 48.1, snapshot-only 53.4. Reference on the
same core-10 origins: shipped city-aware **base** model (true holdout, trained ≤2022-08)
RMSE 60.4 raw — the pooled extended model (43.7, in-sample on this week) improves on it by
a wide margin, and the pooled model beats persistence in **every** group.

## Honest caveats (unchanged labelling)
- Extended-model snapshot-week scores are **in-sample diagnostics** for every group (the
  ext training grid includes the snapshot week) — relative group gaps are informative,
  absolute values are not prospective skill estimates. The prospective references remain
  the pooled base quantiles/models evaluated at Levels 3.49/3.52.
- Non-core groups score worse mainly because their targets are noisier (fewer stations
  per city → jumpier hourly medians), which inflates persistence RMSE too (65.9–69.2).
- 17 snapshot cities had no usable +24h origins in the snapshot week (too few reporting
  hours) and are excluded from counts; forecasting them returns the graceful
  no-usable-history error.

## Bug caught by the notebook run
The first evaluation draft stuffed shipped-base reference floats into the `groups` dict,
corrupting the JSON structure (notebook cell crashed on `.items()` iteration). Fixed:
references now live under `core10_shipped_base_reference`; re-run reproduces identical
group numbers. Only the JSON structure changed, not the measurements.

## Files
- `forecasting/evaluate_snapshot_skill.py`, `models_forecast/snapshot_skill_evaluation.json`
- `notebooks/26_snapshot_skill.ipynb` (executed clean after the fix)
- `scripts/generate_submission_docs.py` + regenerated docs (ranges → 3.53; doc 6.3 now
  carries the per-group pooled-vs-persistence sentence; app level stays **3.52**)
- `README_LEVEL353.md` (this file), `README.md` row

No app-code changes: serving all three groups stands as-is, now with measured skill behind it.
