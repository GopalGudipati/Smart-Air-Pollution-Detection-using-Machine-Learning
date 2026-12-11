# Level 3.91 — US EPA AQI alongside NAQI on worldwide results

## Change
Worldwide lookup results now also carry the **US EPA AQI** (the local
standard for most non-Indian users), computed by the new
`forecasting/aqi_us.py`:
- Breakpoints verified against the Federal Register Appendix G table,
  including the **May-2024 PM2.5 revision** (Good tops at 9.0 µg/m³;
  Hazardous is one 301–500 segment per pollutant).
- EPA truncation before lookup (PM2.5 → 0.1 µg/m³, PM10/SO2/NO2 → integers,
  CO → 0.1 ppm, O3 → 0.001 ppm), piecewise-linear sub-indices, dominant
  pollutant = max sub-index, capped at 500.
- µg/m³ → EPA-unit conversions at 25 °C (CO ÷1145.7 → ppm, NO2 ÷1.8818 →
  ppb, SO2 ÷2.620 → ppb, O3 ÷1963 → ppm); NH3 has no EPA breakpoint (ignored).
- Honest simplifications documented in the module: daily medians feed the
  pollutant-specific averaging-period bands (indicative, not regulatory),
  and O3 above 0.200 ppm extrapolates the top segment capped at 500
  (EPA defers to 1-hour O3 there).
- Wired via `_result_from_fetched(include_us=True)` on the global path only
  (India results unchanged); shown on the lookup page as
  "US EPA AQI: 38 — Good (dominant PM2.5; from daily medians, indicative)"
  and in the API payload (`us_aqi/us_category/us_dominant`).
- `LEVEL_VERSION` → **3.91**.

## Verification
- **Tests**: new `tests/test_us_aqi.py` — all six 2024 PM2.5 band edges
  (9.0→50 Good … 325.4→500 Hazardous), mid-band interpolation (20→71),
  truncation (9.09→9.0 Good/50), PM10/CO/NO2 conversions and dominant
  selection, no-pollutant Nones; global lookup test asserts us_aqi=124
  for PM2.5 45. **135 tests pass**, ruff clean.
- **Live check (local)**: London 2026-01-01 — NAQI 44 Good vs US AQI
  **38 Good (dominant PM2.5)** in both API and HTML; zero console errors.
- Docs regenerated to 3.91 (135-test dynamic count).

## Files
- New: `forecasting/aqi_us.py`, `tests/test_us_aqi.py`
- `forecasting/lookup.py` (include_us), `templates/lookup.html` (US AQI line)
- `app.py` (level bump/docstring), `tests/test_api.py`, `tests/test_lookup.py`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL391.md`, `README.md` row
