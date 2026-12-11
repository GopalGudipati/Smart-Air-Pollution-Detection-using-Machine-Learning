# Level 3.55 — Dark mode (toggle, persisted, OS-aware)

## What was added
- **Toggle in the nav** (`base.html`): a "Dark mode"/"Light mode" pill button with
  `aria-pressed` state, on every page.
- **No-flash init**: a tiny inline script in `<head>` (before the stylesheet) sets
  `data-theme` from the stored preference (`localStorage['theme']`), else from
  `prefers-color-scheme: dark`, else light — so first paint is already themed.
- **Dark palette** in `app.css` under `:root[data-theme="dark"]`: CSS-variable overrides
  for surfaces/ink/lines/links/warnings/shadows, brighter AQI category colours, and
  `color-scheme: dark` (native controls — date pickers/scrollbars — follow suit).
  Inputs/selects now use `var(--surface)` (were hardcoded white, which would have
  stayed glaring in dark mode), alerts use theme variables.
- **SVG charts adapt**: `svg_line_chart` elements now carry classes
  (`chart-panel/grid/axis/title/forecast/peak`); dark CSS overrides their presentation
  attributes (panel fill, grid/axis/text colours, forecast sky-blue, peak red), so both
  the forecast chart and the CAMS chart stay legible in both themes with one server
  render (no client-side re-rendering).

## Verification
- **Browser QA (in-app Chromium, local server)**: browser OS preference dark → dark applied
  on load ("Light mode" button state); toggle → light applied + stored; reload persists;
  toggle back → dark persisted. Screenshots inspected: home (dark cards/inputs legible),
  forecast result in dark (category-coloured 368.7, interval note, chart axis/grid/line
  all readable on the dark panel, ranked table). Zero console errors throughout.
- **Tests**: new wiring test (toggle id, localStorage, media query in base; dark block +
  chart classes in CSS). **93 tests pass**; ruff clean.
- Docs regenerated to 3.55 (app level in docs = healthz 3.55).

## Files
- `templates/base.html` (init script, toggle button, handler), `static/css/app.css` (dark palette + chart overrides)
- `forecasting/live.py` (chart classes)
- `app.py` (level bump + docstring), `tests/test_api.py` (wiring test + assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL355.md`, `README.md` row
