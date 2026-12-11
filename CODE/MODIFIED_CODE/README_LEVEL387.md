# Level 3.87 — Live Dashboard for any place (worldwide)

## Change
The dashboard's place-specific cards now work for any geocoded place, not
just the 10 Indian dashboard cities:
- `fetch_city_live_coords(lat, lon, label)` + `get_city_dashboard_coords`
  (geo-keyed 30-min cache); `fetch_city_live(city)` is a wrapper.
- OpenAQ latest-table generalised to coordinates with the SWR machinery
  intact: `fetch_latest_table_coords` (geo-keyed disk cache + process-cache
  pop key), internal `coords=`/`process_key=` plumbing through the
  single-flight refresh. City path behaviour and cache filenames unchanged.
- `/live?place=…`: resolves via the geocoder; dashboard + chart use the
  coords fetcher, the OpenAQ card lists nearby stations, snapshot/station
  cards key off the place label (miss gracefully outside India). The
  all-cities table/map remain the 10-city overview. Unresolvable places
  show the "Could not find place" message with the rest of the page intact.
- Form gains a Place field (worldwide) beside the city dropdown.
- `LEVEL_VERSION` → **3.87**.

## Verification
- **Tests**: place dashboard routing (mocked resolver/dashboard/latest-table
  asserting coords+label calls and rendered heading) and unresolvable-place
  message with dashboard fetcher uncalled. **127 tests pass**, ruff clean.
- **Browser QA (local)**: `/live?place=London` — "London, United Kingdom —
  current conditions" with real values (3.1 °C, CAMS PM2.5 23.4 µg/m³),
  7-day CAMS chart titled for London, OpenAQ card present; `/live?place=Corris`
  (Welsh village) — heading + 8 stat cards. Zero console errors.
- Docs regenerated to 3.87 (127-test dynamic count).

## Files
- `forecasting/live.py` (coords dashboard), `forecasting/openaq.py` (coords latest-table)
- `app.py` (live place branch), `templates/live.html` (Place field)
- `tests/test_api.py` (level assert + place tests), generator + regenerated docs
- `README_LEVEL387.md` (this file), `README.md` row
