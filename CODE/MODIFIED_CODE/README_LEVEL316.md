# Level 3.16 — Persistent OpenAQ disk cache, Lighthouse 100/100/100, release readiness

## A. Persistent disk cache for OpenAQ (`forecasting/openaq.py`)
Live OpenAQ responses are now disk-cached under `data/cache/` (gitignored) with the existing
30-minute TTL, so they survive app restarts instead of re-spending paced API calls:
- Latest-station table → `openaq_latest_{city}.json` (rows + fetched_at), bypassed by `force=True` (`/live?refresh=1` threads it through).
- Hourly frame → `openaq_frame_{city}_{days}d.csv.gz`, bypassed with `use_cache=False` by the ingestion job (`forecasting/ingest_openaq.py`) so accumulated segments are always fresh.
- Corrupt cache files fall back to refetch; cache-write failures never break responses.
Covered by unit tests (fresh-hit serves without network; expired cache refetches) — suite now **30 tests**.

## B. Lighthouse audit (real Chromium, local app)
`/forecast` audited in-browser before/after fixes:
- Before: Accessibility **1.00**, Best Practices **1.00**, SEO 0.75 (only failure: missing meta description)
- Added `<meta name="description">` + viewport meta and card `overflow-x:auto` to forecast/live templates
- After (force-navigate past browser cache; note: `FLASK_DEBUG=0` also caches Jinja templates —
  restart the server after template edits): Accessibility **1.00**, Best Practices **1.00**, SEO **1.00**, zero failures.

## C. Verification
- `ruff check` clean (same command as CI lint job); 30/30 unit tests pass
- Docker rebuilt as `smart-air-pollution:level316` and verified in-container
  (meta description + updated heading served; Gunicorn unchanged)
- Disk cache proven in code paths: fresh-cache unit tests mock `_get` to fail if network were attempted

## Files
- `forecasting/openaq.py` (disk cache + force plumbing), `app.py` (force threading), `forecasting/ingest_openaq.py` (bypass)
- `templates/forecast.html`, `templates/live.html` (meta description/viewport, overflow-x)
- `tests/test_openaq.py` (+2 disk-cache tests), `.gitignore` (`**/data/cache/`)
