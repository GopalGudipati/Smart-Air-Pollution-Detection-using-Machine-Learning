# Level 3.29 — Prediction intervals for snapshot-mode forecasts

## Change
80% CatBoost-quantile intervals (raw q10/q90 widened to include the blended point) were
previously computed only for `dataset` origins. `_run_forecast()` now also attaches them for
**snapshot** origins — the preferred measured mode — at all horizons (1/24/72/168h), in both
`/forecast` (HTML) and `GET /api/v1/forecast`. Quantile models are the extended ones (already
preferred by path when present). Live (CAMS, experimental) and OpenAQ origins remain
interval-free by design.

**Honesty caveat (baked into the displayed note):** quoted coverage (76–80% at +24h, shipped-regime
quantiles on dataset-origin future segments) is *not* prospective evidence for snapshot origins.
The extended quantiles' snapshot-week coverage (0.82, `quantile_evaluation_extended.json`) is
in-sample — those rows were in training. The snapshot note therefore reads (truncated):
"Snapshot origin: Extended quantiles … Coverage reference is from dataset-origin future segments;
snapshot-origin coverage is not prospectively validated (… in-sample)."

## Probe before shipping (Delhi snapshot origin, current AQI 429)
| Horizon | Blended point | Interval | Width |
|---|---|---|---|
| +1h | 426.6 | [414.1, 445.2] | 31.1 |
| +24h | 404.4 | [238.1, 459.1] | 221.1 |
| +72h | 350.7 | [167.1, 407.1] | 240.0 |
| +168h | 374.2 | [185.7, 415.5] | 229.8 |

All bracket the point, ordered and finite. The ≥24h widths are large because the origin is an
extreme-winter regime — the interval honestly says the 1–7 day path is uncertain there; the
dataset-origin +24h interval at the same time is [328.4, 439.1] around 365.7.

## Verification
- **Dataset-mode regression**: Delhi +24h still 365.7 with interval [328.4, 439.1] and the
  identical note — the change only widens the mode condition (`dataset` → `dataset|snapshot`,
  horizon tuple → `FORECAST_HORIZONS`).
- **Tests**: new `test_snapshot_mode_gets_interval` runs the real `_run_forecast` snapshot path
  with stub point/q10/q90 models (point 300, quantiles 250/350, current 200 → blended 250,
  interval (250.0, 350.0), caveat asserted). 61 total pass; ruff clean.
- **Submission docs regenerated** to match (generator texts: intervals dataset+snapshot origins,
  Level-1 candidate future item corrected to the Level-3.28 rejection, ranges → 3.29, dynamic
  test count now 61; 7/7 content checks).
- **Notebook**: `notebooks/18_snapshot_intervals.ipynb` executed (all-horizon snapshot intervals).

## Files
- `app.py` — interval condition + snapshot caveat note, API docstring, `LEVEL_VERSION = "3.29"`
- `tests/test_api.py` — snapshot-interval integration test + level assert
- `scripts/generate_submission_docs.py` + regenerated `ABSTRACT/DOCUMENTATION/PPT/*_UPDATED.*`
- `notebooks/18_snapshot_intervals.ipynb`, `README_LEVEL329.md` (this file), `README.md` (3.29 row)
