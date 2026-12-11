# Level 3.38 — Pre-flight verification for the first automated weekly run (Mon 2026-12-14)

## What was verified (live probes, no behaviour change)
1. **HTML snapshot-interval rendering** — POST `/forecast` (snapshot, Delhi +24h) through the
   real app with real models: 200, "80% prediction interval" block rendered, caveat note
   rendered, predicted 404.4 present. This template branch (interval present in HTML) had
   only ever been exercised via the API/JSON; it is now also locked into CI by extending the
   mocked HTML forecast test to assert the interval header, bounds and note render.
2. **Weekly station-loop failure tolerance** — ran the exact `weekly_update.ps1` loop body
   with a bogus city first: `Nowhere` fails (KeyError → exit 1 → "WARNING … continuing"),
   the following valid city (Hyderabad) then ingests successfully (287h, IQR 18.9), and the
   loop prints the failure summary and completes. This is the branch that protects the
   unattended Dec-14 run from one city's outage (API changes, rate-limit resets, etc.).
   The refreshed Hyderabad station files from this probe are committed.

## Explicitly unchanged
- No app behaviour change (`LEVEL_VERSION` stays **3.36** — docs ranges move to 3.38, the
  `/healthz` level quoted in docs remains 3.36).
- The scheduled task itself is untouched (next run Mon 2026-12-14 07:00, verified at 3.35).
- Full weekly cycle was **not** re-run today (3.26 ran it this morning; the scheduled run
  exercises the identical script unattended).

## Verification
- `TestForecastApi` (7 tests incl. new interval-render asserts): pass. Full suite + ruff: pass.
- Docs regenerated to 3.38 (content spot-checks: subtitle 3.38, healthz-truth 3.36).

## Files
- `tests/test_api.py` (interval-render asserts)
- `data/station_hourly_Hyderabad.csv.gz`, `data/station_analysis_Hyderabad.json` (probe refresh)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL338.md`, `README.md` row
