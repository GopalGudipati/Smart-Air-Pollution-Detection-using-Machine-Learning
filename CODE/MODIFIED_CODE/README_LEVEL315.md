# Level 3.15 — Lint enforcement + visual QA fixes

## A. Ruff lint (now in CI)
- Config `pyproject.toml`: selected rules E4/E7/E9/F/I, line-length 120, target py312.
  BLE001 (blind except) is deliberately not selected — broad excepts at HTTP/API boundaries
  are intentional (each converts failures to user-facing messages/fallbacks); see config comment.
- First run found **65 issues** under ruff's full default set; autofixed 14, then manually fixed
  the rest that matter: unused imports (`ALGO_NAMES`, pandas, numpy, f1_score, docx Pt),
  import sorting (I001), a lambda assignment (E731→def), semicolon statements in the docs
  generator (ruff-format), an unused variable (F841), and a confusing self-assignment loop in
  `aqi.sub_index` rewritten with explicit `prev_c`/`band_lo`/`band_hi` (boundary tests guard it).
- Result: `ruff check app.py aqi.py ml_pipeline.py train.py forecasting tests scripts` → **All checks passed** (ruff 0.17.6, pinned in CI).
- CI: new `lint` job in `.github/workflows/tests.yml` alongside the existing test job (light deps unchanged).

## B. Visual QA in a real browser (first time pages were actually looked at)
Drove the running app in the in-app Chromium browser (screenshots + console check, 0 console errors on all pages):
- `/forecast`: form, result card (365.7 + interval), SVG chart with dashed forecast connector, ranked multi-city table, last-24 table — all render correctly.
- `/live`: current-condition cards, CAMS 7-day chart, all-cities table, OpenAQ fresh-station table, CPCB snapshot table — all render; Leaflet map tiles+markers load (grey in full-page capture was a resize artifact, confirmed at viewport size).
- `/` home: renders with Forecast/Live nav links.

**Fixes from QA:**
1. `/forecast` heading/intro were stale ("Level 2 / 3.5", OpenAQ mode unmentioned) → updated text.
2. `/prediction` inputs were near-transparent over the photo background → solid high-contrast input CSS; nav gained Forecast/Live links (were missing on that legacy template).
3. `/live` map initially cropped southern cities (fixed centre/zoom) → `fitBounds` over all markers; re-screenshot confirms all 10 cities visible.
Note: with `FLASK_DEBUG=0` Jinja caches templates — restart the server after template edits (this initially masked fix #2 during QA).

## C. Verification
- `python -m unittest discover -s tests` → **28 tests OK** (aqi refactor guarded by boundary tests)
- Local ruff check identical to CI → clean
- Docker rebuilt as `smart-air-pollution:level315` and verified in-container
  (prediction contrast CSS + nav, updated forecast heading served)

## Files
- `pyproject.toml`, `.github/workflows/tests.yml` (lint job)
- `aqi.py` (loop refactor), `forecasting/openaq.py` (lambda→def), import cleanups via ruff --fix
- `templates/forecast.html` (heading/intro), `templates/prediction.html` (contrast CSS + nav), `templates/live.html` (fitBounds)
- `scripts/generate_submission_docs.py` (ruff-formatted)
