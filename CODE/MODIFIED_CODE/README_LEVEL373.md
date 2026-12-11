# Level 3.73 — Parallel weather+air-quality fetch in fetch_city_live

## Change
`fetch_city_live` fetched Open-Meteo weather, then CAMS air-quality,
sequentially — the last serial network pair on the /live critical path
(all-cities was already pooled at 3.30, route stages at 3.64, OpenAQ frame
fetch pooled inside its client). The two independent calls now run on a
2-thread pool (`weather_future`/`air_future`); results are collected
weather-first so error precedence is identical to the sequential code
(weather exception surfaces first; the air future still completes under
pool shutdown). `_fetch_json` remains per-call urllib (thread-safe), and
its 429/5xx retry caps are unchanged. `LEVEL_VERSION` → **3.73**.

## Verification
- **Tests**: new `TestFetchCityLiveParallel` — mocked `_fetch_json` proves
  (a) both calls issued on distinct threads with correct merged payloads,
  (b) a weather failure surfaces even when air-quality succeeds.
  **107 tests pass**, ruff clean.
- **Live measurement (local, single samples, honest caveat)**: process-cold
  first /live after the change: **2.07s** (warm: 0.02s), vs 4.6s measured
  the same way at 3.71 under a stale-served OpenAQ cache. Cache states and
  upstream latency vary between runs, so this is directional (one RTT
  removed per city fetch on the critical path), not a controlled benchmark.
- **Browser QA**: /live renders fully (8 stat cards, map clusters/pins,
  OpenAQ card), zero console errors.

## Files
- `forecasting/live.py` (parallel pair), `app.py` (level bump/docstring)
- `tests/test_live_fetch.py`, `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL373.md`, `README.md` row
