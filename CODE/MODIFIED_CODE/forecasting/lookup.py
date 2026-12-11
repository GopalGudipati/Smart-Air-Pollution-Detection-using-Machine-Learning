"""Level-3.21: one-shot location+date air-quality lookup.

The user supplies only a city and a date; everything else is fetched here:
  1. CPCB measured snapshot (local parquet) when the date is inside its week.
  2. OpenAQ measured stations (hourly sensors near the city) when a key is set.
  3. CAMS model archive (past) / forecast (future) via Open-Meteo as fallback.
Each result is labelled with its exact source so modelled data is never
presented as measured. The report includes the measured/modelled NAQI for the
date (computed from fetched pollutants), the Level-1 ML category prediction
(same pollutants, PM2.5 excluded from features), dominant pollutant, a general
health advisory, and ERA5 weather for the date where available.

Level 3.47: any city present in the CPCB snapshot parquet (283 cities) can be
looked up for dates inside the snapshot week even without coordinates; the
OpenAQ/CAMS fallbacks and weather need coordinates, so they stay limited to
the 10 forecast cities (CITY_COORDS). The Level-1 model served since Level 3.48 is
city-blind (no City feature), so its label here is meaningful for every city.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from datetime import time as dt_time
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd

from aqi import CATEGORIES, HEALTH_ADVISORY, compute_aqi
from forecasting import live as live_mod
from forecasting import openaq as openaq_mod
from forecasting.aqi_us import compute_us_aqi
from forecasting.cities import CITY_COORDS
from forecasting.data import fetch_weather_city, fetch_weather_coords
from forecasting.geo import resolve_place
from forecasting.live_forecast import fetch_cams_hourly_coords
from ml_pipeline import FEATURES

BASE = Path(__file__).resolve().parent.parent
LEVEL1_MODEL = BASE / "models" / "model.joblib"
IST = ZoneInfo("Asia/Kolkata")
_CACHE = {}
_CACHE_TTL = 1800


_LEVEL1_MODEL = None
_SNAPSHOT_CITY_SET = None
_AQ_PARAMS = {"pm25": "PM2.5", "pm10": "PM10", "no2": "NO2", "so2": "SO2",
              "o3": "O3", "co": "CO", "nh3": "NH3"}


def _snapshot_cities():
    """Stripped city names present in the CPCB snapshot (cached; empty if unloadable)."""
    global _SNAPSHOT_CITY_SET
    if _SNAPSHOT_CITY_SET is None:
        try:
            cities = {str(c).strip() for c in live_mod.load_snapshot()["City"].dropna().unique()}
        except Exception:
            cities = set()
        if cities:
            _SNAPSHOT_CITY_SET = cities
    return _SNAPSHOT_CITY_SET or set()


def _today_ist():
    return datetime.now(IST).date()


def _from_snapshot(city, date_obj):
    try:
        df = live_mod.load_snapshot()
    except Exception:
        return None
    day = df[(df["City"].astype(str).str.strip() == city) & (df["Timestamp"].dt.date == date_obj)]
    if day.empty:
        return None
    cols = [c for c in ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3"] if c in day.columns]
    medians = {c: float(day[c].median()) for c in cols if day[c].notna().any()}
    if not medians:
        return None
    if "CO" in medians:
        medians["CO"] *= 1000.0  # snapshot CO is already mg/m3; medians_ug convention is ug/m3
    return {"source": "cpcb_snapshot",
            "label": "CPCB measured snapshot (15-min stations)",
            "medians_ug": medians,
            "stations_reporting": int(day["Station Name"].nunique()),
            "hours": int(day["Timestamp"].dt.floor("h").nunique())}


def _openaq_day_frames(locations, date_obj, max_locations=8):
    """Pooled per-sensor hourly fetches for one day -> {aqi_name: [series...]}.

    Shared by the India path (_from_openaq, plain medians) and the worldwide
    path (_from_openaq_global, IDW) since Level 3.85.
    """
    start = datetime.combine(date_obj, dt_time.min, tzinfo=IST)
    end = start + timedelta(days=1)

    def fmt(d):
        return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    tasks = []
    for _, loc in locations.head(max_locations).iterrows():
        for sensor in openaq_mod.relevant_sensors(loc):
            if sensor["parameter"] in _AQ_PARAMS:
                tasks.append((loc, sensor))

    def _fetch(task):
        loc, sensor = task
        try:
            payload = openaq_mod._get(f"/sensors/{int(sensor['sensor_id'])}/hours", {
                "datetime_from": fmt(start), "datetime_to": fmt(end), "limit": 1000, "page": 1})
        except Exception:
            return None
        series = openaq_mod.parse_hourly(payload, sensor["parameter"], sensor["units"])
        if series.empty:
            return None
        return sensor["aqi_name"], series.assign(location_id=loc["location_id"])

    per_param = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for item in pool.map(_fetch, tasks):
            if item is None:
                continue
            aqi_name, series = item
            per_param.setdefault(aqi_name, []).append(series)
    return per_param


def _fresh_locations(locations, date_obj):
    start = datetime.combine(date_obj, dt_time.min, tzinfo=IST)
    if "datetime_last_utc" in locations.columns:
        fresh = locations["datetime_last_utc"].map(lambda v: openaq_mod.location_is_fresh(v, start))
        if fresh.any():
            locations = locations[fresh].reset_index(drop=True)
    return locations


def _from_openaq(city, date_obj):
    if not openaq_mod.is_configured():
        return None
    try:
        locations = openaq_mod.fetch_city_locations(city, pages=2)
    except Exception:
        return None
    if locations.empty:
        return None
    locations = _fresh_locations(locations, date_obj)
    per_param = _openaq_day_frames(locations, date_obj)
    if not per_param or ("PM2.5" not in per_param and "PM10" not in per_param):
        return None
    medians, stations = {}, set()
    hours = set()
    for aqi_name, frames in per_param.items():
        combined = pd.concat(frames, ignore_index=True)
        medians[aqi_name] = float(combined["value_ugm3"].median())
        if aqi_name == "PM2.5":
            stations = set(combined["location_id"].unique())
            hours = set(combined["Timestamp"].dt.floor("h").unique())
    return {"source": "openaq", "label": "OpenAQ measured stations",
            "medians_ug": medians, "stations_reporting": len(stations), "hours": len(hours)}


def _idw_daily_medians(per_param, dist_by_loc):
    """Inverse-distance-squared weighted hourly means -> daily medians (3.85).

    For an arbitrary place the nearest stations should dominate: each
    location's hourly values are weighted by 1/d^2 (distances clamped to
    [100m, 25km]), hours are combined into a weighted mean, and the daily
    value is the median of hourly means — mirroring _from_openaq's daily
    median semantics with distance weighting instead of equal records.
    """
    medians, stations, hours = {}, set(), set()
    for aqi_name, frames in per_param.items():
        combined = pd.concat(frames, ignore_index=True)
        dist = combined["location_id"].map(dist_by_loc).fillna(25000.0).astype(float)
        combined = combined.assign(weight=1.0 / np.clip(dist, 100.0, 25000.0) ** 2)
        combined["Hour"] = combined["Timestamp"].dt.floor("h")
        combined["vw"] = combined["value_ugm3"] * combined["weight"]
        sums = combined.groupby("Hour").agg(vw=("vw", "sum"), w=("weight", "sum"))
        medians[aqi_name] = float((sums["vw"] / sums["w"]).median())
        if aqi_name == "PM2.5":
            stations = set(combined["location_id"].unique())
            hours = set(combined["Hour"].unique())
    return medians, stations, hours


def _from_openaq_global(place, date_obj):
    """Worldwide measured path: OpenAQ stations near arbitrary coordinates,
    combined by inverse-distance weighting (Level 3.85)."""
    if not openaq_mod.is_configured():
        return None
    try:
        locations = openaq_mod.fetch_locations_near(place["lat"], place["lon"], pages=2)
    except Exception:
        return None
    if locations.empty:
        return None
    locations = _fresh_locations(locations, date_obj)
    # Level 3.90: IDW far stations carry negligible weight (1/d^2), so the
    # global path fetches only the 4 nearest locations -- halving the paced
    # sensor-call count (~44s -> ~22s worst case) vs the 8-location median path.
    per_param = _openaq_day_frames(locations, date_obj, max_locations=4)
    if not per_param or ("PM2.5" not in per_param and "PM10" not in per_param):
        return None
    dist_by_loc = {}
    if "distance_m" in locations.columns:
        dist_by_loc = dict(zip(locations["location_id"], locations["distance_m"]))
    medians, stations, hours = _idw_daily_medians(per_param, dist_by_loc)
    used = set()
    for frames in per_param.values():
        for frame in frames:
            used.update(frame["location_id"].unique())
    dists = [float(dist_by_loc[i]) for i in used if dist_by_loc.get(i) is not None]
    nearest_m = int(round(min(dists))) if dists else None
    return {"source": "openaq_global", "label": "OpenAQ measured stations (distance-weighted)",
            "medians_ug": medians, "stations_reporting": len(stations), "hours": len(hours),
            "nearest_m": nearest_m}


def _from_cams(city, date_obj):
    lat, lon = CITY_COORDS[city]
    return _from_cams_coords(lat, lon, date_obj)


def _from_cams_coords(lat, lon, date_obj):
    """CAMS fallback for explicit coordinates (Level 3.85: CAMS is global)."""
    today = _today_ist()
    try:
        if date_obj > today:
            raw = fetch_cams_hourly_coords(lat, lon, {"forecast_days": 7})
            label, source = "CAMS model forecast (Open-Meteo)", "cams_forecast"
        else:
            raw = fetch_cams_hourly_coords(lat, lon, {"start_date": date_obj.isoformat(),
                                           "end_date": date_obj.isoformat()})
            label, source = "CAMS model archive (Open-Meteo)", "cams_archive"
    except Exception:
        return None
    if raw is None or raw.empty:
        return None
    day = raw[raw["Timestamp"].dt.date == date_obj]
    if day.empty:
        return None
    mapping = {"PM2.5": "pm2_5_cams", "PM10": "pm10_cams", "NO2": "no2_cams",
               "SO2": "so2_cams", "O3": "o3_cams", "CO": "co_cams_ugm3"}
    medians = {k: float(day[v].median()) for k, v in mapping.items()
               if v in day.columns and day[v].notna().any()}
    if not medians:
        return None
    return {"source": source, "label": label, "medians_ug": medians,
            "stations_reporting": 0, "hours": int(day["Timestamp"].nunique())}


def _weather_means(df):
    if df is None or df.empty:
        return None
    means = {}
    for col, key in [("temp_c", "temp_c"), ("humidity_pct", "humidity_pct"),
                     ("wind_speed_kph", "wind_speed_kph"), ("pressure_hpa", "pressure_hpa")]:
        if col in df.columns and df[col].notna().any():
            means[key] = round(float(df[col].mean()), 1)
    if "precipitation_mm" in df.columns and df["precipitation_mm"].notna().any():
        means["precipitation_mm"] = round(float(df["precipitation_mm"].sum()), 1)
    return means or None


def _weather_daily(city, date_obj):
    try:
        df = fetch_weather_city(city, date_obj.isoformat(), date_obj.isoformat())
    except Exception:
        return None
    return _weather_means(df)


def _weather_daily_coords(lat, lon, date_obj):
    """Level 3.85: same daily weather means for explicit coordinates (worldwide)."""
    try:
        df = fetch_weather_coords(lat, lon, date_obj.isoformat(), date_obj.isoformat())
    except Exception:
        return None
    return _weather_means(df)


def _level1_predict(city, date_obj, medians_ug):
    global _LEVEL1_MODEL
    try:
        if _LEVEL1_MODEL is None:
            _LEVEL1_MODEL = joblib.load(LEVEL1_MODEL)
        row = {"City": city, "month": date_obj.month, "dayofweek": date_obj.weekday()}
        for col in FEATURES:
            if col not in row:
                row[col] = medians_ug.get(col, float("nan"))
        pred = _LEVEL1_MODEL.predict(pd.DataFrame([row])[FEATURES])
        idx = int(np.asarray(pred).ravel()[0])  # CatBoost pipelines return (n, 1)
        return CATEGORIES[idx]
    except Exception:
        return None


def _result_from_fetched(city_label, date_obj, fetched, weather, include_us=False):
    """NAQI + ML + display assembly shared by build_lookup (India) and
    build_lookup_global (worldwide) since Level 3.85."""
    medians_ug = fetched["medians_ug"]
    aqi_row = dict(medians_ug)
    if aqi_row.get("CO") is not None:
        aqi_row["CO"] = aqi_row["CO"] / 1000.0  # µg/m³ -> mg/m³ for NAQI
    aqi, _idx, category, dominant = compute_aqi(aqi_row)
    ml_category = _level1_predict(city_label, date_obj, medians_ug)
    display = []
    for name in ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3"]:
        if name in medians_ug:
            if name == "CO":
                display.append((name, round(medians_ug[name] / 1000.0, 2), "mg/m³"))
            else:
                display.append((name, round(medians_ug[name], 1), "µg/m³"))
    result = {
        "city": city_label, "date": date_obj.isoformat(),
        "source": fetched["source"], "source_label": fetched["label"],
        "stations_reporting": fetched["stations_reporting"], "hours": fetched["hours"],
        "aqi": aqi, "category": category, "dominant": dominant,
        "advisory": HEALTH_ADVISORY.get(category) if category else None,
        "ml_category": ml_category,
        "ml_agrees": (ml_category == category) if (ml_category and category) else None,
        "pollutants": display,
        "weather": weather,
    }
    if include_us:  # Level 3.91: worldwide results also carry the US EPA AQI
        us_aqi, us_category, us_dominant = compute_us_aqi(medians_ug)
        result["us_aqi"], result["us_category"], result["us_dominant"] = us_aqi, us_category, us_dominant
    return result


def build_lookup(city, date_str):
    """Full report for one city+date. Raises ValueError for a bad date/city, LookupError if no source has data."""
    city = str(city).strip()
    if city not in CITY_COORDS and city not in _snapshot_cities():
        raise ValueError(f"Unknown city '{city}'.")
    try:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("Please enter a valid date (YYYY-MM-DD).")
    cache_key = (city, date_str)
    cached = _CACHE.get(cache_key)
    if cached is not None and (time.monotonic() - cached[0]) < _CACHE_TTL:
        return cached[1]

    # Level 3.75: fetch the day's weather concurrently with the source
    # fallback chain below instead of after it. Submitted only when it will
    # actually be used (coordinates + past/today date), so snapshot-only
    # cities and future dates never pay a speculative call; error paths
    # never wait for it (shutdown(wait=False) in the finally).
    weather_pool = None
    weather_future = None
    if date_obj <= _today_ist() and city in CITY_COORDS:
        weather_pool = ThreadPoolExecutor(max_workers=1)
        weather_future = weather_pool.submit(_weather_daily, city, date_obj)
    try:
        fetched = _from_snapshot(city, date_obj)
        if fetched is None and city in CITY_COORDS and date_obj <= _today_ist():
            fetched = _from_openaq(city, date_obj)
        if fetched is None and city in CITY_COORDS:
            fetched = _from_cams(city, date_obj)
        if fetched is None:
            if city not in CITY_COORDS:
                raise LookupError(
                    f"No snapshot data for {city} on {date_obj.isoformat()}: the CPCB snapshot covers "
                    f"2025-12-25..2026-01-01 (measured). Outside that week, lookup supports the 10 "
                    f"forecast cities with coordinates (OpenAQ/CAMS fallbacks).")
            raise LookupError(
                f"No air-quality data available for {city} on {date_obj.isoformat()} from CPCB snapshot, "
                f"OpenAQ or CAMS. Try a recent date (CAMS archive covers recent years; forecasts cover the next 7 days).")
    finally:
        if weather_pool is not None:
            weather_pool.shutdown(wait=False)  # submitted future still completes/collects below

    weather = None
    if weather_future is not None:
        try:
            weather = weather_future.result()
        except Exception:
            weather = None
        finally:
            weather_pool.shutdown(wait=False)
    result = _result_from_fetched(city, date_obj, fetched, weather)
    _CACHE[cache_key] = (time.monotonic(), result)
    return result


def build_lookup_global(place_query, date_str):
    """Worldwide report for any place (Level 3.85): geocode -> OpenAQ IDW -> CAMS.

    Raises ValueError for a bad date or an unresolvable place, LookupError
    when the place resolves but neither source has data for the date. The
    NAQI/ML computation is the same labelled pipeline as build_lookup; the
    result's source_label always states exactly which source provided the
    numbers (measured OpenAQ stations vs CAMS model).
    """
    place_text = str(place_query or "").strip()
    try:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("Please enter a valid date (YYYY-MM-DD).")
    cache_key = ("global", place_text.lower(), date_str)
    cached = _CACHE.get(cache_key)
    if cached is not None and (time.monotonic() - cached[0]) < _CACHE_TTL:
        return cached[1]
    place = resolve_place(place_text)
    if place is None:
        raise ValueError(f"Could not find place '{place_text}'. Try a city, town or village "
                         "name, or coordinates like '51.5007,-0.1246'.")
    weather_pool = None
    weather_future = None
    if date_obj <= _today_ist():
        weather_pool = ThreadPoolExecutor(max_workers=1)
        weather_future = weather_pool.submit(_weather_daily_coords, place["lat"], place["lon"], date_obj)
    try:
        fetched = _from_openaq_global(place, date_obj)
        if fetched is None:
            fetched = _from_cams_coords(place["lat"], place["lon"], date_obj)
        if fetched is None:
            raise LookupError(
                f"No air-quality data available near {place['name']} on {date_obj.isoformat()} "
                "from OpenAQ stations (25 km radius) or the CAMS model. Try a recent date "
                "(CAMS archive covers recent years; forecasts cover the next 7 days).")
    finally:
        if weather_pool is not None:
            weather_pool.shutdown(wait=False)
    weather = None
    if weather_future is not None:
        try:
            weather = weather_future.result()
        except Exception:
            weather = None
        finally:
            weather_pool.shutdown(wait=False)
    display_name = f"{place['name']}, {place['country']}" if place.get("country") else place["name"]
    result = _result_from_fetched(display_name, date_obj, fetched, weather, include_us=True)
    result["is_global"] = True
    result["place"] = place
    if fetched.get("nearest_m") is not None:
        result["nearest_station_m"] = fetched["nearest_m"]
    _CACHE[cache_key] = (time.monotonic(), result)
    return result
