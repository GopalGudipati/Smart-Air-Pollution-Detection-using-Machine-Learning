# Level 3.49 — All-cities forecast gate: audit + city-blind evaluation passed

## Audit of the hourly training source (`data/cpcb-aqi.csv.gz`, station-day wide format)
- 562,878 station-days, **248 cities**, 2017-01-01 → 2023-12-31, no date NaTs.
- Depth per city: ≥300 station-days: **206 cities** · ≥1,000: **131 cities** · ≥3,000: 26.
  (Delhi 81,148 station-days/39 stations is the deepest; the current 10 forecast cities
  are all in the top tier.) The committed derived dataset only ever used 10 of them.
- Snapshot parquet has **no lat/lon**, but carries measured meteorology per station-hour
  (AT °C, RH %, WS m/s, WD°, RF mm, BP mmHg) — usable as forecast weather for snapshot
  origins of non-coordinate cities (unit conversions: WS→km/h ×3.6, BP→hPa ×1.33322).
- Coordinates for weather/OpenAQ/CAMS fallbacks can be obtained keylessly: Open-Meteo
  geocoding returned IN-country hits for Agartala (23.836, 91.279), Yamunanagar,
  Noida and Gurugram in probes.

## Gate evaluation (`forecasting/forecast_cityblind_evaluation.py`, rule fixed beforehand)
Identical CatBoost regressors **without the City feature** on the current 10-city dataset,
same time split. Deploy/expand only if +24h RMSE ratio ≤1.03 and every horizon ≤1.05:

| Horizon | Shipped RMSE | City-blind RMSE | Ratio |
|---|---|---|---|
| +1h | 17.2 | 17.1 | 0.997 |
| +24h | 38.3 | 38.9 | 1.014 |
| +72h | 46.2 | 47.4 | 1.028 |
| +168h | 50.1 | 52.0 | 1.038 |

**Verdict: proceed_to_all_cities_expansion** — city-blind forecasting costs ≤4% RMSE at
long horizons (and wins at +1h), the same pattern as detection (Level 3.48): the City
feature was mostly memorised priors, while lag/rolling/weather dynamics carry the signal.

## Planned Level 3.50 (next, sized by this audit)
1. Geocode qualifying cities (≥1,000 station-days → 131) into a committed coords supplement.
2. Rebuild city-hourly training data for those cities (existing `data.build_dataset`
   is already city-parameterized; weather via the supplemented coords).
3. Retrain pooled city-blind point + quantile models (all horizons, extended grid incl.
   snapshot week + OpenAQ segment), backing up the city-aware models.
4. Serve dataset mode from per-city trailing-window files (memory-safe on 512 MB);
   snapshot mode for all 283 snapshot cities via snapshot-derived weather;
   mode-aware city validation in HTML/API. Live/OpenAQ modes stay coordinate-cities-only.

## Files
- `forecasting/forecast_cityblind_evaluation.py`, `models_forecast/forecast_cityblind_evaluation.json`
- `scripts/generate_submission_docs.py` + regenerated docs (ranges → 3.49; app level stays **3.48**)
- `README_LEVEL349.md` (this file), `README.md` row

No behaviour change this level; no models saved by the gate script (the pooled retrain in
3.50 supersedes it). Audit/geocode probes were one-off local scripts; their results are
recorded above.
