# Level 3.89 — Friendly OpenAQ auth/quota error (+ weekly pre-flight)

## Change
When the OpenAQ key is invalid or quota-exhausted (currently returning
HTTP 401 on every call — verified for India and worldwide queries alike),
the dashboard's OpenAQ card showed the raw `HTTP Error 401: Unauthorized`.
Exceptions from the OpenAQ task now map 401/403/Unauthorized to actionable
guidance: *"OpenAQ API key rejected (401/403) — the configured key is
invalid or its quota is exhausted. Check OPENAQ_API_KEY on the server."*
Other errors still surface verbatim. Lookup paths already degrade
silently to CAMS on any OpenAQ failure, unchanged.
`LEVEL_VERSION` → **3.89**.

## Weekly pre-flight (read-only, before first unattended run)
Tomorrow (Mon 2026-12-14 07:00) is the first scheduled run of
`\SmartAirPollutionWeekly` since enabling at 3.35/hardening at 3.42:
- Task state **Ready**, next run **2026-12-14 07:00**, never-run result
  (267011) as expected.
- `scripts/weekly_update.ps1` **parses clean** (PowerShell Parser, no errors)
  and its venv python exists; its test step is `unittest discover`
  (dynamic — includes the new suite, references no deleted test files).
- The 3.66 declutter touched nothing the script invokes
  (ingest → pooled retrain → blend/quantile eval → tests → push).

## Verification
- **Tests**: new `test_live_openaq_auth_error_is_friendly` (mocked 401 →
  guidance text present, raw "HTTP Error 401" absent); level assert → 3.89.
  **128 tests pass**, ruff clean.
- **Browser QA (local)**: /live shows the friendly card text verbatim
  ("OpenAQ API key rejected (401/403) — … Check OPENAQ_API_KEY"), raw 401
  gone from the page, dashboard stats intact, zero console errors.
- Docs regenerated to 3.89 (128-test dynamic count).

## Files
- `app.py` (error mapping in _openaq_task, level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL389.md` (this file), `README.md` row
