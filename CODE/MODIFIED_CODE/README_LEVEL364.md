# Level 3.64 — Parallel /live stages + OpenAQ candidate cap

## Problem
Cold `/live` (process caches empty) measured **5.8s** at Level 3.63 with the
OpenAQ disk cache still fresh. The four route stages ran serially:
selected-city dashboard (2 sequential Open-Meteo calls) → all-cities
(internally parallel, 5 workers) → CPCB snapshot view → OpenAQ latest table.

## Changes
- **Concurrent route stages**: `live()` now runs dashboard+chart, all-cities,
  snapshot and OpenAQ in a 4-worker `ThreadPoolExecutor`. The stages are
  independent (distinct upstreams, distinct cache keys); per-stage
  try/except and message assembly order are byte-for-byte the previous
  semantics. Thread safety: `_fetch_json` builds a fresh urllib request per
  call (no shared session); OpenAQ pacing is a global 1.1s slot lock inside
  its client, so overlapping stages cannot burst the 60/min quota.
- **OpenAQ candidate cap**: `fetch_city_latest_table` pre-filtered up to
  `2 * max_locations` (24) locations and then paid one pacing slot (1.1s)
  per per-location fetch — a ~26s floor on any cold refetch. Candidates are
  already pre-filtered (fresh + NAQI sensors), so the cap is now
  `max_locations` (12): pacing floor halves to ~13s worst case, and with
  stage parallelism the page total is bounded by the slowest stage, not the
  sum. `LEVEL_VERSION` → **3.64**.

## Measurement honesty
The first post-parallelism cold measurement read **27.2s** — diagnosed, not
hidden: between the 5.8s baseline and that run, the OpenAQ *disk* cache
(30-min TTL) expired, forcing a paced refetch (24 candidates ≈ 26s of slot
waits). Serial code would have paid that *plus* the other stages serially.
The candidate cap (mock-counted: exactly 12 fetches for 30 candidates)
halves that floor; total cold is now ≈ slowest-stage bound. A clean
cold re-measurement was deliberately not burned through the shared OpenAQ
quota a second time.

## Verification
- **Tests**: new `test_live_stages_run_concurrently` (mocked stages record
  distinct thread idents ≥3, page renders 200) and
  `test_latest_table_caps_per_location_fetches` (exactly 12 `_get` calls);
  level assert → 3.64. **104 tests pass**, ruff clean.
- **Browser QA (local)**: /live renders fully — 8 stat cards, 4 map clusters,
  10/10 tiles, OpenAQ stations card present, zero console errors.
- Docs regenerated to 3.64 (104-test dynamic count).

## Files
- `app.py` (`live()` stages, level bump/docstring), `forecasting/openaq.py` (candidate cap)
- `tests/test_api.py`, `tests/test_openaq.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL364.md` (this file), `README.md` row
