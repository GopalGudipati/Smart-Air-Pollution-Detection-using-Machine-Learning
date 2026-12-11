# Level 3.60 — Static cache-busting + deferred Leaflet + tile preconnect

## Problem
- `app.css` was served from an unversioned URL with Flask's default 12h
  max-age: after a deploy, browsers could keep serving the *previous* level's
  stylesheet for hours (this bit repeatedly during in-app QA at 3.56/3.57 —
  stale sheet survived hard reloads).
- The 150KB Leaflet JS was parser-blocking at the end of /live, and the first
  tile requests paid a cold DNS/TCP/TLS setup to the Esri host.

## Changes
- **Cache-busting**: a Flask context processor injects `asset_version`
  (= `LEVEL_VERSION`); `app.css` and `favicon.svg` links now carry
  `?v=<level>`. Every level bump (our discipline) changes the URL, so a deploy
  can never be masked by the 12h static cache; within a level, caching stays
  effective.
- **Deferred Leaflet**: `leaflet.js` gets `defer`; map init moved into a
  `DOMContentLoaded` listener (deferred scripts are guaranteed to execute
  before DOMContentLoaded, so `window.L` is ready; the `if (window.L)` guard
  still tolerates CDN failure exactly as before).
- **Preconnect**: `<link rel="preconnect" href="https://server.arcgisonline.com">`
  in /live's head (host already allowlisted in CSP connect-src since 3.59).
- `LEVEL_VERSION` → **3.60**.

## Verification
- **Tests**: new `test_asset_versioning_and_map_hints` (both asset URLs carry
  `?v=<current level>`; preconnect + defer + DOMContentLoaded present);
  level assert → 3.60. **99 tests pass**, ruff clean.
- **Browser QA (local, Chromium, dark)**: `cssHref=/static/css/app.css?v=3.60`,
  leaflet `defer=true` and loaded, 10 markers, 10/10 Esri dark tiles,
  preconnect present, zero console errors; server log shows versioned asset
  requests (`app.css?v=3.60`, `favicon.svg?v=3.60`).
- Docs regenerated to 3.60 (99-test dynamic count).

## Files
- `app.py` (context processor, level bump/docstring), `templates/base.html` (asset URLs)
- `templates/live.html` (preconnect, defer + DOMContentLoaded init)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL360.md` (this file), `README.md` row
