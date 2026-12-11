# Level 3.82 — Snapshot-frame weather overlap + OpenAQ timeout bound

## Measured first
Local timings: `load_snapshot` cold 0.33s; per-city snapshot aggregation
(Delhi 0.94s, Mumbai 0.64s); ERA5 weather fetch for the snapshot week
0.72s. Aggregation and weather were serial, so a cold snapshot-mode
forecast paid both back-to-back per city.

## Changes
- **`build_snapshot_frame` overlap**: for coordinate cities the ERA5 fetch
  is submitted to a 1-thread pool *before* aggregation, using min/max dates
  from a cheap raw-slice (`snapshot_df.loc[City == city, "Timestamp"]` —
  same date range as the aggregated hourly frame), then collected after
  aggregation. Semantics preserved: aggregation errors still surface first,
  the empty-city early return never waits (`shutdown(wait=False)`), and
  non-coordinate cities keep using the snapshot's own meteorology.
  Saves roughly the smaller of (aggregation, weather) ≈ 0.6–0.7s per cold
  snapshot forecast (frames are process-cached per city afterwards).
- **OpenAQ client timeout 90s → 30s** in `_get` (4 attempts with backoff:
  worst-case bound drops ~420s → ~180s; healthy hourly payloads are ≪30s).
- `LEVEL_VERSION` → **3.82**.

## Verification
- **Tests**: new `TestSnapshotFrameOverlap` (weather on a distinct thread
  with correct min/max date range from the raw slice; merged frame carries
  weather + completed hourly grid); timeout guard test extended for
  OpenAQ's 30s. **115 tests pass**, ruff clean.
- **Live check (local server)**: snapshot-mode forecasts — Delhi cold
  (first model/parquet loads) 200 in 7.5s with interval; Mumbai (new city
  frame, warm model) 200 in **190ms**; zero console errors.
- Docs regenerated to 3.82 (115-test dynamic count).

## Files
- `forecasting/live_forecast.py` (overlap), `forecasting/openaq.py` (timeout)
- `app.py` (level bump/docstring), `tests/test_live_fetch.py`, `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL382.md`, `README.md` row
