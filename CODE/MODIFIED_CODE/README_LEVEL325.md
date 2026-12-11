# Level 3.25 — Per-visitor session state for the upload flow

## The problem
Levels 1–3.24 kept the upload→preprocess→train flow in one module-global `STATE` dict
(`app.py`). Every visitor shared it: user A's uploaded CSV appeared on user B's `/view`,
B's preprocess overwrote A's splits, and the "session pipeline" fallback in
`load_saved_pipeline()` was whichever visitor trained last (in practice dead code, since
the committed `model.joblib` file always took precedence).

## What changed
- `_session_state(create=True)` — server-side per-visitor dict keyed by an unguessable
  `uuid4` token in Flask's signed session cookie (`HttpOnly`, `SameSite=Lax`, `Path=/`;
  the cookie carries only `{"sid": token}`, never data). `create=False` (read paths)
  returns a throwaway `{}` for cookie-less visitors without minting one; outside a
  request context it also returns `{}` instead of raising.
- `/load`, `/view`, `/preprocess`, `/model` now read/write only the caller's dict.
- `load_saved_pipeline()`: **session pipeline first** (this visitor's fresh `/model`
  result), then the saved file (`last_model.joblib` → committed `model.joblib`) through
  the bounded cache. Stateless API clients are unaffected (no cookie → file fallback).
- Bounds & lifecycle: at most `_MAX_SESSIONS = 8` live dicts, oldest evicted (512 MB
  worker); in-memory only, so restarts clear uploads — as the old global did — while
  predictions keep working from the committed model file.
- Secret key: `FLASK_SECRET_KEY` env if set, else a per-process random — correct for the
  single-worker Gunicorn deployment (`Dockerfile` runs 1 worker × 8 threads; threads
  share the dict under the GIL, same concurrency model as the old global).
- `/model` still writes `models/last_model.joblib` (the shared fallback model for
  visitors who never train) — that file-level sharing is the original demo design and is
  deliberately unchanged; uploads/splits/session pipelines are now private.

## Verification
- **Tests** (`tests/test_api.py::TestSessionIsolation`, 5 new; 57 total pass, ruff clean):
  two test-clients uploading different CSVs each see only their own on `/view`; no-context
  calls return `{}`; session pipeline beats the saved file and drives the real
  `/prediction` page; the 9th session evicts the oldest.
- **Real HTTP smoke** (local server, separate cookie jars): A uploads → A's `/view` shows
  A's marker, B's `/view` does not; B uploads → each sees only their own; fresh visitor's
  `/api/v1/predict` still returns the saved model's category.
- **Notebook**: `notebooks/16_session_isolation.ipynb` executed (isolation booleans,
  stub-pipeline prediction, bound `(8, oldest evicted, newest kept)`).

## Files
- `app.py` — `_session_state`, `_SESSION_STATES/_MAX_SESSIONS`, secret-key/session-cookie config, session-aware `load_saved_pipeline`, routes rewired, `LEVEL_VERSION = "3.25"`
- `tests/test_api.py` — `TestSessionIsolation` + level assert bump
- `notebooks/16_session_isolation.ipynb`, `README_LEVEL325.md` (this file), `README.md` (3.25 row)

## Notes / limitations
- In-memory per-process state: horizontal scaling (>1 worker) would need a shared store
  (Redis/DB) — out of scope for the single-worker free-tier deployment.
- `README_LEVEL324.md` documented this global-STATE sharing as a known limitation; superseded by this level.
