# Level 3.42 — Scheduled-task hardening + final production-path checks

## Task hardening (`\SmartAirPollutionWeekly`, verified via `schtasks /query /v` + XML re-export)
The task created at Level 3.35 had Windows defaults that could silently skip Monday's run:
`DisallowStartIfOnBatteries=true`, no missed-run catch-up, no wake. Patched via task XML
(export → edit → validate well-formed → `schtasks /create /xml /f`):
- `StartWhenAvailable=true` — a missed 07:00 start (machine off/asleep) runs at next wake/logon
- `WakeToRun=true` — wakes the machine Monday 07:00 to run
- `DisallowStartIfOnBatteries=false`, `StopIfGoingOnBatteries=false` — battery no longer skips/kills the run
Schedule, command line and next run (Mon 2026-12-14 07:00, Ready) verified unchanged after re-import.
Push credentials for the unattended run: HTTPS remote + credential helper `manager`
(per-user store, same interactive user) — no password stored by the task itself.

## Final production-path checks (all live, 2026-12-11)
- `/live?city=Delhi` OpenAQ section: heading rendered, **no** "not configured" note, **no**
  fetch-failed warning, **no** no-locations note → the measured-stations table branch renders
  on Render (key configured there). Closes the last unverified `/live` branch.
- GitHub Actions pages/API remain 404 to unauthenticated probes (private repo) — CI run status
  itself is still only visible in the repo's Actions tab; both workflow files parse locally
  and their steps mirror locally-verified commands (Levels 3.32/3.37).

## Files
- Windows Task Scheduler state (machine, not git): `SmartAirPollutionWeekly` settings above
- `scripts/generate_submission_docs.py` + regenerated docs (ranges → 3.42; `/healthz` app level stays **3.40**)
- `README_LEVEL342.md` (this file), `README.md` row

No app-code change. First unattended run remains Mon 2026-12-14 07:00 — now also robust to
the machine being asleep/off at that moment (wakes, or catches up at next wake/logon).
