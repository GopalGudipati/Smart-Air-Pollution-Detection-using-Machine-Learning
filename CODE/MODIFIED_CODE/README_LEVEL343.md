# Level 3.43 — Navigation integrity: dead legacy links fixed, friendly 404s

## Finding (from the Level-3.41 sweep dump, re-examined)
Four surviving templates (`index.html`, `load.html`, `preprocess.html`, `view.html`) still
carried the pre-Flask nav link `<a href="index.html">Home</a>`, which resolves to
`/index.html` → **404 on every visit to those pages' Home link**. The Level-3.20 nav
consistency pass updated the main pages but missed these four.

## Fixes
- `href="index.html"` → `href="/"` in the 4 templates (single occurrence each).
- **Custom 404 handler** (`app.py`): `/api/*` paths get JSON `{"error": "Not found: …"}`;
  page paths render the lookup page with a "Page not found: …" message (same template/vars
  as the normal lookup GET), instead of Flask's default plain 404 page.
- **Favicon route**: `GET /favicon.ico` → 204 (browsers request it unconditionally; there
  is no favicon asset in `static/`, and a 204 keeps logs clean without shipping a fake icon).
- `LEVEL_VERSION` → **3.43**.

## Tests (78 total, +3)
- Template scan: no surviving template may contain `href="*.html"` (regression guard).
- Custom 404: page path → 404 + friendly body; `/api/v1/nope` → 404 JSON with the path.
- Favicon → 204. Existing route-sweep tests (200s + legacy 404s) still pass.

Docs regenerated to 3.43 (dynamic test count 78; `/healthz` app level in docs = 3.43).
Verified live after deploy: `/` contains no `index.html` href, `/nope` returns the friendly
404, `/favicon.ico` returns 204, `/healthz` reports 3.43.

## Files
- `templates/{index,load,preprocess,view}.html`, `app.py` (404 handler, favicon, level bump)
- `tests/test_api.py` (navigation-integrity tests + level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL343.md`, `README.md` row
