# Level 3.70 — Print stylesheet (+ station-history readiness audit)

## Print stylesheet (`@media print`, end of app.css)
Report pages (lookup/forecast/detect results) now print as clean documents:
- Chrome hidden: site header/footer, skip-link, forms and buttons.
- Light-on-white even from dark mode: `:root` **and** `:root[data-theme="dark"]`
  print-variable overrides (the dark selector needs restating — its higher
  specificity would otherwise win), plus dark chart-class recolouring
  (`.chart-panel` white, axis/title dark, grid light).
- Cards avoid page breaks; scrollable table wrappers expand fully; hero
  gradient flattens to bordered white; the Leaflet map card is hidden entirely
  (`.card:has(#map)`); links print black without decoration.
- Screen rendering is untouched (print rules only apply to print media —
  browser-verified: dark screen intact, header visible, print CSSOM present).

## Station-history readiness audit (read-only)
`data/station_archive/` holds exactly **one cycle per city** (10 files,
seeded 2026-12-11, each covering 2026-11-27 → 12-11, e.g. Delhi/Ahmedabad
17,988 rows). The weekly automation (`\SmartAirPollutionWeekly`, first run
Mon 2026-12-14 07:00) archives the previous station file on each ingest, so
cycles accrue weekly from here. The station-level forecaster therefore
remains correctly gated (~8 weekly cycles ≈ late Jan 2027 in-universe;
14 days cannot train one honestly — unchanged since 3.33).

## Verification
- **Tests**: new `test_print_stylesheet_present` (chrome hiding, dual-theme
  light variables, chart classes, map-card `:has`, break-inside); level
  assert → 3.70. **103 tests pass**, ruff clean.
- **Browser QA (local)**: lookup result renders identically on screen
  (dark theme, split layout, header visible); CSSOM contains the print
  media block; `matchMedia('print')` false on screen; zero console errors.
- Docs regenerated to 3.70 (103-test dynamic count).

## Files
- `static/css/app.css` (print block), `app.py` (level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL370.md` (this file), `README.md` row
