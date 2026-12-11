# Level 3.37 — Dependency upper bounds + deprecation-warning audit

## Why
Level 3.36's pandas-3 ISO-date corruption entered through unbounded `>=` pins: a fresh
install silently moved to a new major with stricter parsing. This level caps every direct
dependency at its **tested major**, so future majors require a deliberate, test-gated bump.

| Package | Tested (venv + Docker) | New bound |
|---|---|---|
| Flask | 3.1.3 | `>=3.0,<4.0` |
| pandas | 3.1.2 | `>=2.0,<4.0` |
| numpy | 2.5.5 | `>=1.26,<3.0` |
| scikit-learn | 1.10.0 | `>=1.4,<2.0` |
| joblib | 1.6.0 | `>=1.3,<2.0` |
| catboost | 1.2.10 | `>=1.2,<2.0` |
| pyarrow | 26.0.1 | `>=15,<27.0` |
| gunicorn (Docker only) | 27.0.1 | `>=23,<28` |

Applied in `requirements.txt`, the Dockerfile's gunicorn install, and the CI light-test
install line (same majors), so local/CI/Docker/Render all resolve the tested ranges.

## Warning audit (clean)
- Full suite under `-W error::FutureWarning -W error::DeprecationWarning`: **68/68 pass, zero warnings**.
- Prospective-evaluation script under the same flags: clean (the sklearn `average` FutureWarning
  found at Level 3.28 was already fixed by passing `average=` explicitly everywhere).

## Verification
- **Docker rebuild + smoke**: image rebuilt under the new bounds (pip resolved exactly the
  tested versions above); in-container `/healthz` 200 (level 3.36), cities 200, dataset
  forecast **365.7** with interval — identical behaviour.
- Docs regenerated to 3.37 (dynamic test count 68; `/healthz` app level correctly stays **3.36**).
- No notebook this level (precedent Levels 3.32/3.36: infra-only change, verification quoted here).

## Side effect recorded honestly
Re-running the Delhi prospective evaluation during the audit refreshed
`models/level1_prospective_evaluation.json`: the Delhi station file was re-ingested at
Level 3.30 (window extended to Dec-11 11:00), so the segment is now n=394 (was 390) —
shipped acc 0.462/F1 0.407, candidate 0.365/0.359, majority 0.490. **Verdict unchanged**
(keep shipped, both metrics). Level 3.28's README keeps its as-run numbers as the historical
record; the committed JSON now holds the refreshed-segment evaluation.

## Files
- `requirements.txt`, `CODE/MODIFIED_CODE/Dockerfile`, `.github/workflows/tests.yml`
- `models/level1_prospective_evaluation.json` (refreshed segment)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL337.md`, `README.md` row
