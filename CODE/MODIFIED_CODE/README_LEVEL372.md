# Level 3.72 — Detect numeric inputs + full re-audit on current build

## Audit (evidence first)
- **/live performance trace** (reload): 0 long tasks (>50ms), max task
  42.7ms, FunctionCall max 28ms — Leaflet/clustering init is healthy; no
  client perf fix needed (home trace at 3.69 was likewise clean).
- **Lighthouse re-audit of all 5 remaining pages** on the current build
  (post-layout 3.68, mobile-header 3.69, print 3.70, SWR 3.71):
  home, lookup, detect, forecast, live each **100 accessibility /
  100 best-practices / 100 SEO**, zero failures.

## Change
- Detect (prediction) pollutant fields: `type="text"` → `type="number"`
  with `min="0" step="any" inputmode="decimal"` on all 11 inputs. Browsers
  now enforce non-negative numeric entry and mobile keyboards show a numeric
  pad; the server-side float parsing + error message path is unchanged and
  still authoritative. CSS already styled `input[type="number"]` (3.54).
- `LEVEL_VERSION` → **3.72**.

## Verification
- **Tests**: new `test_detect_numeric_inputs` (exactly 11 number inputs with
  the attributes, zero text inputs in prediction.html); level assert → 3.72.
  **105 tests pass**, ruff clean.
- **Browser QA (local)**: `/prediction` shows 11 number inputs (sample:
  min=0, step=any, inputMode=decimal), 0 text inputs; submitting a full
  pollutant row predicts "Poor (confidence 63.0%)" end-to-end; zero console
  errors.
- Docs regenerated to 3.72 (105-test dynamic count).

## Files
- `templates/prediction.html`, `app.py` (level bump/docstring)
- `tests/test_api.py`, `scripts/generate_submission_docs.py` + regenerated docs
- `README_LEVEL372.md` (this file), `README.md` row
