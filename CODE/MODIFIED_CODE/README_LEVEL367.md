# Level 3.67 — Live basemap swap on theme toggle + reduced-motion completion

## Changes
- **Theme-live basemap**: the Esri tile layer on /live is now held in a
  `tiles` variable from `tileUrlForTheme()`; a click listener on
  `#themeToggle` (registered after base.html's own toggle handler, so it
  sees the new `data-theme`) swaps the layer to the matching
  `World_Light_Gray_Base`/`World_Dark_Gray_Base` without a page reload.
  Previously the basemap only followed the theme chosen at page load (3.59).
- **Reduced motion completed**: the `prefers-reduced-motion` block now also
  disables transitions and animations globally (previously only smooth
  scrolling was switched off) — covering control transitions and Leaflet
  pan/zoom animation for motion-sensitive users.
- Post-declutter (3.66) Lighthouse re-audit included below.
- `LEVEL_VERSION` → **3.67**.

## Verification
- **Tests**: new `test_theme_toggle_swaps_map_basemap` (listener, URL helper,
  layer removal, both reduced-motion declarations); level assert → 3.67.
  **100 tests pass**, ruff clean.
- **Browser QA (local, Chromium)**: /live loaded in dark (dark tiles, 4
  clusters, 10/10 tiles); clicked the toggle → sample tile URL switched to
  `World_Light_Gray_Base` **without reload**, clusters intact, screenshot
  shows the light basemap under the same badges. Zero console errors.
- **Lighthouse re-audit after the 3.66 declutter**: home, forecast and live
  each **100 accessibility / 100 best-practices / 100 SEO**, no failures —
  removing Export/Refresh/pipeline pages caused no score regression.
- Docs regenerated to 3.67 (100-test dynamic count).

## Files
- `templates/live.html` (tileUrlForTheme + toggle listener)
- `static/css/app.css` (reduced-motion block)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL367.md`, `README.md` row
