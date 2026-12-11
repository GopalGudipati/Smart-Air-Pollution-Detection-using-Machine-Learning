# Level 3.81 — Bounded upstream timeouts + forced-colors support

## Problem
Request-path Open-Meteo calls carried generous timeouts (60s default in
`_fetch_json`, 90s in the live-frame history fetcher, 120s in
`fetch_weather_city`) — each multiplied by up to 3 attempts. A single hung
upstream could stall the one-worker server for minutes, well past the
Render proxy timeout that produced HTML 502s at Level 3.40, instead of
degrading to the app's graceful error messages.

## Changes
- `fetch_city_live` pair: explicit **15s** per attempt
  (worst case ≈ 3×15s + ≤3s waits ≈ 48s, only when upstream is truly hung;
  healthy calls complete in ~0.5–2s).
- `_fetch_openmeteo_hourly` (live-frame CAMS/weather histories): 90s → **20s**.
- `fetch_weather_city` (ERA5 archive; snapshot-frame + lookup weather):
  120s → **15s** (week-scale payloads are small; retries unchanged).
- OpenAQ's client timeout (90s) deliberately unchanged: it has its own
  pacing/retry design and its heaviest path is now SWR-buffered (3.71).
- **Forced colors**: `@media (forced-colors: active)` block giving cards,
  buttons, chips, tables and the AQI meter real CanvasText borders and the
  SVG chart panel/grid system-color fills, so Windows High Contrast users
  keep visible structure instead of borderless boxes.
- `LEVEL_VERSION` → **3.81**.

## Verification
- **Tests**: parallel-fetch test now asserts both calls received timeout=15;
  new `test_upstream_timeouts_bounded_and_forced_colors` pins all three
  timeout sites and the forced-colors block. **114 tests pass**, ruff clean.
- **Browser QA (local)**: /live renders fully (stats + OpenAQ card) and a
  live-mode forecast POST completes in 1,417ms with a target time — real
  calls sit far inside the new budgets; zero console errors.
- Docs regenerated to 3.81 (114-test dynamic count).

## Files
- `forecasting/live.py`, `forecasting/live_forecast.py`, `forecasting/data.py` (timeouts)
- `static/css/app.css` (forced-colors block), `app.py` (level bump/docstring)
- `tests/test_live_fetch.py`, `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL381.md`, `README.md` row
