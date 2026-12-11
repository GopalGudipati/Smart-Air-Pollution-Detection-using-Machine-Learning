# Level 3.74 — Parallel CAMS+weather fetch in build_live_frame

## Change
`build_live_frame` (forecast live-mode origin: last 14 days of CAMS AQI +
weather history) fetched CAMS hourly, computed AQI, then fetched weather
history — serially. The two independent Open-Meteo calls now run on a
2-thread pool (`aq_future`/`w_future`), collected CAMS-first so error
precedence matches the sequential code (CAMS exception surfaces first;
weather future drains on pool shutdown). Both helpers bottom out in
per-call urllib (`live_mod._fetch_json`), thread-safe as at 3.73.
The lookup fallback chain (`_from_cams` + `_weather_daily`) was inspected
and deliberately left sequential for 3.74 — restructuring its
snapshot→OpenAQ→CAMS fallback with speculative weather overlap is a
separate, larger change. `LEVEL_VERSION` → **3.74**.

## Verification
- **Tests**: new `TestBuildLiveFrameParallel` — mocked CAMS/weather fetches
  prove distinct-thread execution with correctly merged AQI/weather frame,
  and CAMS-first error precedence. **109 tests pass**, ruff clean.
- **Live check (local server)**: POST /forecast mode=live (Delhi +24h):
  cold frame build **2,308ms** → 200 with target time; immediate repeat
  (process-cached frame) **22ms**. Zero console errors.
- Docs regenerated to 3.74 (109-test dynamic count).

## Files
- `forecasting/live_forecast.py` (parallel pair), `app.py` (level bump/docstring)
- `tests/test_live_fetch.py`, `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL374.md`, `README.md` row
