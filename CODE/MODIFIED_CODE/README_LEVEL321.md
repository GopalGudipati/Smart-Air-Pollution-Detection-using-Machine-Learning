# Level 3.21 — Simple lookup: location + date only, system fetches everything

The homepage (`/`) and new `/lookup` page now ask for **only two things — Location and Date**.
Everything else is fetched automatically by `forecasting/lookup.py:build_lookup`:

## Source selection (always labelled on the result page)
1. **CPCB measured snapshot** if the date is inside its week (2025-12-25…2026-01-01 IST):
   city-day medians from the 15-min station parquet (local file, no network).
2. **OpenAQ measured stations** for other past dates when a key is configured:
   hourly sensors within 25 km of the city for that date (paced, nearest 8 locations,
   AQI-relevant sensors), median pollutants across stations.
3. **CAMS model archive** (past dates) or **CAMS model forecast** (future dates, next 7 days)
   via Open-Meteo — labelled as model data, never presented as measurement.
Weather (ERA5 daily means: temp/humidity/wind/pressure/rain) is fetched alongside for past dates.

## Report contents
Computed NAQI + category + dominant pollutant + advisory from the fetched pollutants;
the Level-1 ML model's predicted category from the same pollutants (PM2.5 excluded by design —
disagreements are shown honestly, e.g. Delhi 2026-01-01: computed **428 Severe** vs ML **Very Poor**);
pollutant table with units; weather cards; exact source label with station/hour counts.
Verified examples: Delhi 2026-01-01 → CPCB snapshot, 428 Severe, PM2.5 285.0, CO 1.98 mg/m³;
future dates → CAMS forecast source; bad dates → friendly error (no crash).

## Bugs found by browser QA and fixed this level
- Snapshot CO is already mg/m³ — double conversion displayed 0.0; now converted mg→µg into the
  common µg convention (display back-converts correctly: 1.98 mg/m³).
- `_level1_predict` swallowed a TypeError from CatBoost's 2-D `(n,1)` output
  (`int(pd.Series(...).iloc[0])`), silently dropping the ML line — now `np.asarray(...).ravel()[0]`,
  with a stub-model unit test. (Same bug class was fixed in `app.py` predict route at Level 1.)

## Verification
- 36 unit tests pass (new `tests/test_lookup.py`: snapshot-source preference incl. CO display,
  CAMS fallback, bad-date rejection, 2-D prediction handling — all network-mocked)
- Flask checks: home form present; snapshot-date lookup; future-date CAMS lookup; bad date error
- Real Chromium: homepage form → submit → full report screenshot (428 Severe, pollutants, weather, ML line), zero console errors
- Docker rebuilt as `smart-air-pollution:level321`, verified in-container (CPCB source, CO 1.98, ML line)
- Advanced pages unchanged and still linked (/prediction manual entry, /forecast, /live, upload/train flow)

## Files
- `forecasting/lookup.py`, `app.py` (`/` form context + `/lookup` route), `templates/lookup.html`, `templates/index.html` (hero form)
- `tests/test_lookup.py`
- Release: tagged **v1.4.0** at this level.
