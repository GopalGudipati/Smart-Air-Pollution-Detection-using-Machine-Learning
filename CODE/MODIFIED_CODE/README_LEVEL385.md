# Level 3.85 — Worldwide detection (any city, town or village)

## What was added
Detection now works for **any place on Earth**, not just Indian cities:

- **`forecasting/geo.py`** — place resolver: Open-Meteo geocoding (GeoNames,
  includes towns/villages; exact-name match preferred among top-5) or a
  direct `"lat,lon"` pair. In-process cache (misses cached, network
  failures not cached → graceful None).
- **Coordinates-generalised fetchers** (existing city APIs unchanged):
  `fetch_weather_coords`, `fetch_cams_hourly_coords`,
  `fetch_locations_near` (no `iso` filter; the India wrapper still sends
  `iso=IN`).
- **`build_lookup_global(place, date)`** — geocode → OpenAQ measured
  stations combined with a new **inverse-distance-squared weighting**
  algorithm (`_idw_daily_medians`: per-hour weighted means with weights
  1/d² clamp[100m, 25km], daily median of those, nearest-station distance
  reported) → CAMS archive/forecast fallback → same NAQI + city-blind ML
  computation as India paths (shared `_result_from_fetched`). Weather is
  fetched concurrently (3.75 pattern) for past/today dates. Unresolvable
  place → ValueError; resolved-but-no-data → LookupError.
- **UI/API**: lookup page gains an "Anywhere in the world" form (place +
  date); result cards show coordinates/nearest-station and replace the
  India-only dashboard/forecast links with a worldwide note. API:
  `GET /api/v1/lookup?place=London&date=…`. The Detect page city field is
  now free text with a datalist of Indian cities (the city-blind model
  accepts any place name; `/api/v1/predict` already did).

Existing contracts preserved: `?city=` Indian path is byte-identical
(unknown city still 400 — Atlantis test unchanged), snapshot/dataset
forecasts remain India-trained and labelled as such.

## Verification
- **Tests**: geocoder direct-coords + exact-match preference; IDW math
  (100m station dominates 1000m: 10.99 vs plain mean 60); global lookup
  stack (mocked resolver/OpenAQ/weather → is_global/place/nearest fields);
  unresolvable-place ValueError; API `?place=` routing. India CAMS tests
  retargeted to the coords helper. **122 tests pass**, ruff clean.
- **Live checks (local server)**:
  - Coordinates `30,-40` (mid-Atlantic): CAMS archive, AQI 98 Satisfactory.
  - **London**: resolved (51.5085,-0.1257, UK) → CAMS archive AQI 44 Good
    with weather — see ops note below on why measured OpenAQ didn't run.
  - **Corris** (small Welsh village, no population): resolved
    (52.65,-3.84, Wales) → CAMS forecast AQI 76 Satisfactory.
  - Worldwide form present on /lookup; zero console errors.
- **Ops note (honest)**: during QA the shared OpenAQ API key returned
  **HTTP 401 on every /locations call** (Delhi iso=IN included — verified
  separately), i.e. key quota/authorization exhaustion from today's heavy
  shared-key probing, not a code path issue: the global path caught it and
  fell back to CAMS exactly as designed (India OpenAQ paths degrade the
  same way today). The IDW measured path is therefore proven by unit
  tests + mocked stack here, and will exercise live once the key's quota
  resets / key is refreshed — no quota was burned re-probing.
- Docs regenerated to 3.85 (122-test dynamic count).

## Files
- New: `forecasting/geo.py`
- `forecasting/lookup.py` (global path, IDW, shared helpers), `forecasting/openaq.py`,
  `forecasting/data.py`, `forecasting/live_forecast.py` (coords fetchers)
- `app.py` (lookup place branch ×2, level bump), `templates/lookup.html`,
  `templates/prediction.html` (datalist city)
- `tests/test_lookup.py`, `tests/test_api.py`, generator + regenerated docs
- `README_LEVEL385.md` (this file), `README.md` row
