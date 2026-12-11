# Level 3.90 — Global IDW lookup capped at 4 nearest locations

## Rationale
The worldwide OpenAQ path (3.85) inherited the India median path's
8-location sensor sweep. Under inverse-distance-squared weighting that is
wasteful: a station at 10× the nearest distance carries 1/100 the weight,
so far locations barely move the result — yet every sensor fetch pays the
client's global 1.1s pacing slot (worst case ~44s for 8 locations × ~5
sensors). The global path now fetches only the **4 nearest locations**
(`_openaq_day_frames(..., max_locations=4)`), halving worst-case paced
latency to ~22s with negligible accuracy change under IDW. The India
median path keeps its 8-location default unchanged.

## Verification
- **Tests**: new `test_global_openaq_caps_locations_for_idw` — 8 candidate
  locations (mocked fetcher) produce exactly 4 sensor `_get` calls,
  `stations_reporting == 4`, `nearest_m == 500`. **129 tests pass**, ruff clean.
- **Ops status at ship time**: the shared OpenAQ key still returns HTTP 401
  (probed once, India + worldwide shapes identical), so the measured global
  path remains unit-proven with the CAMS fallback live-proven (3.85/3.87);
  it will exercise live automatically once the key's quota resets or the
  key is refreshed — no code change needed.
- Docs regenerated to 3.90 (129-test dynamic count).

## Files
- `forecasting/lookup.py` (max_locations param + global cap), `app.py` (level bump/docstring)
- `tests/test_lookup.py`, `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL390.md`, `README.md` row
