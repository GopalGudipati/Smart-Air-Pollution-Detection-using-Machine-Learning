# Level 3.75 — Lookup weather fetched concurrently with the source chain

## Change
`build_lookup` fetched the day's ERA5 weather only *after* the pollutant
source resolved (snapshot → OpenAQ → CAMS fallback chain), serialising a
network call behind potentially slow paced OpenAQ/CAMS fetches. The weather
fetch now starts up-front on a 1-thread pool — but only when it will
actually be used (city has coordinates and date ≤ today, the exact existing
display condition), so snapshot-only cities and future dates pay no
speculative call. It is collected where the result dict is built
(`_weather_daily` already swallows its own errors → None); LookupError
paths shut the pool down with `wait=False` and never wait for it.
Result semantics, caching (30-min `_CACHE`), and source precedence are
unchanged. `LEVEL_VERSION` → **3.75**.

## Verification
- **Tests**: new `test_weather_fetched_concurrently_with_source` (mocked
  slow snapshot on the calling thread vs `_weather_daily` on a distinct
  worker thread; identical result weather); all pre-existing lookup tests
  pass unchanged (snapshot-preferred, CAMS fallback, snapshot-only cities,
  bad date). **110 tests pass**, ruff clean.
- **Live checks (local server)**:
  - Delhi 2026-01-01 (snapshot + weather): 200 in 624ms, AQI 428 with
    weather card present.
  - Delhi 2026-12-14 (future → CAMS forecast source): 200 in 914ms, CAMS
    forecast label present and **no weather card / no weather call**
    (condition false), as designed.
  - Zero console errors.
- Docs regenerated to 3.75 (110-test dynamic count).

## Files
- `forecasting/lookup.py` (concurrent weather), `app.py` (level bump/docstring)
- `tests/test_lookup.py`, `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL375.md`, `README.md` row
