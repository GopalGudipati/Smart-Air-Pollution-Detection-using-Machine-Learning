# Level 3.19 — Station-level analysis (within-city spread the city median hides)

## What was built
`forecasting/station_ingest.py` fetches **per-location** hourly series from OpenAQ (same paced,
freshness-filtered client; AQI-relevant sensors only) instead of aggregating to a city median,
preserves them long-format (`data/station_hourly_{city}.csv.gz`), aggregates per location-hour
(median pollutants → NAQI), and summarises station rankings + hourly cross-station spread
(`data/station_analysis_{city}.json`).

## Verified run (Delhi, 2026-11-26…12-10, 30 locations, 336 hours)
- **Median within-city hourly IQR(AQI) = 78.0 points** (mean IQR in JSON) — at a typical hour, Delhi stations span ~78 AQI points between quartiles; the city-median products used everywhere else hide this entirely.
- Top stations by fortnight-mean PM2.5: **GK1 (Oberoi Terrace) 235.6** (mean AQI 377) · Anand Lok 227.2 (372) · Sirifort CPCB 193.7 (342) · Air Check 185.9 (333) · New Delhi 166.3 (315).
- Caveat: OpenAQ mixes official (CPCB/DPCC/IMD/IITM) and low-cost/private sensors — rankings blend sensor classes; read as exposure-hotspot screening, not regulatory comparison.
- 14 days cannot train station-level forecasters (documented in the analysis JSON `note`); this level is descriptive by design.

## App
`/live` gained a **Station extremes** card (shown when `data/station_analysis_{city}.json` exists):
locations/hours/range, median within-city IQR, and the top-5 stations by mean PM2.5.
Verified in-app (GK1 row + IQR 78.0 present) and in Docker (`level319`, card served from the baked-in JSON even without an OpenAQ key in the container).

## Docs regenerated
Generator narrative updated (levels range → 3.19, §6.6 station-analysis sentence with the IQR figure,
PPT live-slide bullet) and documents regenerated + reopen-verified (docx 105 paragraphs/6 tables with
"78 AQI" present; pptx 16 slides with the station-extremes bullet; test count read dynamically = 32).

## Verification
- 32/32 unit tests pass (new: per-location-hour aggregation + ranking on synthetic rows)
- Ruff clean on all touched files; Docker `level319` built and run-verified

## Files
- `forecasting/station_ingest.py`, `data/station_hourly_Delhi.csv.gz`, `data/station_analysis_Delhi.json`
- `app.py` + `templates/live.html` (station extremes card)
- `tests/test_aqi_features.py` (+TestStationAggregate), regenerated `Air-DOC_UPDATED.docx` / `Final PPT_UPDATED.pptx` / `ABSTRACT_UPDATED.docx`
- `scripts/generate_submission_docs.py` (narrative updates)
