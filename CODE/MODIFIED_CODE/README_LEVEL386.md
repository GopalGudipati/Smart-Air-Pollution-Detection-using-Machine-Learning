# Level 3.86 — Worldwide forecast (any place, live/OpenAQ modes)

## Change
Forecasting now works for any place on Earth in the modes whose data is
global, reusing the 3.85 coordinates helpers:
- `build_live_frame_coords(lat, lon, label)` — CAMS + weather histories by
  coordinates (parallel pair from 3.74 preserved); `build_live_frame(city)`
  is now a wrapper with identical behaviour.
- `build_openaq_frame_coords(lat, lon, label)` — OpenAQ stations via
  `fetch_locations_near` (no iso filter) + weather by coordinates, with its
  own geo-keyed disk cache; `build_openaq_frame(city)` wrapper preserves
  the legacy cache path and behaviour.
- `_run_forecast(..., coords=None)`: live/openaq branches key frames by
  `geo:{lat},{lon}` when coords are given; dataset/snapshot branches are
  untouched. Result adds a `coords` echo.
- **Routes**: forecast page gains a Place field; `?place=` on
  `/api/v1/forecast` resolves via the geocoder and routes with coords.
  Dataset/snapshot with a worldwide place are rejected honestly
  (page message / API 400 `invalid.mode`) because those pooled models and
  CPCB origins are India-trained — live (CAMS, experimental-labelled) and
  OpenAQ (measured) are the worldwide modes. The India `city` paths and
  their validation contracts are unchanged.
- `LEVEL_VERSION` → **3.86**.

## Verification
- **Tests**: API place→live routing (mocked resolver + `_run_forecast`
  asserting coords/label), place+dataset rejection (API 400 + HTML
  message, `_run_forecast` not called), `build_live_frame_coords` frame
  schema/label test; existing parallel-frame tests retargeted to the
  coords fetcher. **125 tests pass**, ruff clean.
- **Live checks (local server)**:
  - `?place=London&mode=live&horizon=24`: 200 in 1,725ms — predicted
    **76.2 Satisfactory**, place echoed (London, United Kingdom).
  - `?place=London&mode=dataset`: **400** `invalid.mode` ("India-trained;
    use live or openaq") — the only console error was that deliberate call.
  - `?place=Corris&mode=live` (Welsh village): 200 in 1,519ms — **42.7 Good**.
  - Forecast page Place field present; intro mentions worldwide modes.
- Docs regenerated to 3.86 (125-test dynamic count).

## Files
- `forecasting/live_forecast.py`, `forecasting/openaq.py` (coords builders)
- `app.py` (_run_forecast coords, both forecast routes, level bump)
- `templates/forecast.html` (Place field), `tests/test_api.py`, `tests/test_live_fetch.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL386.md`, `README.md` row
