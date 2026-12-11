# Level 3.35 — Weekly Task Scheduler automation enabled

## What was created (machine state, verified)
Windows Task Scheduler task **`\SmartAirPollutionWeekly`**:
- **Schedule**: Weekly, Mondays 07:00 (header example used midnight; 07:00 chosen so the
  default interactive-token task actually runs while the user is logged on — runs are
  skipped while logged off, no stored password / elevation involved).
- **Command** (verified via `schtasks /query /v`): `powershell -ExecutionPolicy Bypass -File
  C:\Users\gopal\OneDrive\Desktop\TK123941\TK123941\CODE\MODIFIED_CODE\scripts\weekly_update.ps1 -Push`
- **Next run at creation time**: Monday 2026-12-14 07:00. State: Enabled / Ready.
- Preconditions checked first: no pre-existing task with that name, clean git tree,
  OpenAQ key configured.

## What each unattended run does (and its guards)
`weekly_update.ps1 -Push`: archives the previous OpenAQ segment → ingests fresh segments →
station refresh (per-city failures are warnings) → retrains extended models (all horizons) →
re-evaluates the frozen 0.5 blend → **unit tests must pass** (any step failure throws before
the push step) → `git add -A` + commit "Weekly update <date>: …" + push (Render redeploys).
Expected wall time ~1–1.5 h (paced OpenAQ free-tier calls dominate).

**Known sharp edge (by the script's existing design)**: the `-Push` step sweeps the whole
working tree (`git add -A`). Commit or stash unrelated WIP before Monday 07:00, or the
weekly commit will include it. Remove/disable anytime with
`schtasks /delete /tn SmartAirPollutionWeekly /f` (or `/change /disable`).

## Verification
- `schtasks /query /tn SmartAirPollutionWeekly /v /fo LIST` shows the exact command line,
  Monday 07:00 schedule, Enabled/Ready, next run 2026-12-14 07:00.
- Docs regenerated to 3.35 (Task Scheduler mentioned in the weekly-automation texts;
  `/healthz` app level correctly remains **3.31** — no app-code change this level).

## Files
- `scripts/generate_submission_docs.py` + regenerated `ABSTRACT/DOCUMENTATION/PPT/*_UPDATED.*`
- `README_LEVEL335.md` (this file), `README.md` (3.35 row)

The scheduled task itself lives in Windows Task Scheduler (not in git); this commit is its
documentation record. First unattended run: Monday 2026-12-14 07:00.
