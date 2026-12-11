# Level 3.88 — Place marker on the dashboard map

## Change
In `/live?place=…` mode the geocoded place now joins the overview map:
when the coords dashboard loaded, a marker for the place (with its live
CAMS PM2.5 / temperature popup from the dashboard payload) is appended to
`map_cities`, so the map's fitBounds spans from the place to the Indian
overview cities. Without a place (or if the dashboard fetch failed, e.g.
upstream 429) the map is exactly the previous 10-city overview.
`LEVEL_VERSION` → **3.88**.

## Verification
- **Tests**: place-dashboard test extended — the place label appears both
  as the dashboard heading and in the map `tojson` payload (≥2 occurrences).
  **127 tests pass**, ruff clean.
- **Browser QA (local)**: `/live?place=London` screenshot shows the London
  pin over the UK with the 10 Indian cities clustered (2+2+6) at the
  world-spanning fit zoom; 12/12 tiles; zero console errors.
- Docs regenerated to 3.88 (127-test dynamic count).

## Files
- `app.py` (place marker in map_cities, level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL388.md` (this file), `README.md` row
