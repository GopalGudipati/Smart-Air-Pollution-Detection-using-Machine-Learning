# Level 3.83 — Ranked forecast table cached per (mode, horizon)

## Measurement
Dataset-mode POST /forecast measured (local server, browser fetch timing):
cold **3,904ms**, warm same-city **2,070ms**, warm other-city **2,041ms**.
The warm cost is the ranked all-cities table: `predict_all_cities` rebuilt
130 training-city feature frames + predictions on *every* POST, although
its inputs (per-city tail frames + the horizon model file) are immutable
within a process lifetime.

## Change
- The ranked table is cached in `_FORECAST_CACHE` under
  `cities_table:{mode}:h{horizon}` (dataset and snapshot modes), computed
  once per (mode, horizon) per process and reused for every city/group.
  Failures still degrade to `cities_table=None` and are not cached.
  Bounded growth: ≤ 2 modes × 4 horizons entries.
- Home hero lookup form now preselects **Delhi** (was the first alphabetical
  city, Agartala), matching the lookup page default.
- `LEVEL_VERSION` → **3.83**.

## Verification
- **Tests**: new `test_ranked_table_cached_per_mode_horizon` — mocked
  `predict_all_cities` call count is exactly [24, 72] across three POSTs
  (same-horizon hit + new-horizon miss); home test asserts
  `value="Delhi" selected`. **116 tests pass**, ruff clean.
- **Live timings (local, after change)**: dataset cold **1,907ms**
  (model + tails + table computed once), warm same-city **32ms**,
  warm other-city **32ms** (was ~2,070ms) — ~65× faster warm.
  Home select shows Delhi preselected. Zero console errors.
- Docs regenerated to 3.83 (116-test dynamic count).

## Files
- `app.py` (table cache, home preselect, level bump/docstring)
- `templates/index.html` (selected option), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL383.md`, `README.md` row
