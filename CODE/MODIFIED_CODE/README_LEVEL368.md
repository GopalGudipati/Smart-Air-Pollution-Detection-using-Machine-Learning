# Level 3.68 — Layout overhaul

User feedback: "Layout was worst." The 3.54 CSS had concrete defects visible in
QA screenshots; fixed as one layout pass (mostly `app.css`, three templates):

## Defects fixed
- **Header wrapped awkwardly**: at common widths the Dark-mode pill dropped
  onto a second row under the nav links. Now `.nav-inner`/`nav` are
  `flex-wrap: nowrap`, brand and toggle are `flex: 0 0 auto` with
  `white-space: nowrap`, and `.nav-links` scrolls horizontally if ever needed
  (`overflow-x: auto`, hidden scrollbar). Below 980px the header wraps gracefully.
- **Wasted horizontal space**: shell widened 1040px → 1240px (header and
  container, 24px gutters).
- **Form fields hugged content**: `.field` now `flex: 1 1 220px` and its
  controls are `width: 100%` — hero City/Date and forecast controls stretch
  evenly across the row; buttons keep natural width.
- **Everything stacked vertically**: `.split` two-column grid (≥960px,
  single column below) now pairs cards that were full-width rows:
  lookup result ↔ pollutants table; forecast all-cities ranking ↔ last-24h
  table. Cards inside `.split` drop their top margin.
- **Home cards too narrow**: new `.grid-cards` (minmax 280px) for the three
  feature cards; the dense `.grid` still serves stat tiles.
- **Map too short**: 340px → 440px desktop (320px on ≤720px screens).
- Hero padding increased (44/40px).

## Verification
- **Tests**: new `test_layout_overhaul_present` (1240px shell, `.split`,
  `.grid-cards`, 440px map, split wrappers in lookup/forecast templates,
  grid-cards in index); level assert → 3.68. **101 tests pass**, ruff clean.
- **Browser QA (local Chromium, 1000px viewport)**:
  - Header: brand and toggle on the same row (`sameRow: true`), nav links
    visible in one line.
  - Lookup Delhi 2026-01-01: result card (x=24,w=459) and pollutants card
    (x=501,w=459) share the same top row; weather stats full-width below.
  - Forecast: all-cities table (585px) and last-24h table (334px) side by
    side; result card full width above.
  - Screenshots inspected (home hero with stretched fields, split lookup);
    zero console errors throughout.
- Docs regenerated to 3.68 (101-test dynamic count).

## Files
- `static/css/app.css` (Level 3.68 layout section)
- `templates/lookup.html` + `templates/forecast.html` (`.split` wrappers),
  `templates/index.html` (`.grid-cards`)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL368.md`, `README.md` row
