# Level 3.45 — Last-paths production verification sweep (no code changes)

## Verified this level
Local (test_client, real fetches):
- **Future-date lookup** `Delhi 2026-12-14` → 200 `source: cams_forecast`, AQI 94
  Satisfactory (CAMS-model NAQI) with ML category shown separately (Severe) — the known
  CAMS-vs-measured domain shift (corr ~0.25), labelled honestly via `source_label`.
- **Past-date lookup** `Delhi 2024-01-15` → 200 `source: openaq` (historical measured
  stations), AQI 350 Very Poor — OpenAQ archive fallback works for pre-snapshot dates.

Production (Render, same day):
- HTML snapshot forecast: interval block + "Snapshot origin:" caveat + 404.4 all render ✓
- CSV export (dataset): `text/csv`, row `2024-01-01 23:00:00,365.7,forecast_blended,Delhi,dataset,24,328.4,439.1` ✓
- `/live?city=Delhi&refresh=1`: 200, GK1 station card + OpenAQ heading render ✓
- HTML OpenAQ mode: 200 with graceful "could not be built (HTTP Error 429…)" message —
  the OpenAQ free-tier quota (2000/hr **per key**) is shared between local probing and the
  Render deployment (same `.env` key), and today's verification volume exhausted it.
  API-mode OpenAQ intervals were already proven on Render at Level 3.31 (359.9 ∈ interval),
  and the HTML interval rendering is CI-tested with mocks (3.38) — only the triple
  intersection (HTML + production + quota-available) remains formally unexercised, for
  quota reasons rather than code reasons.

## Operational note (recorded for Monday's unattended run)
Local interactive OpenAQ probing and the production app share one API key's hourly budget.
Heavy local use on a Monday morning could slow/429 the scheduled 07:00 run's ingest steps
(the client paces at ~54/min with retry/backoff, and station-step failures are non-fatal,
so the run degrades gracefully — but keep heavy manual probing for after the weekly run).

## Files
- `README_LEVEL345.md` (this file), `README.md` row
- `scripts/generate_submission_docs.py` + regenerated docs (ranges → 3.45; app level stays **3.44**)

No app/code changes. Every route/mode/fallback in the app has now been exercised at least
once against real data (locally and/or in production), as itemised in README_LEVEL338–345.
