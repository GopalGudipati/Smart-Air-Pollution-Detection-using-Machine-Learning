"""Level-3.19: station-level OpenAQ ingestion + within-city spread analysis.

City-median AQI (used everywhere else) hides within-city hotspots. This script
fetches per-location hourly pollutant series near a city (same paced OpenAQ
client as forecasting/openaq.py, AQI-relevant sensors only) and preserves them
long-format, then summarises per-station means and hourly cross-station spread.

    python -m forecasting.station_ingest --city Delhi

Writes data/station_hourly_{city}.csv.gz (long: Timestamp, city, location_id,
location_name, parameter, value_ugm3) and data/station_analysis_{city}.json.
14 days is far too short to train station-level forecast models -- this level
is descriptive (hotspot ranking + spread), honestly labelled as such.

Level 3.33 accumulation: before overwriting, the previous station file is archived
to data/station_archive/station_hourly_{city}_{segment-end-date}.csv.gz (skipped if
that segment is already archived), and load_station_history() concatenates archive +
current segment deduplicated by (Timestamp, location_id, parameter) -- current file
wins overlaps. History only becomes trainable after many weekly cycles; no station
forecaster is trained yet.
"""
import argparse
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from forecasting import openaq as openaq_mod
from forecasting.openaq import (
    _aqi_from_medians,
    fetch_city_locations,
    location_is_fresh,
    parse_hourly,
    relevant_sensors,
)

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
FRAME_PARAMS = {"pm25", "pm10", "no2", "so2", "o3", "co", "nh3"}


def aggregate_station_hourly(long_df):
    """Long per-sensor rows -> one row per location-hour with median pollutants + NAQI AQI."""
    if long_df.empty:
        return long_df
    grouped = (long_df.groupby(["Timestamp", "location_id", "location_name", "parameter"], as_index=False)
               ["value_ugm3"].median())
    pivoted = grouped.pivot_table(index=["Timestamp", "location_id", "location_name"],
                                  columns="parameter", values="value_ugm3").reset_index()
    aqi_values = []
    for _, row in pivoted.iterrows():
        medians = {k: (None if pd.isna(row.get(k)) else float(row.get(k)))
                   for k in pivoted.columns if k not in ("Timestamp", "location_id", "location_name")}
        aqi, _cat, _dom = _aqi_from_medians(medians)
        aqi_values.append(aqi)
    pivoted["AQI"] = aqi_values
    return pivoted.sort_values(["location_name", "Timestamp"]).reset_index(drop=True)


def analyse_station_hourly(station_hourly, city):
    if station_hourly.empty:
        return {"city": city, "locations": 0}
    per_station = (station_hourly.groupby(["location_id", "location_name"], as_index=False)
                   .agg(mean_aqi=("AQI", "mean"), hours=("AQI", "size"),
                        **({"mean_pm25": ("PM2.5", "mean")} if "PM2.5" in station_hourly.columns else {})))
    # Rank only stations with >=24h of data when any qualify (a 1-hour station must not
    # top the list on a single reading -- seen in Chennai, Level 3.30); fall back to all.
    ranked = per_station[per_station["hours"] >= 24]
    if ranked.empty:
        ranked = per_station
    ranked = ranked.sort_values("mean_pm25" if "mean_pm25" in ranked else "mean_aqi",
                                ascending=False)
    def _clean(df):
        return [{k: (round(float(v), 1) if isinstance(v, float) else v) for k, v in row.items()}
                for row in df.to_dict("records")]

    hourly_spread = station_hourly.groupby("Timestamp")["AQI"].agg(
        lambda s: s.quantile(0.75) - s.quantile(0.25) if s.notna().sum() >= 4 else float("nan"))
    return {
        "city": city,
        "locations": int(station_hourly["location_name"].nunique()),
        "hours": int(station_hourly["Timestamp"].nunique()),
        "range": [str(station_hourly["Timestamp"].min()), str(station_hourly["Timestamp"].max())],
        "top_stations_by_pm25": _clean(ranked.head(5)),
        "median_within_city_hourly_iqr_aqi": round(float(hourly_spread.median()), 1),
        "mean_within_city_hourly_iqr_aqi": round(float(hourly_spread.mean()), 1),
        "note": "Descriptive only (14-day window): station rankings/spread, not a trained station-level forecaster.",
    }


def archive_previous_station_file(city, data_dir=DATA_DIR):
    """Copy the current station file into data/station_archive/ before it is overwritten.

    The archive name carries the segment's last timestamp date, e.g.
    station_hourly_Delhi_2026-12-11.csv.gz. If that segment is already archived
    (re-run within the same window) the existing archive is returned untouched.
    Returns the archive path, or None when there is no current file to archive.
    """
    current = Path(data_dir) / f"station_hourly_{city}.csv.gz"
    if not current.exists():
        return None
    stamps = pd.read_csv(current, usecols=["Timestamp"], parse_dates=["Timestamp"])["Timestamp"]
    end_date = stamps.max().date().isoformat()
    archive_dir = Path(data_dir) / "station_archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    dest = archive_dir / f"station_hourly_{city}_{end_date}.csv.gz"
    if not dest.exists():
        shutil.copyfile(current, dest)
    return dest


def load_station_history(city, data_dir=DATA_DIR):
    """All accumulated long-format station rows for a city (archive segments + current).

    Deduplicated by (Timestamp, location_id, parameter) keeping the most recently
    archived/current value on overlaps (weekly windows overlap by design), sorted by
    location and time. Returns an empty frame with the long-format columns when the
    city has no station files yet.
    """
    data_dir = Path(data_dir)
    paths = sorted(data_dir.glob(f"station_archive/station_hourly_{city}_*.csv.gz"))
    current = data_dir / f"station_hourly_{city}.csv.gz"
    if current.exists():
        paths = paths + [current]
    columns = ["Timestamp", "city", "location_id", "location_name", "parameter", "value_ugm3"]
    if not paths:
        return pd.DataFrame(columns=columns)
    history = pd.concat([pd.read_csv(p, parse_dates=["Timestamp"]) for p in paths], ignore_index=True)
    history = (history.drop_duplicates(subset=["Timestamp", "location_id", "parameter"], keep="last")
               .sort_values(["location_id", "Timestamp"]).reset_index(drop=True))
    return history[columns] if all(c in history.columns for c in columns) else history


def fetch_station_long(city, days=14, max_locations=30):
    locations = fetch_city_locations(city, pages=2)
    if locations.empty:
        raise RuntimeError(f"OpenAQ returned no locations within 25 km of {city}.")
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    if "datetime_last_utc" in locations.columns:
        fresh = locations["datetime_last_utc"].map(lambda v: location_is_fresh(v, start))
        if fresh.any():
            locations = locations[fresh].reset_index(drop=True)
    def fmt(d):
        return d.strftime("%Y-%m-%dT%H:%M:%SZ")
    tasks = []
    for _, loc in locations.head(max_locations).iterrows():
        for sensor in relevant_sensors(loc):
            if sensor["parameter"] in FRAME_PARAMS:
                tasks.append((loc, sensor))

    def _fetch(task):
        loc, sensor = task
        try:
            payload = openaq_mod._get(f"/sensors/{int(sensor['sensor_id'])}/hours", {
                "datetime_from": fmt(start), "datetime_to": fmt(now), "limit": 1000, "page": 1})
        except Exception:
            return None
        series = parse_hourly(payload, sensor["parameter"], sensor["units"])
        if series.empty:
            return None
        series = series.assign(city=city, location_id=loc["location_id"],
                               location_name=loc["name"], parameter=sensor["aqi_name"])
        return series[["Timestamp", "city", "location_id", "location_name", "parameter", "value_ugm3"]]

    with ThreadPoolExecutor(max_workers=6) as pool:
        frames = [f for f in pool.map(_fetch, tasks) if f is not None]
    if not frames:
        raise RuntimeError(f"No station hourly data returned for {city}.")
    return pd.concat(frames, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description="Station-level OpenAQ ingestion + spread analysis.")
    parser.add_argument("--city", default="Delhi")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--max-locations", type=int, default=30)
    args = parser.parse_args()
    if not openaq_mod.is_configured():
        print("OPENAQ_API_KEY is not set (see .env.example).")
        return 2
    long_df = fetch_station_long(args.city, days=args.days, max_locations=args.max_locations)
    hourly = aggregate_station_hourly(long_df)
    analysis = analyse_station_hourly(hourly, args.city)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    archived = archive_previous_station_file(args.city)
    if archived is not None:
        print(f"Archived previous segment -> {archived}")
    long_path = DATA_DIR / f"station_hourly_{args.city}.csv.gz"
    long_df.to_csv(long_path, index=False, compression="gzip")
    analysis_path = DATA_DIR / f"station_analysis_{args.city}.json"
    analysis_path.write_text(json.dumps(analysis, indent=2, default=str))
    print(f"{args.city}: {analysis['locations']} locations, {analysis['hours']} hours, "
          f"median within-city hourly IQR(AQI)={analysis.get('median_within_city_hourly_iqr_aqi')}")
    for row in analysis.get("top_stations_by_pm25", []):
        print(f"  {row['location_name']}: mean PM2.5={row.get('mean_pm25')} mean AQI={row.get('mean_aqi')} ({row['hours']}h)")
    print(f"Wrote {long_path} and {analysis_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
