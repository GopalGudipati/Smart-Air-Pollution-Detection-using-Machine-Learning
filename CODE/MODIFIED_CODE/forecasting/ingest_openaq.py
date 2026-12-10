"""Level-3.7: accumulate OpenAQ measured segments for extended retraining.

    python -m forecasting.ingest_openaq                       # all 10 cities, last 14 days each
    python -m forecasting.ingest_openaq --cities Delhi        # proof run for one city (~30s)

Requires OPENAQ_API_KEY (see .env.example). Writes
data/hourly_openaq_extended.csv.gz (same schema as the other measured segments:
City, Timestamp, AQI, stations_reporting + weather) and data/openaq_ingest_log.json.
Re-running replaces the file with the then-current 14-day windows; run it weekly
and keep/rename the outputs (e.g. hourly_openaq_YYYY-WW.csv.gz) to accumulate a
long OpenAQ measured history that forecasting.retrain_extended picks up automatically.
Fetches are parallel per city (8 workers inside build_openaq_frame); cities are
processed sequentially to stay gentle on API rate limits.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from forecasting.cities import FORECAST_CITIES
from forecasting.openaq import build_openaq_frame, is_configured

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "hourly_openaq_extended.csv.gz"
LOG = BASE / "data" / "openaq_ingest_log.json"


def main():
    parser = argparse.ArgumentParser(description="Ingest OpenAQ hourly segments (measured).")
    parser.add_argument("--cities", nargs="+", default=FORECAST_CITIES)
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    if not is_configured():
        print("OPENAQ_API_KEY is not set (see .env.example). Aborting without changes.")
        return 2

    frames, per_city = [], {}
    for city in args.cities:
        try:
            frame = build_openaq_frame(city, days=args.days, use_cache=False)
        except Exception as exc:
            per_city[city] = {"error": str(exc)}
            print(f"{city}: FAILED ({exc})")
            continue
        frames.append(frame)
        per_city[city] = {"rows": int(len(frame)),
                          "range": [str(frame.Timestamp.min()), str(frame.Timestamp.max())],
                          "aqi_missing_pct": round(float(frame.AQI.isna().mean() * 100), 1),
                          "last_aqi": None if frame.empty else float(frame.AQI.iloc[-1])}
        print(f"{city}: {len(frame)} city-hours {frame.Timestamp.min()} .. {frame.Timestamp.max()}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    if frames:
        pd.concat(frames, ignore_index=True).to_csv(OUT, index=False, compression="gzip")
    LOG.write_text(json.dumps({"ingested_at": datetime.now(timezone.utc).isoformat(),
                                "source": "OpenAQ v3 hourly sensors (measured)", "per_city": per_city},
                               indent=2, default=str))
    print(f"Wrote {OUT} and {LOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
