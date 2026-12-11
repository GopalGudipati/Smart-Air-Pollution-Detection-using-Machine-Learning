"""Level 3.50: build the all-training-cities hourly AQI dataset + per-city serving tails.

Reads data/cpcb-aqi.csv.gz (station-day wide format) for TRAINING_CITIES (130 cities
with >=1000 station-days), aggregates to city-hour medians via data.build_city_hourly,
and writes:
  data/hourly_allcities.csv.gz       full training file (5.9M city-hours, AQI only)
  data/cities_tail/{City}.csv.gz     last TAIL_ROWS hourly rows per city (serving:
                                     dataset-mode origins + multi-city table on the
                                     512 MB worker without loading millions of rows)

Weather-free by design (Level 3.50 pivot): the first build attempt fetched ERA5 for
130 cities x 7 years and hit Open-Meteo archive-API 429s that persisted for tens of
minutes. A weather-free gate evaluation showed the cost is small (RMSE ratios vs the
with-weather city-blind model: +1h 1.009, +24h 1.012, +72h 1.024, +168h 1.007; vs shipped
city-aware <=1.05 at every horizon), so the pooled models train on AQI lag/rolling +
calendar features only and no weather dependency remains anywhere in the training path.
The melt step is cached (data/cache/allcities_hourly_nowx.csv.gz) for resumable rebuilds.

    python -m forecasting.build_allcities_dataset
"""
from pathlib import Path

import pandas as pd

from forecasting.cities import TRAINING_CITIES
from forecasting.data import build_city_hourly

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "cpcb-aqi.csv.gz"
OUT_FULL = BASE / "data" / "hourly_allcities.csv.gz"
TAIL_DIR = BASE / "data" / "cities_tail"
HOURLY_CACHE = BASE / "data" / "cache" / "allcities_hourly_nowx.csv.gz"
TAIL_ROWS = 400


def main():
    if HOURLY_CACHE.exists():
        hourly = pd.read_csv(HOURLY_CACHE, parse_dates=["Timestamp"])
        print(f"Loaded cached city-hourly: {len(hourly)} rows", flush=True)
    else:
        print(f"Building city-hourly AQI for {len(TRAINING_CITIES)} training cities ...", flush=True)
        hourly = build_city_hourly(RAW, TRAINING_CITIES)
        HOURLY_CACHE.parent.mkdir(parents=True, exist_ok=True)
        hourly.to_csv(HOURLY_CACHE, index=False, compression="gzip")
        print(f"city-hour rows: {len(hourly)} {hourly['Timestamp'].min()} -> {hourly['Timestamp'].max()}", flush=True)
    for col in ("AQI", "stations_reporting"):
        if col in hourly.columns:
            hourly[col] = hourly[col].astype("float32")
    hourly["City"] = hourly["City"].astype(str).str.strip()  # source has trailing-space names
    hourly = hourly.sort_values(["City", "Timestamp"]).reset_index(drop=True)
    OUT_FULL.parent.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(OUT_FULL, index=False, compression="gzip")
    print(f"Wrote {OUT_FULL}: {len(hourly)} rows, {hourly['City'].nunique()} cities, "
          f"{OUT_FULL.stat().st_size / 1e6:.1f} MB", flush=True)

    TAIL_DIR.mkdir(parents=True, exist_ok=True)
    for city, grp in hourly.groupby("City"):
        grp.tail(TAIL_ROWS).to_csv(TAIL_DIR / f"{city}.csv.gz", index=False, compression="gzip")
    per_city = hourly.groupby("City").size()
    print(f"Wrote {TAIL_DIR}: {hourly['City'].nunique()} tail files x <= {TAIL_ROWS} rows "
          f"(per-city rows min={per_city.min()} median={int(per_city.median())} max={per_city.max()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
