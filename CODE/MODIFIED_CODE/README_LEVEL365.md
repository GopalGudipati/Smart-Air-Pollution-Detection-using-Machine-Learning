# Level 3.65 — Delete orphaned legacy static bundle (2.28 MB → 12.9 KB)

## Inventory (before)
`static/` held 101 files / 2,281.6 KB, almost all of it the original
FreeHTML5 demo bundle left behind by the 3.54 UI rewrite:
- `sass/` (76 files, 245 KB) — Bootstrap/SCSS sources
- `css/` legacy (386 KB): bootstrap.css, animate.css, icomoon.css,
  flexslider.css, magnific-popup.css, owl carousel css, style.css (+maps)
- `js/` (250 KB): jquery + 12 plugins, modernizr, main.js, google_map.js
- `fonts/` (876 KB): bootstrap glyphicons + icomoon webfonts
- `images/` (524 KB): demo photos, loader.gif
- assorted `.DS_Store` files

## Reference audit (before deleting)
- Templates reference exactly two static files via `url_for('static', …)`:
  `css/app.css` and `favicon.svg` (grep over all templates).
- Zero references to legacy names in `app.py`, `forecasting/`, `scripts/`,
  or `tests/` (grep: icomoon/flexslider/modernizr/sass/static-js|images|fonts).
- The orphan *templates* that used these assets were already deleted at 3.41.

## Change
Deleted `static/js`, `static/sass`, `static/fonts`, `static/images` and every
`static/css` file except `app.css`. `static/` now contains exactly
`css/app.css` (12,364 B) and `favicon.svg` (487 B) — everything the rewritten
UI (3.54+) actually serves, and 99.4% smaller deploy payload for static/.
`LEVEL_VERSION` → **3.65**. Old asset URLs now return the friendly 404.

## Verification
- **Tests**: new `test_no_legacy_static_assets` — asserts the legacy dirs/files
  are gone, the two kept files exist, and a regex scan of all templates finds
  exactly `{css/app.css, favicon.svg}` referenced (regression guard);
  level assert → 3.65. **105 tests pass**, ruff clean.
- **Browser QA (local)**: home renders fully styled (hero, top-cities chips,
  cards in dark mode); probes confirm `/static/css/app.css` 200 while
  `/static/css/style.css` and `/static/js/main.js` return 404; no page
  console errors (the only 404s were the deliberate probes).
- Docs regenerated to 3.65 (105-test dynamic count).

## Files
- Deleted: `static/js/**`, `static/sass/**`, `static/fonts/**`,
  `static/images/**`, `static/css/{animate,bootstrap,flexslider,icomoon,magnific-popup,owl.carousel.min,owl.theme.default.min,style}*.css`
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL365.md`, `README.md` row
