# Level 3.54 — Entire UI rewritten (design system + shared base template)

## What was replaced
All nine pages were rebuilt on a new shared foundation, replacing the 2014-era
FreeHTML5/Bootstrap-3 chrome (gtco-* classes, jQuery plugin scripts, photo-hero headers,
per-page inline `<style>` blocks, and the Level-3.20 `modern-ui.css` patch layer):

- **`templates/base.html`** (new): semantic HTML5 shell — skip link, sticky header with
  active-section nav (all 9 routes), main container, footer (API/Health/GitHub), and
  `extra_head`/`scripts` blocks (Leaflet only where needed).
- **`static/css/app.css`** (new): one hand-rolled design system — CSS variables, cards,
  form rows/fields, buttons, alerts, stat grids, scrollable tables, AQI category colours
  (Good→Severe), responsive breakpoints, focus-visible states. No external CSS dependency
  (system font stack); CSP unchanged.
- **All 9 pages rewritten** on the base template: index (hero lookup + feature cards),
  lookup, prediction (labelled unit-annotated pollutant grid), forecast, live (Leaflet
  map script preserved verbatim), load, view (scrollable table), preprocess, model.
- **`static/css/modern-ui.css` deleted** (superseded; zero references remain — enforced by test).

## Contracts preserved (verified by the suite + browser QA)
Every form field name/id, route, template variable, and test-asserted string is unchanged:
prediction field names + 283 city options, forecast `export` button, interval header text,
lookup result/weather blocks, live dashboard/OpenAQ/station/snapshot sections, Leaflet init.
SVG chart palette recoloured for the light theme in `forecasting/live.py:svg_line_chart`
(dark-theme hexes → slate/sky/amber-600/red on white; marker-presence test unaffected).

## Browser QA (in-app Chromium, local server, zero console errors)
Screenshotted and visually inspected: home (hero + cards), prediction (labelled grid),
forecast form + submitted result (368.7 Very Poor, interval, chart with forecast marker,
130-city ranked table, last-24h table), lookup, upload, and live (current conditions,
CAMS chart, Leaflet map with markers, all-cities table, OpenAQ measured table, station
extremes, CPCB snapshot table). The chart-recolour was verified from the forecast
screenshot (axis/grid/text legible on white).

## Tests & docs
- New template-hygiene test: no `gtco-`/`modern-ui.css`/`FreeHTML5`/`jquery` strings in
  any template. **92 tests pass**, ruff clean.
- `LEVEL_VERSION` → **3.54**; docs regenerated (ranges → 3.54, healthz level in docs = 3.54).
- Legacy vendor assets under `static/` (bootstrap/jquery/plugin files) are now
  unreferenced and left on disk untouched — harmless image weight, removable later.

## Files
- `templates/base.html` (new), `templates/{index,lookup,prediction,forecast,live,load,view,preprocess,model}.html` (rewritten)
- `static/css/app.css` (new), `static/css/modern-ui.css` (deleted)
- `forecasting/live.py` (chart palette), `app.py` (level bump + docstring)
- `tests/test_api.py` (chrome-scan test + level assert), docs regen, `README_LEVEL354.md`, `README.md` row
