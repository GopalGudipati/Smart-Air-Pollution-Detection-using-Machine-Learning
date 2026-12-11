"""Level-2 data builder.

Sources (both free, no API key):
1. CPCB hourly AQI via the Vonter/india-cpcb-aqi GitHub dataset
   (data/cpcb-aqi.csv.gz, ODbL-1.0; originated from CPCB's AQI Repository).
   Wide format: one row per station-day, columns 00:00:00 .. 23:00:00.
   Coverage in the downloaded file: 2017-01-01 .. 2023-12-31, 248 stations.
2. Open-Meteo archive API (ERA5 reanalysis): hourly temperature, humidity,
   wind speed/direction, surface pressure, precipitation per city centroid.
   NOTE: ERA5 is reanalysis (best retrospective estimate), suitable as
   training features; a live deployment would substitute weather forecasts.

Output: data/hourly_city_aqi_weather.csv.gz with one row per city-hour:
City, Timestamp, AQI (median across the city's stations that hour),
stations_reporting, temp_c, humidity_pct, wind_speed_kph,
wind_direction_deg, pressure_hpa, precipitation_mm.
Each city is reindexed to a complete hourly grid (gaps stay NaN and are
handled by the feature/model stage), so lag features are exact-hour shifts.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from forecasting.cities import COORDS_ALL, FORECAST_CITIES

CPCB_URL = "https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/data/cpcb-aqi.csv.gz"
HOUR_COLUMNS = [f"{h:02d}:00:00" for h in range(24)]
WEATHER_VARIABLES = ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                     "wind_direction_10m,surface_pressure,precipitation")
WEATHER_RENAME = {
    "temperature_2m": "temp_c",
    "relative_humidity_2m": "humidity_pct",
    "wind_speed_10m": "wind_speed_kph",
    "wind_direction_10m": "wind_direction_deg",
    "surface_pressure": "pressure_hpa",
    "precipitation": "precipitation_mm",
}


def download_cpcb(dest: Path, force=False):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return dest
    print(f"Downloading CPCB hourly AQI dataset -> {dest}")
    urllib.request.urlretrieve(CPCB_URL, dest)
    return dest


def build_city_hourly(raw_gz: Path, cities=FORECAST_CITIES):
    wide = pd.read_csv(raw_gz, usecols=["City", "Station Name", "Date"] + HOUR_COLUMNS)
    wide = wide[wide["City"].isin(cities)]
    long = wide.melt(id_vars=["City", "Station Name", "Date"], value_vars=HOUR_COLUMNS,
                     var_name="Hour", value_name="AQI")
    long["Timestamp"] = pd.to_datetime(long["Date"] + " " + long["Hour"], errors="coerce")
    long = long.dropna(subset=["Timestamp", "AQI"])
    hourly = (long.groupby(["City", "Timestamp"], as_index=False)["AQI"].median()
              .rename(columns={"AQI": "AQI"}))
    counts = (long.groupby(["City", "Timestamp"], as_index=False).size()
              .rename(columns={"size": "stations_reporting"}))
    hourly = hourly.merge(counts, on=["City", "Timestamp"], how="left")

    frames = []
    for city, grp in hourly.groupby("City"):
        full_index = pd.date_range(grp["Timestamp"].min(), grp["Timestamp"].max(), freq="h")
        series = grp.set_index("Timestamp").reindex(full_index)
        series["City"] = city
        frames.append(series.reset_index(names="Timestamp"))
    return pd.concat(frames, ignore_index=True).sort_values(["City", "Timestamp"])


def fetch_weather_coords(lat, lon, start_date, end_date, retries=2, city=None):
    """ERA5 hourly weather for explicit coordinates (Level 3.85: worldwide).

    With `city` set the output carries a City column exactly as
    fetch_weather_city always has; without it, just Timestamp + variables.
    """
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": start_date, "end_date": end_date,
        "hourly": WEATHER_VARIABLES, "timezone": "Asia/Kolkata",
    }
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(params)
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=15) as response:  # 3.81: was 120s; request-path payloads are week-scale
                payload = json.load(response)
            break
        except Exception:
            if attempt == retries:
                raise
            time.sleep(3)
    hourly = payload["hourly"]
    df = pd.DataFrame(hourly).rename(columns=WEATHER_RENAME)
    df["Timestamp"] = pd.to_datetime(df["time"])
    if city is not None:
        df["City"] = city
        keep = ["City", "Timestamp"] + [v for v in WEATHER_RENAME.values() if v in df.columns]
        return df[keep].drop_duplicates(subset=["City", "Timestamp"])
    keep = ["Timestamp"] + [v for v in WEATHER_RENAME.values() if v in df.columns]
    return df[keep].drop_duplicates(subset=["Timestamp"])


def fetch_weather_city(city, start_date, end_date, retries=2):
    """Fetch one year-range of hourly ERA5 weather for a city (per-year calls are robust)."""
    lat, lon = COORDS_ALL[city]
    return fetch_weather_coords(lat, lon, start_date, end_date, retries=retries, city=city)


def fetch_weather(cities, start, end):
    frames = []
    start_year, end_year = pd.Timestamp(start).year, pd.Timestamp(end).year
    for city in cities:
        for year in range(start_year, end_year + 1):
            y_start = max(pd.Timestamp(start), pd.Timestamp(year=year, month=1, day=1))
            y_end = min(pd.Timestamp(end), pd.Timestamp(year=year, month=12, day=31))
            print(f"Weather {city} {year} ...")
            frames.append(fetch_weather_city(city, y_start.date().isoformat(),
                                             y_end.date().isoformat()))
    return pd.concat(frames, ignore_index=True)


def build_dataset(raw_gz: Path, cities=FORECAST_CITIES):
    hourly = build_city_hourly(raw_gz, cities)
    weather = fetch_weather(cities, hourly["Timestamp"].min(), hourly["Timestamp"].max())
    merged = hourly.merge(weather, on=["City", "Timestamp"], how="left")
    return merged.sort_values(["City", "Timestamp"]).reset_index(drop=True)
