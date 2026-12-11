# Level 3.31 — Prediction intervals for OpenAQ-mode forecasts

## Change
Extends Level 3.29: `_run_forecast()` now attaches the 80% extended-quantile interval
(raw q10/q90 widened to the blended point) for **OpenAQ origins** too, at all horizons,
in `/forecast` and `GET /api/v1/forecast`. Intervals now cover all three measured origins
(dataset / snapshot / OpenAQ). **Live (CAMS) origins remain interval-free** — CAMS is itself
a model, so an interval there would quantify model-on-model uncertainty and mislead.

Caveat (in the displayed note, mirroring snapshot): quoted coverage is dataset-origin
future-segment evidence; OpenAQ-origin coverage is not prospectively validated, and
extended-quantile segment coverage is in-sample (trained incl. OpenAQ segments).

Also probed first (upstream unchanged): CPCB snapshot re-downloaded 2026-12-11 is still the
2025-12-25→2026-01-01 week (360,487 rows, 543 stations) — no snapshot refresh available.

## Probe (Delhi OpenAQ origin, current AQI 377 at probe time)
+1h 372.9 ∈ [331.4, 400.5] · +24h 343.6 ∈ [266.8, 387.9] · +72h 352.9 ∈ [199.3, 383.2] ·
+168h 350.7 ∈ [226.0, 425.3] (extended point models in the probe; the app's OpenAQ mode
serves the base point model with extended quantiles — notebook run: +24h point 359.9,
same interval [266.8, 387.9], bracketing). All finite, ordered, bracketing.

## Verification
- **Regression**: dataset +24h unchanged (365.7, [328.4, 439.1]); snapshot +24h unchanged
  (404.4, [238.1, 459.1] + caveat) — notebook cell 2 in one process confirms all three.
- **Tests**: new `test_openaq_mode_gets_interval` (stubbed `_run_forecast` OpenAQ path;
  interval (250.0, 350.0) + "OpenAQ origin:" caveat asserted). 64 total pass; ruff clean.
  (Fixture note: non-snapshot modes load the *base* point model — only snapshot prefers
  the extended point model; quantiles prefer extended in every mode.)
- **Docs regenerated** to 3.31 (intervals dataset+snapshot+OpenAQ; live exclusion rationale;
  dynamic test count 64; 7/7 content checks; `/healthz` level in docs = app `3.31`).
- **Notebook**: `notebooks/20_openaq_intervals.ipynb` executed against the live OpenAQ origin.

## Files
- `app.py` — interval mode condition + OpenAQ caveat branch, API docstring, `LEVEL_VERSION = "3.31"`
- `tests/test_api.py` — OpenAQ interval integration test + healthz assert
- `scripts/generate_submission_docs.py` + regenerated `ABSTRACT/DOCUMENTATION/PPT/*_UPDATED.*`
- `notebooks/20_openaq_intervals.ipynb`, `README_LEVEL331.md` (this file), `README.md` (3.31 row)
