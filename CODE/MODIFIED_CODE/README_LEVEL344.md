# Level 3.44 — Upload size cap (16 MB) with friendly 413

## Gap
`/load` accepted uploads of unbounded size (`MAX_CONTENT_LENGTH` unset). On the 512 MB
free-tier worker, a single oversized CSV (parsed into a pandas frame + held in session
state, up to 8 sessions) could OOM-kill the worker for everyone. This was the last
unbounded input path.

## Fix
- `MAX_CONTENT_LENGTH = 16 MB` in `app.py`. Headroom check: the largest legitimate
  dataset (original 2015-19 CPCB CSV, 29,531 rows) is ~2.1 MB — an 8× margin.
- Friendly **413 handler** mirroring the 404 pattern: page uploads render `load.html`
  with "File too large: maximum upload size is 16 MB…"; `/api/*` gets JSON.
- `LEVEL_VERSION` → **3.44**.

## Verification
- New test: 17 MB POST to `/load` → **413** with the friendly message (79 tests total pass;
  normal small uploads unaffected — covered by the E2E flow test).
- Pre-commit probe (also recorded here): HTML forecast multi-city ranked table renders
  correctly with real models (10 ranked city cells, interval block present) — the last
  unverified rendering path from the 3.41 sweep.
- Production retest immediately after deploy (curl 17 MB file → 413 friendly body;
  healthz reports 3.44) — outcome in the session summary for this commit.
- Docs regenerated to 3.44 (dynamic count 79; healthz app level in docs = 3.44).

## Files
- `app.py` (cap + 413 handler + level bump), `tests/test_api.py` (413 test + level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL344.md`, `README.md` row
