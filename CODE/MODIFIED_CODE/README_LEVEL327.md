# Level 3.27 — Submission documents regenerated (Levels 1 to 3.26)

## What was stale
`scripts/generate_submission_docs.py` last ran at Level 3.18/3.19. Its result tables are read
from the repo's metrics JSONs (so they auto-refresh), but ~15 hardcoded texts still described
the 3.12–3.19-era system: subtitle/PPT title at 3.19, a "Levels 3.5-3.12" PPT bullet, a stale
snapshot RMSE (57.4), Docker tag `level318`, intervals described as +24h-only on one PPT slide
(contradicting the doc body), and no mention of the lookup page, JSON API, per-visitor sessions,
or the public Render deployment.

## Generator updates (text only; figures/tables logic untouched)
- Titles/subtitles → **Levels 1 to 3.26** (documentation + PPT); level table row widened
  ("3.5-3.26" incl. weekly refresh, lookup, JSON API, sessions, Render deployment).
- Abstract: Levels 3.5-3.26 sentence + keywords (Render, JSON API).
- Blend section: snapshot +24h pure-model RMSE 57.4 → **60.5** (Dec-2026 re-evaluation), and the
  "beats both components" claim now cites the newest segment numbers (48.9 / 63.6).
- Live verification paragraph refreshed to **2026-12-11 production**: `/healthz` level 3.25,
  lookup Delhi 2026-01-01 = 428 Severe, dataset +24h 365.7, snapshot +24h **404.4** (Dec-11 retrain);
  Dec-10 station examples kept as dated verification.
- Install section: Docker tag → `level326`, `FLASK_DEBUG=1` dev note, live Render URL + DEPLOY.md pointer.
- Testing section: dynamic test count (now **57**), coverage list extended (JSON API, session
  isolation), CI described as Ruff+tests on every push.
- Future scope corrected: intervals are dataset-mode/all-horizons (future = snapshot/OpenAQ modes),
  Level-1 item reworded to deploying the evaluated extended candidate, added shared session store.
- PPT: intervals limitation fixed to "dataset-mode only (all horizons…)"; station AQIs dated as
  Dec-10 examples; architecture slide gained Render/weekly bullets; references point at
  `README_LEVEL*.md` (Levels 1–3.26) + live URL.

## Regenerated artifacts (originals preserved, as before)
- `ABSTRACT/ABSTRACT_UPDATED.docx` (37 KB)
- `DOCUMENTATION/Air-DOC_UPDATED.docx` (201 KB, incl. refreshed blend chart from today's JSON)
- `PPT/Final PPT_UPDATED.pptx` (205 KB, 16 slides)

## Verification
- Generator ran clean ("Unit tests counted: 57"); ruff clean (scripts/ is in CI lint scope);
  57 unit tests pass.
- Content extraction check (18 asserts over the generated .docx/.pptx): subtitle/titles at 3.26,
  "57 unit tests", 404.4 + 365.7 present, `level318`/old RMSE/old titles/stale interval claim
  absent, Render URL + `/api/v1` present, PPT slide count still 16. **18/18 passed.**

App code unchanged this level (`LEVEL_VERSION` stays 3.25; deploying is a no-op rebuild).
