# Level 3.76 — Post-declutter sweep (ops files + docs prose)

## Sweep results
Grepped every operational surface for references to the routes/features
deleted at 3.66 (`/load`, `/view`, `/preprocess`, `/model`, Export CSV,
Refresh, session uploads, the deleted e2e test):
- **Clean already**: `scripts/weekly_update.ps1`, `Dockerfile`,
  `.github/workflows/*.yml`, `render.yaml`, `DEPLOY.md` route references,
  `app.py`/`forecasting/` operational code, templates (3.66 guard test).
  The weekly automation therefore needs no changes for its first scheduled
  run (Mon 2026-12-14 07:00): it runs ingest → pooled retrain → evaluate →
  tests → push, none of which touched the removed pages.
- **Stale present-tense prose fixed** in `scripts/generate_submission_docs.py`:
  scope line ("upload-based Level-1 flow"), architecture cell ("CSV export",
  "per-visitor session state for uploads"), inputs/outputs ("validated CSV
  uploads", "CSV downloads"), test-coverage list ("session isolation",
  "end-to-end upload→preprocess→train→predict flow"), PPT lines ("uploads
  isolated per visitor via session cookies", "E2E upload flow").
  Historical descriptions (the original base-paper implementation, past
  level rows in README) intentionally kept accurate-as-history.
- **Dated docker example tags** `level345` → `latest` in the docs generator
  and `DEPLOY.md` (stops the tag going stale every level).

## Verification
- **Tests**: new `test_ops_files_have_no_removed_route_refs` — word-boundary
  regex scan of weekly script, Dockerfile, both CI workflows, render.yaml
  and DEPLOY.md for `/load|/view|/preprocess|/model` route refs (the
  lookarounds keep `/models/...` paths from false-positiving), plus
  generator checks for the two removed stale phrases. Level assert → 3.76.
  **111 tests pass**, ruff clean.
- Submission docs regenerated (prose above flows into ABSTRACT/DOC/PPT;
  111-test dynamic count).

## Files
- `scripts/generate_submission_docs.py` (prose + tags), `DEPLOY.md` (tags)
- `app.py` (level bump/docstring), `tests/test_api.py`
- Regenerated docs, `README_LEVEL376.md` (this file), `README.md` row
