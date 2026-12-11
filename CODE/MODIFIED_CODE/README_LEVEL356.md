# Level 3.56 — UI polish: home top-cities strip + AQI severity meters

## What was added
- **Homepage snapshot strip** (`forecasting/build_home_top.py` → committed
  `data/home_top_cities.json`): hero chips for the 5 highest-AQI and 3 cleanest cities
  from the CPCB snapshot's last day (2026-01-01) — Chittoor 468 Severe … Delhi 428,
  Salem 22 Good … Aizawl 37. AQI-0 rows are excluded as missing-data artifacts
  (all-zero station-day medians). Chips link into the lookup page prefilled
  (city + snapshot date). The JSON is read once at import (no parquet load on the
  request path); regenerate manually if the snapshot ever refreshes.
- **AQI severity meters** on lookup + forecast result cards: gradient track
  (0–500, CPCB colours) with a marker at the value, `role="img"` labelled, plus a
  category-coloured left border on the result card (`--cat` variable per category,
  scoped so only the big number takes the category colour — body text stays ink).
- **Table zebra striping** (theme-aware) and consistent control transitions.
- `LEVEL_VERSION` → **3.56**.

## Verification
- **Tests**: home strip renders (Chittoor chip + chip-aqi class), lookup meter renders
  via mocked `build_lookup` (aqi-meter + result-card classes) — **95 tests pass**, ruff clean.
- **Browser QA (local server, Chromium)**: home hero strip legible in dark mode
  (Worst: Chittoor 468 … Noida 411; Cleanest: Salem 22 … Aizawl 37); lookup result for
  Delhi 2026-01-01 shows the gradient meter with marker at 428 and purple Severe accent.
  A stale-browser-cache detour (12h static max-age serving the pre-fix stylesheet despite
  hard reload) was diagnosed via computed-style inspection — served CSS was correct
  throughout (curl-verified); with the fresh sheet applied, body text renders in normal
  ink and only the big number carries the category colour.
- Docs regenerated to 3.56 (healthz app level in docs = 3.56).

## Files
- `forecasting/build_home_top.py`, `data/home_top_cities.json`
- `app.py` (strip loader + level bump), `templates/index.html` (strip), `templates/lookup.html` + `templates/forecast.html` (meters/accents)
- `static/css/app.css` (meter/chips/zebra/category scoping)
- `tests/test_api.py` (strip + meter tests, level assert), docs regen
- `README_LEVEL356.md` (this file), `README.md` row
