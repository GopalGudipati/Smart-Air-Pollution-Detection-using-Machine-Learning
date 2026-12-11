# Level 3.33 — Station-history accumulation infrastructure

## Motivation
Station ingest (Levels 3.19/3.30) always overwrote the previous 14-day window, so station
history could never exceed 14 days — a station-level forecaster could never be trained, and
each weekly refresh destroyed the prior segment. This level adds the accumulation half of the
pipeline (the modelling half legitimately waits for ~8+ weekly cycles).

## Changes (`forecasting/station_ingest.py`)
- `archive_previous_station_file(city, data_dir=DATA_DIR)` — copies the current
  `station_hourly_{city}.csv.gz` to `data/station_archive/station_hourly_{city}_{end-date}.csv.gz`
  (end date = max Timestamp inside the file) before it is overwritten; idempotent (an
  already-archived segment is returned untouched, never overwritten); `None` if no file exists.
  Called by `station_ingest.main()` on every run, after the fresh fetch, before writing.
- `load_station_history(city, data_dir=DATA_DIR)` — concatenates all archive segments plus the
  current file, deduplicated by (Timestamp, location_id, parameter) keeping the current file's
  value on overlaps (weekly windows overlap by design), sorted by location/time; empty frame
  with the long-format columns for unknown cities.
- Seeded archives for all 10 cities (≈1 MB total, 48–219 KB/city): each current segment archived
  as `*_2026-12-11.csv.gz`. Delhi history today: 41,396 rows / 30 locations (archive + current
  identical → deduped), 2026-11-27→12-11.

## Honest scope
- No station forecaster is trained (14 days is far too little — the original descriptive-only
  labelling stands). This level only guarantees the data stops being thrown away.
- Cadence is manual for now: `python -m forecasting.station_ingest --city <City>` per city
  (~30–40 min paced for all 10). Deliberately **not** wired into `weekly_update.ps1` yet.
- Growth ~1 MB/week of archives at the current window size.

## Verification
- New unit test (`test_archive_previous_and_load_history`): end-date naming, idempotent
  re-archive (mutation of the current file does not overwrite the archive), dedupe keeping the
  current value, empty-city behaviour. 65 tests total pass; ruff clean.
- Notebook `21_station_accumulation.ipynb` executed (idempotent archiving of all 10 cities,
  history ranges for Delhi/Mumbai).
- Docs regenerated to 3.33 (station-forecasting future items now reference the accumulation;
  content checks pass; app `/healthz` level correctly remains **3.31** — no app-code change).

## Files
- `forecasting/station_ingest.py` (archive + history loader + main hook)
- `data/station_archive/station_hourly_{10 cities}_2026-12-11.csv.gz` (seeded)
- `tests/test_aqi_features.py` (accumulation test), `notebooks/21_station_accumulation.ipynb`
- `scripts/generate_submission_docs.py` + regenerated docs, `README_LEVEL333.md`, `README.md` row
