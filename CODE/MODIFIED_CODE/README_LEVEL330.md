# Level 3.30 — All-city station data + multi-city prospective Level-1 check

## What changed
Level 3.19 preserved per-location OpenAQ series for **Delhi only**, so `/live`'s
station-extremes card existed for one city. This level runs the existing
`forecasting/station_ingest.py` for all 10 forecast cities (≤30 locations/city, 14-day
window, paced OpenAQ client; Delhi refreshed to the same window):

| City | Locations | Median within-city hourly IQR (AQI) | Top station (≥24h) |
|---|---|---|---|
| Delhi | 30 | 74.1 | GK1 (Oberoi Terrace), mean PM2.5 235.9 |
| Mumbai | 30 | 44.2 | Mumbai (274h), 93.8 |
| Bengaluru | 11 | 28.0 | Hombegowda Nagar, 61.5 |
| Hyderabad | 10 | 18.8 | Zoo Park, 45.8 |
| Chennai | 9 | 24.5 | Kodungaiyur, 52.2 |
| Kolkata | 13 | 39.4 | Ghusuri Howrah, 114.4 |
| Pune | 14 | 65.0 | Bhumkar Nagar, 106.7 |
| Ahmedabad | 12 | 31.8 | Phase-4 GIDC Vatva, 69.8 |
| Lucknow | 6 | 80.8 | Central School, 99.3 |
| Patna | 7 | 48.8 | IGSC Planetarium, 101.7 |

142 locations total; `/live` already reads `station_analysis_{city}.json` per selected
city, so every city now gets its station-extremes card with no app change.

**Ranking bug fixed**: `analyse_station_hourly` ranked by mean PM2.5 with no minimum-hours
filter — Chennai's first analysis topped the list with a station having **1 hour** of data.
Ranking now requires ≥24h when any station qualifies (fallback: all stations, preserving
short synthetic windows). Chennai's top station became Kodungaiyur (283h). All analysis
JSONs were regenerated from the stored long files (no re-ingest).

## Multi-city prospective Level-1 evaluation (confirmatory)
`station_day_frame` generalized to use each file's `city` column (fallback: Delhi), and
`level1_prospective_evaluation.py --multicity` pools all `station_hourly_*.csv.gz` files
under the **same pre-registered rule** as Level 3.28 (deploy candidate only if accuracy AND
macro-F1 both beat shipped by ≥0.02):

| Segment | n (station-days) | Shipped acc / F1 | Candidate acc / F1 | Verdict |
|---|---|---|---|---|
| Delhi only (3.28) | 390 | 0.464 / 0.371 | 0.356 / 0.314 | keep shipped |
| **All 10 cities (3.30)** | **1,761** (141 locations) | **0.720 / 0.595** | 0.683 / 0.541 | **keep shipped** |

Pooled majority baseline 0.483; model agreement 0.876. The candidate fails the rule again,
now on 4.5× the rows across 10 cities (its Very-Poor F1 collapses to 0.17 vs shipped 0.42).
Per-city shipped accuracy ranges 0.427 (Patna) to 0.887 (Hyderabad) — Delhi (0.462) and
Patna winter station-days are the hardest partial-pollutant regimes. **No deployment change.**

## Verification
- Ingest: 10/10 cities completed via the paced client (no failures); analysis JSONs regenerated.
- Tests: 63 pass (new: city-column handling in `station_day_frame`, ≥24h ranking rule);
  Delhi single-city evaluation reproduces byte-identical JSON after the refactor; ruff clean.
- Docs regenerated (ranges → 3.30; all-city station text; dynamic count 63; 7/7 content checks;
  `/healthz` level correctly stays **3.29** in the docs — app code unchanged this level).
- Notebook `19_all_city_stations.ipynb` executed (station table, per-city accuracy, verdict).

## Files
- `data/station_hourly_{10 cities}.csv.gz`, `data/station_analysis_{10 cities}.json` (new/refreshed)
- `forecasting/station_ingest.py` (ranking fix), `forecasting/level1_prospective_evaluation.py` (city column + `--multicity`)
- `models/level1_prospective_multicity_evaluation.json`
- `tests/test_level1_prospective.py`, `tests/test_aqi_features.py` (new tests)
- `scripts/generate_submission_docs.py` + regenerated docs, `notebooks/19_all_city_stations.ipynb`
- `README_LEVEL330.md` (this file), `README.md` (3.30 row)
