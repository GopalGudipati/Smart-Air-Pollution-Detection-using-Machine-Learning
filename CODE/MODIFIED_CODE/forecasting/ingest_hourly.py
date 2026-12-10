"""Level-3.5 hourly ingestion job (run hourly via Task Scheduler/cron).

    python -m forecasting.ingest_hourly                 # load cached snapshot, build hourly table
    python -m forecasting.ingest_hourly --refresh-snapshot   # re-download CPCB snapshot parquet first
    python -m forecasting.ingest_hourly --validate-cams Delhi Mumbai

Writes:
    data/hourly_snapshot_extended.csv.gz   city-hour measured AQI + ERA5 weather (10 cities)
    data/ingest_log.json                   fetched_at, source range, rows/city, CAMS validation if asked

Re-running replaces the extended table from the current snapshot file
(the snapshot is a fixed week until the upstream repo publishes a new one;
the job is shaped so a future live CPCB/OpenAQ feed can write the same schema).
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from forecasting import live as live_mod
from forecasting.cities import FORECAST_CITIES
from forecasting.data import fetch_weather_city
from forecasting.live_forecast import snapshot_city_hourly_aqi, validate_cams_vs_snapshot

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "hourly_snapshot_extended.csv.gz"
LOG = BASE / "data" / "ingest_log.json"


def main():
    parser = argparse.ArgumentParser(description="Ingest CPCB snapshot -> city-hourly AQI table.")
    parser.add_argument("--refresh-snapshot", action="store_true", help="re-download latest-air-quality.parquet")
    parser.add_argument("--validate-cams", nargs="*", default=[], metavar="CITY",
                        help="also validate CAMS vs CPCB for these cities")
    args = parser.parse_args()

    snapshot_df = live_mod.load_snapshot(force=args.refresh_snapshot)
    frames, per_city = [], {}
    for city in FORECAST_CITIES:
        hourly = snapshot_city_hourly_aqi(snapshot_df, city)
        if hourly.empty:
            per_city[city] = {"rows": 0}
            continue
        weather = fetch_weather_city(city, hourly["Timestamp"].min().date().isoformat(),
                                     hourly["Timestamp"].max().date().isoformat())
        merged = hourly.merge(weather, on=["City", "Timestamp"], how="left").sort_values("Timestamp")
        frames.append(merged)
        per_city[city] = {"rows": int(len(merged)),
                          "range": [str(merged.Timestamp.min()), str(merged.Timestamp.max())],
                          "aqi_missing_pct": round(float(merged.AQI.isna().mean() * 100), 1)}
        print(f"{city:<12} {len(merged)} city-hours  {merged.Timestamp.min()} .. {merged.Timestamp.max()}")
    extended = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    extended.to_csv(OUT, index=False, compression="gzip")

    validation = {}
    for city in args.validate_cams:
        result = validate_cams_vs_snapshot(city, snapshot_df)
        validation[city] = result
        print(f"CAMS-vs-CPCB {city}: {result}")

    log = {
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "source": "CPCB 15-min snapshot via Vonter/india-cpcb-aqi (latest-air-quality.parquet)",
        "snapshot_period_ist": [str(snapshot_df["Timestamp"].min()), str(snapshot_df["Timestamp"].max())],
        "output": str(OUT.name), "per_city": per_city, "cams_validation": validation,
    }
    LOG.write_text(json.dumps(log, indent=2, default=str))
    print(f"Wrote {OUT} ({len(extended)} rows) and {LOG}")


if __name__ == "__main__":
    main()
