# Level 3.71 — OpenAQ latest-table stale-while-revalidate

## Problem
Every 30 min the OpenAQ latest-table caches (process + disk) expire together,
and the first /live after expiry paid the full paced refetch in-request:
locations pages + up to 12 per-location fetches at the client's global
1.1s slot spacing ≈ 13s+ floor (measured 27.2s pre-cap at 3.64), dangerously
close to proxy timeouts for that unlucky first visitor.

## Change (`forecasting/openaq.py`)
- `fetch_city_latest_table` refactored: the network body moved to
  `_fetch_latest_table_network(city, max_locations, fresh_hours, cache_path)`;
  disk reading factored into `_read_disk_rows`.
- **SWR window**: disk rows aged past the 30-min TTL but younger than 4×TTL
  (2h) are served immediately; a single-flight background thread
  (`_REFRESHING` set + lock, daemon) refetches, rewrites the disk cache
  **atomically** (tmp file + `replace`), and pops the route's process-cache
  entry (`openaq_latest:{city}`) so the next request re-reads fresh disk.
  Background errors are swallowed — refresh can never break a request.
- Older than 2h / absent / corrupt caches, and `force=True`, still fetch
  synchronously exactly as before.
- `LEVEL_VERSION` → **3.71**.

## Verification
- **Tests**: new `test_stale_disk_cache_served_and_refreshed_in_background`
  (40-min-old disk rows returned immediately; background thread refetches
  and rewrites disk with fresh rows; `_REFRESHING` cleaned up); the existing
  2h-expired test still pins the synchronous path. **104 tests pass**, ruff clean.
- **Live measurement (local server)**: disk cache aged 78 min (inside SWR
  window) → first /live after process start: **4.6s** total cold (parallel
  stages; OpenAQ stale served instantly). Background thread rewrote the disk
  cache ~10s later (mtime 21:22:42 → 22:41:07); next /live: **0.036s**.
- **Browser QA**: /live renders fully (stats, clustered dark-basemap map with
  8 pins + 1 pair badge at the wider fit-zoom, OpenAQ card), zero errors.
- Docs regenerated to 3.71 (104-test dynamic count).

## Files
- `forecasting/openaq.py` (SWR refactor), `app.py` (level bump/docstring)
- `tests/test_openaq.py`, `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL371.md`, `README.md` row
