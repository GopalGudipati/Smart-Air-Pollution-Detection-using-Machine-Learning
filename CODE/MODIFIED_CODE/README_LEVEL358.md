# Level 3.58 — robots.txt, sitemap.xml, SVG favicon

## Motivation
Server logs during the Level 3.57 Lighthouse audits showed every crawler/bot
request for `/robots.txt` returning 404 (and no sitemap or favicon asset existed).

## What was added
- **`GET /robots.txt`** (text/plain): `User-agent: *`, `Allow: /`,
  `Disallow: /api/` (JSON endpoints are for app clients, not indexing), and an
  absolute `Sitemap:` line built with `url_for(..., _external=True)`.
- **`GET /sitemap.xml`** (application/xml): the 9 public GET pages
  (`/`, `/lookup`, `/forecast`, `/live`, `/prediction`, `/model`, `/load`,
  `/view`, `/preprocess`) with changefreq/priority, absolute URLs from the
  request host so local/staging/production each emit correct locs.
- **`static/favicon.svg`**: hand-drawn 64×64 rounded-square gradient (hero
  palette `#155e75`→`#117a65`) with bold white "AQI" — linked from `base.html`
  via `<link rel="icon" type="image/svg+xml">`. The legacy `/favicon.ico` 204
  route (Level 3.43) is kept for unconditional browser requests.
- **theme-color metas** (light `#ffffff`, dark `#0b1520`, media-keyed to OS
  preference) so mobile browser chrome follows the page theme.
- `LEVEL_VERSION` → **3.58** (url_for added to the Flask import).

## Verification
- **Tests**: new `test_robots_and_sitemap` (200s, content checks, favicon asset
  + link presence); level assert → 3.58. **97 tests pass**, ruff clean.
- **Browser QA (local)**: `/robots.txt` 200 with correct absolute sitemap URL,
  favicon link + theme-color metas present in `<head>`, Lighthouse still
  **100/100/100** on home, zero console errors; server log shows
  `GET /static/favicon.svg 200` and `GET /robots.txt 200` (no more 404).
- Docs regenerated to 3.58 (97-test dynamic count).

## Files
- `app.py` (routes, `_SITEMAP_PAGES`, level bump), `static/favicon.svg`,
  `templates/base.html` (icon + theme-color)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL358.md` (this file), `README.md` row
