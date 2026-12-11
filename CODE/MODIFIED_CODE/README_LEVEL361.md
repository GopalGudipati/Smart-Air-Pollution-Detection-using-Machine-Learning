# Level 3.61 — Live-map marker clustering (last Lighthouse failure fixed)

## Problem
Since Level 3.57, /live was the only page below 100 accessibility (97):
`target-size` failed on one overlapping pair of Leaflet pins in the dense
north-India cluster at India zoom. Enlarging hit boxes (3.57) couldn't fix
*spacing* — the pins genuinely overlap at fitBounds zoom.

## Fix
- **Leaflet.markercluster 1.5.3** (deferred, after Leaflet; CSS in head):
  pins within `maxClusterRadius: 54` collapse into badges. Cluster icon is a
  custom 44×44 divIcon (`.map-cluster`: btn-bg fill, white bold count, surface
  ring) showing the child count. Clicking/zooming expands clusters into the
  original pins with their CAMS popups; the city table below the map remains
  the always-available text alternative.
- **Fallback**: if the plugin CDN fails (`L.markerClusterGroup` undefined),
  markers render via a plain `L.layerGroup()` exactly as before.
- **CSS scoping**: the 3.57 pin hit-area rule is now
  `img.leaflet-marker-icon.leaflet-interactive` so cluster divIcons keep
  their own 44px anchor (previously they would have inherited the pin's
  10px padding and -22/-51px margins).
- `LEVEL_VERSION` → **3.61**.

## Verification
- **Tests**: new `test_live_map_clustering` (plugin script, cluster group +
  fallback, badge class, img-scoped CSS); level assert → 3.61.
  **100 tests pass**, ruff clean.
- **Browser QA (local, Chromium, dark)**: plugin loaded, 4 cluster badges
  (2+2+3+3 = all 10 cities) at 44×44 with 0px padding, 10/10 Esri tiles,
  screenshot shows clean theme-accented badges on the dark basemap.
  **Lighthouse /live: 100 accessibility / 100 best-practices / 100 SEO**
  (was 97) — every audited page now scores 100/100/100. Zero console errors.
- Docs regenerated to 3.61 (100-test dynamic count).

## Files
- `templates/live.html` (plugin links, cluster init + fallback)
- `static/css/app.css` (img-scoped pin rule, `.map-cluster` badge)
- `app.py` (level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL361.md`, `README.md` row
