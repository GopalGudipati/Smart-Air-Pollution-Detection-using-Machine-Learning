# Level 3.36 — End-to-end upload-flow tests + pandas-3 ISO-date bug fix

## Why
`/preprocess` and `/model` were the only routes with zero automated coverage — and the
Level-3.25 session rewiring touched exactly those paths. The first end-to-end test of the
flow immediately caught a real production bug.

## Bug found & fixed: ISO dates corrupt under pandas 3
`ml_pipeline.add_features` parsed dates with `pd.to_datetime(..., dayfirst=True)`. Under
pandas 2 (which produced the shipped `preprocessed_v2.csv`) ISO `YYYY-MM-DD` strings parse
leniently, but pandas 3's strict inference with `dayfirst=True` **swaps month/day for
dd ≤ 12 and coerces dd > 12 to NaT** — silently dropping 216/360 synthetic rows in the new
test and misdating the rest. `requirements.txt` allows `pandas>=2.0` unbounded, so any fresh
install (including the Render image) would hit this on upload-preprocess and retrain paths.
Fix: parse with `format="ISO8601"` first; only non-ISO strings (e.g. DD/MM/YYYY) fall back
to `dayfirst=True`. Shipped artifacts are unaffected (they were produced under lenient
parsing = the same correct dates); no retrain needed. Regression test in
`test_aqi_features` covers ISO strictness (incl. swapped-month traps) and the slash fallback.

## Tests added (`tests/test_e2e_flow.py`, 3 new tests → 68 total)
- **Full flow in one session**: synthetic 3-city × 120-day CSV (deterministic) →
  `/load` (360 rows) → `/view` → `/preprocess` (kept 360/360, time split) → `/model`
  (Logistic Regression, saved) → `/prediction` (session pipeline), plus a fresh-visitor
  prediction proving the saved-file fallback. The routes write `metrics.json`,
  `last_model.joblib` and `preprocessed_v2.csv`; the test backs all three up byte-for-byte
  and restores them in `finally` (verified: working tree untouched after the run).
- **Session refusal**: a visitor who never uploaded is refused by `/preprocess` and `/model`.

## Also
- `LEVEL_VERSION` → **3.36** (app behaviour fix); docs regenerated to 3.36 (test count 68,
  E2E coverage mentioned; content checks pass).
- No notebook this level by design (precedent Level 3.32): the executable E2E test *is* the
  demonstration, and a notebook version would need the same artifact backup/restore dance.

## Files
- `ml_pipeline.py` (ISO8601-first date parsing), `app.py` (level bump)
- `tests/test_e2e_flow.py` (new), `tests/test_aqi_features.py` (date regression), `tests/test_api.py` (level assert)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL336.md`, `README.md` row
