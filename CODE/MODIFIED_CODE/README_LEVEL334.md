# Level 3.34 — Station refresh wired into the weekly cycle

## Change (`scripts/weekly_update.ps1`)
New station step between the OpenAQ segment ingest and the extended retrain:
- Re-ingests per-location series for all 10 cities (or the `-Cities` subset when given),
  via `python -m forecasting.station_ingest --city <City>`; each run archives the previous
  segment first (Level 3.33), so history accumulates week over week toward a future
  station-level forecaster.
- **Per-city failures are warnings, never fatal**: a city's outage logs a WARNING and the
  cycle continues to retrain/tests/push; all failures are summarised at the end of the step.
- New `-SkipStations` switch (mirrors `-SkipIngest`) for fast model-only cycles.
  Adds ~30–40 min of paced OpenAQ calls to a full run (shared free-tier budget, paced in
  `forecasting/openaq.py` with retry/backoff as everywhere else).
- Header docs updated (synopsis, notes, budget warning).

## Verification
- PowerShell parser check: **parse OK** under Windows PowerShell 5.1.
- Live single-city run of the exact loop body (Hyderabad, smallest set): previous segment
  archived idempotently (`station_hourly_Hyderabad_2026-12-11.csv.gz` returned untouched —
  same end-date as the seed), fresh ingest written (288h, median IQR 18.8, exit 0), updated
  `station_hourly_Hyderabad.csv.gz` + `station_analysis_Hyderabad.json` committed.
- Docs regenerated to 3.34 (weekly-cycle texts now include station history; `/healthz` app
  level correctly stays **3.31**; content checks pass).

## Explicitly not done
The Task Scheduler entry from the script header (`SmartAirPollutionWeekly`, Mondays,
`-Push`) was **not** created: it would commit and push retrained models unattended.
Enable it only on explicit instruction (`schtasks /create ...` per the header, or ask and
it will be created + verified with `schtasks /query`).

## Files
- `scripts/weekly_update.ps1` (station step + `-SkipStations` + header docs)
- `data/station_hourly_Hyderabad.csv.gz`, `data/station_analysis_Hyderabad.json` (live loop verification)
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL334.md`, `README.md` row
