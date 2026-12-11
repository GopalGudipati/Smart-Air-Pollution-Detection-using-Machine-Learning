# Level 3.59 — Live-map tiles fixed (Esri Canvas, theme-aware)

## Problem
QA screenshots (Levels 3.57) showed the /live Leaflet map rendering
"Access blocked / 403 — App is not following the tile usage policy of
OpenStreetMap's volunteer-run servers" tiles over India: the default
`tile.openstreetmap.org` layer policy-blocks this kind of automated/shared use.
A CARTO basemap trial also failed: free CARTO tiles now render with an
"API KEY REQUIRED" watermark (verified in-browser before rejecting).

## Fix
- Tile layer switched to **Esri Canvas basemaps** (key-free ArcGIS REST tiles):
  `World_Light_Gray_Base` in light mode, `World_Dark_Gray_Base` in dark mode,
  selected from `document.documentElement.dataset.theme` — the basemap now
  follows the UI theme. Esri URL order is `{z}/{y}/{x}` (not Leaflet's usual
  `{z}/{x}/{y}`); attribution: "Tiles © Esri — Source: Esri, HERE, Garmin,
  OpenStreetMap contributors".
- CSP: `img-src`/`connect-src` now allow `https://server.arcgisonline.com`
  (removed `tile.openstreetmap.org`); security-header docstring updated.
- `LEVEL_VERSION` → **3.59**.

## Verification
- **Tests**: new `test_live_map_uses_esri_tiles` (template hosts/paths/URL
  order, CSP host allowlist both directions); level assert → 3.59.
  **98 tests pass**, ruff clean.
- **Browser QA (local, Chromium)**: light mode — 10/10 Esri tiles loaded,
  screenshot shows real coastline/borders with all 10 city pins correctly
  placed and the Esri attribution; toggle to dark + reload — tiles switch to
  `World_Dark_Gray_Base` (10/10 loaded, dark screenshot matches UI theme).
  Zero console errors in both themes.
- Docs regenerated to 3.59 (98-test dynamic count).

## Files
- `templates/live.html` (tile layer), `app.py` (CSP hosts, level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL359.md` (this file), `README.md` row
