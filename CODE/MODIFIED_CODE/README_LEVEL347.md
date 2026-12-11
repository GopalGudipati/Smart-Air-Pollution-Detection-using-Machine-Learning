# Level 3.47 — Lookup for every snapshot city (283 cities)

## What "every city" can honestly mean today
Capabilities are data-bound, and this level extends each to its real coverage:
- **Lookup: 10 → 283 cities.** The committed CPCB snapshot parquet already contained
  283 cities / 543 stations, but lookup rejected everything outside the 10 coordinate
  cities. Now any snapshot city works for dates inside the snapshot week
  (2025-12-25..2026-01-01, measured station medians — the same computation as Delhi).
  Outside that week, snapshot-only cities get a clear error naming the covered week;
  OpenAQ/CAMS fallbacks and weather remain coordinate-cities-only (they need lat/lon).
- **Forecasting: stays 10 cities.** The horizon models were trained on those cities'
  measured history; there is no honest forecast for other cities from this training data.
- **ML label suppression:** for cities outside the Level-1 model's 26 training cities,
  `ml_category` is now `null` (their City one-hot would be all-zero — e.g. Agartala
  measured Good/47 while the raw model said Severe). Measured NAQI is always reported.

## Implementation
- `forecasting/cities.py`: generated `SNAPSHOT_CITIES` (283, stripped+sorted from the
  parquet) + `LOOKUP_CITIES` (union with forecast cities).
- `forecasting/lookup.py`: city validation accepts coordinate OR snapshot cities
  (stripped matching); fallbacks gated on coordinates; snapshot-only miss outside the
  week raises a specific LookupError; `_training_cities()` (from `models/metrics.json`)
  gates `_level1_predict` (inside its try, so any failure still degrades to None).
- `app.py`: `/` and `/lookup` dropdowns + the 404 page now list `LOOKUP_CITIES`
  (lookup() no longer resets snapshot cities to Delhi); `/api/v1/cities` gains
  `snapshot_cities` + `lookup_cities` (existing fields unchanged); level → 3.47.

## Verification
- Local (real parquet): Agartala 2025-12-28 → measured **Good 47** (PM10 dominant),
  `ml_category: null`, `weather: null`; Delhi 2026-01-01 unchanged (428 Severe, ML Very Poor);
  Agartala 2026-06-01 → 404 with the snapshot-week guidance; Atlantis → 400.
- Tests: +2 lookup tests (snapshot-only city in/out of week, fallbacks provably uncalled)
  + API city-field asserts — **81 total pass** (incl. a mid-implementation NameError caught
  by the suite and fixed); ruff clean. Unknown-city 400 preserved under CI light deps
  (snapshot discovery fails soft to an empty set without pyarrow).
- Notebook `22_lookup_all_cities.ipynb` executed; docs regenerated to 3.47 (283-city scope
  in doc/PPT texts; healthz app level = 3.47).
- Production retest after deploy: Agartala lookup + homepage dropdown + healthz 3.47
  (outcome in the session summary for this commit).

## Files
- `forecasting/cities.py`, `forecasting/lookup.py`, `app.py`
- `tests/test_lookup.py`, `tests/test_api.py`, `notebooks/22_lookup_all_cities.ipynb`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL347.md`, `README.md` row
