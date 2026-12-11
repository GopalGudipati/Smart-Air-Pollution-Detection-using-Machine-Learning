# Level 3.78 — Subresource integrity on CDN assets

## Change
All four unpkg assets loaded by /live (Leaflet 1.9.4 CSS+JS, MarkerCluster
1.5.3 CSS+JS) now carry `integrity="sha384-…"` computed from the exact
pinned-version bytes served by the CDN (147,552 / 14,806 / 34,136 / 872
bytes), plus `crossorigin="anonymous"` (required for SRI on cross-origin
fetches; unpkg serves CORS headers). If the CDN or a mirror ever serves
tampered bytes, the browser refuses to execute/apply them instead of
running attacker JS in our origin. Version bumps of Leaflet/MarkerCluster
must recompute the hashes (the guard test counts exactly four SRI attrs).

Hashes:
- leaflet.js `sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH`
- leaflet.css `sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H`
- leaflet.markercluster.js `sha384-eXVCORTRlv4FUUgS/xmOyr66XBVraen8ATNLMESp92FKXLAMiKkerixTiBvXriZr`
- MarkerCluster.css `sha384-pmjIAcz2bAn0xukfxADbZIb3t8oRT9Sv0rvO+BR5Csr6Dhqq+nZs59P0pPKQJkEV`

`LEVEL_VERSION` → **3.78**.

## Verification
- **Tests**: `test_live_map_uses_esri_tiles` now also asserts exactly 4
  `integrity="sha384-` and 4 `crossorigin="anonymous"` in live.html;
  `test_asset_versioning_and_map_hints` updated to the SRI script-tag form.
  **111 tests pass**, ruff clean.
- **Browser QA (local, Chromium)**: hard reload of /live — `window.L`
  loaded, `L.markerClusterGroup` is a function, Leaflet CSS applied
  (container overflow hidden), 8/8 tiles loaded, **zero console errors**
  (an SRI mismatch would block the scripts and error loudly here).
- Docs regenerated to 3.78 (111-test dynamic count).

## Files
- `templates/live.html` (integrity/crossorigin attrs), `app.py` (level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL378.md` (this file), `README.md` row
