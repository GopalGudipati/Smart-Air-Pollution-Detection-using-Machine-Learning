# Level 3.66 — Unwanted pipeline UI removed (Upload/View/Preprocess/Model, Export CSV, Refresh)

User-requested declutter: the step-by-step Level-1 training flow duplicated what
Detect (/prediction) does in one form, and two secondary buttons added clutter.

## Removed
- **Pages/templates**: `load.html`, `view.html`, `preprocess.html`, `model.html`.
- **Routes**: `/load`, `/view`, `/preprocess`, `/model` (now friendly 404s);
  sitemap entries for them deleted (sitemap now lists the 5 remaining pages).
- **Nav**: Upload/View/Preprocess/Model entries gone — nav is now
  Home · Lookup · Detect · Forecast · Live Dashboard (+ dark-mode toggle, kept).
- **Homepage**: the "Train your own detector" card (with step links) replaced by
  a slim Machine-readable API card (API routes themselves unchanged).
- **Session/upload machinery**: `_session_state`, `_SESSION_STATES` (bounded
  per-visitor dicts), session secret/cookie config, `ALGO_BY_INT`,
  `_evict_cached_model`, `METRICS_FILE`, and the ml_pipeline imports only the
  flow used (`preprocess_dataframe`, `time_split`, `train_and_evaluate`).
  `load_saved_pipeline()` now loads the saved file only
  (`last_model.joblib` if present, else committed `model.joblib`).
- **Export CSV**: button, form branch and CSV generation in `/forecast` deleted
  (meta description updated). The JSON API forecast is unaffected.
- **Refresh live data**: button and the `?refresh=1` handling in `/live`
  deleted (30-min caches expire naturally).
- **Tests**: `tests/test_e2e_flow.py` deleted (it tested only this flow);
  `TestSessionIsolation` class deleted; route sweep trimmed to remaining pages.
- Kept deliberately: the 16 MB POST body cap + friendly 413 (now retargeted at
  any oversize POST, rendered via the lookup page — it guards the remaining
  form endpoints on the 512 MB worker).

## Verification
- **Tests**: new `test_pipeline_pages_and_extra_buttons_removed` (404s, deleted
  templates, nav labels, no Export/Refresh strings, sitemap exclusions);
  413 test retargeted to `/prediction`; level assert → 3.66.
  **99 tests pass**, ruff clean. (One mid-change 500 from the block-cut
  swallowing `_HOME_TOP_CACHE = None` was caught by the suite and restored.)
- **Browser QA (local)**: nav renders exactly [Home, Lookup, Detect, Forecast,
  Live Dashboard] with the toggle; forecast page buttons are only
  [toggle, Forecast]; `/load` shows the friendly "Page not found" page.
  Screenshot inspected — decluttered header, API card in place of Train card.
- Docs regenerated to 3.66 (99-test dynamic count).

## Files
- Deleted: `templates/{load,view,preprocess,model}.html`, `tests/test_e2e_flow.py`
- `app.py` (routes/session/export/refresh removal, sitemap, level bump),
  `templates/{base,index,forecast,live}.html`, `render.yaml` (HSTS gate comment)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL366.md` (this file), `README.md` row
