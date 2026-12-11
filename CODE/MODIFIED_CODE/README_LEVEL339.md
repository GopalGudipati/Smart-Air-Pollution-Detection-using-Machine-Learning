# Level 3.39 — Last unexecuted paths verified + weekly-push silent-failure bug fixed

## Bug found by simulation: weekly `-Push` could fail silently
The pre-flight sandbox (full repo copy in `%TEMP%\pushsim`, junctioned venv, local bare
remote; real script run with `-SkipIngest -SkipStations -Push`) exposed that the script's
push step used a bare `git push` with **no exit-code check**: with no upstream configured
the push failed, yet the script printed "Committed and pushed weekly update." PowerShell
does not throw on native-command failures, so an unattended Monday run could have reported
success while artifacts never reached the remote (the real repo *does* have upstream
tracking today, but auth expiry/divergence would have failed just as silently).
**Fix** (`scripts/weekly_update.ps1` push block): check `$LASTEXITCODE` after `add`, `commit`
and `push`; push via explicit `git push origin HEAD` (works with or without upstream);
throw loudly — "artifacts are committed locally but NOT pushed; fix the remote/auth and
push manually" — and never print the success line on failure.

## Sandbox proof (positive + negative, deterministic retrain reproduced)
- **Run 1 (original script)**: retrain → blend re-eval → 68 tests OK → commit created →
  push failed (no upstream) → false success printed. Bare remote stayed at baseline.
- **Run 2 (fixed script)**: same steps → commit → `HEAD -> main` pushed (bare advanced) →
  accurate success line.
- **Run 3 (fixed script, remote URL broken)**: retrain → tests OK → commit created locally →
  push exit 128 → script **throws** with the not-pushed message, exit code 1, bare remote
  unchanged (still at Run-2 commit). Sandbox deleted afterwards; real tree/venv untouched.

## Other paths verified this level
- **OpenAQ lookup fallback (first live proof)**: `GET /api/v1/lookup?city=Delhi&date=2026-12-05`
  → 200, `source: openaq` (OpenAQ measured stations), AQI 327 Very Poor, dominant PM2.5,
  ML category agrees (Very Poor), 8 stations reporting. Previously only snapshot (428) and
  mocked CAMS fallback paths had been exercised live.
- **Workflow YAML**: both `.github/workflows/*.yml` files parse (`docker.yml`: build job,
  push/PR triggers; `tests.yml`: lint+test jobs).

## Files
- `scripts/weekly_update.ps1` (push exit checks + HEAD refspec)
- `scripts/generate_submission_docs.py` + regenerated docs (ranges → 3.39; `/healthz` app level stays **3.36**)
- `README_LEVEL339.md` (this file), `README.md` (3.39 row)

No app-code change. The first real automated run remains **Mon 2026-12-14 07:00**
(`\SmartAirPollutionWeekly`, verified Ready) — its push step is now fail-loud.
