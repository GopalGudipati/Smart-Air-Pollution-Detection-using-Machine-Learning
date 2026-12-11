# Level 3.77 — HTML Cache-Control + pagination analysis (rejected with reason)

## Change
HTML result pages (lookup/forecast/detect/live results are computed per
request from city/date/mode) previously carried **no Cache-Control at all**,
leaving heuristic caching behaviour up to browsers/intermediaries. They now
send `Cache-Control: private, no-cache` (`_security_headers`, text/html
only): shared caches must revalidate with the origin and never serve one
visitor another's result page, while repeat visits still benefit from
conditional revalidation (ETag/Last-Modified where present) and the
back/forward cache. `/api/*` and `/healthz` keep `no-store`; static assets
keep Flask's default (`no-cache` + ETag, now versioned URLs at 3.60).

## Investigated and deliberately not done
Parallelising `fetch_city_locations` pagination: discussed at 3.74 follow-up.
The client's global pacing lock (1.1s between request *starts*) serializes
page starts whether sequential or pooled, so parallel prefetch saves only
per-page RTT overlap (~0.3s/page) when every page is full — and when totals
are short it wastes quota slots on pages past the end and can finish *later*
than the sequential early-stop. Sequential-with-early-stop is correct under
the 60/min budget; left unchanged with the reasoning recorded here.

## Verification
- **Tests**: `test_security_headers` extended — `/` is `private, no-cache`
  while `/healthz` remains `no-store`; level assert → 3.77.
  **111 tests pass**, ruff clean.
- **Header sweep (test client)**: `/`, `/forecast` → `private, no-cache`;
  `/healthz`, `/api/v1/cities` → `no-store`; `/static/css/app.css` →
  `no-cache` (unchanged); `/robots.txt` → none (unchanged).
- Docs regenerated to 3.77 (111-test dynamic count).

## Files
- `app.py` (Cache-Control branch, level bump/docstring), `tests/test_api.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL377.md`, `README.md` row
