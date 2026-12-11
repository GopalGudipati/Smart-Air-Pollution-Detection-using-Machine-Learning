"""Level-3.6b: OpenAQ API v3 client for truly live ground stations.

Activation: free API key from https://explore.openaq.org (sign up -> API key
in Settings), then either export OPENAQ_API_KEY in your shell or put it in a
`.env` file next to app.py (see .env.example; .env is gitignored -- never
commit a real key). Without a key every function raises OpenAQNotConfigured
and the UI shows setup instructions instead of failing.

Endpoints used (v3 only; v1/v2 retired 2025-01-31), verified against the
live OpenAPI spec (api.openaq.org/openapi.json):
  GET /v3/locations?coordinates=<lat,lon>&radius=<m>&iso=IN&parameters_id=2
  GET /v3/locations/{id}/latest
  GET /v3/sensors/{id}/hours?datetime_from=&datetime_to=
Header: X-API-Key: <key>. Locations are searched by geo-radius (max 25 km)
around each dashboard city centroid -- v3 has no city-name filter.

Unit handling: sensor parameter units vary by provider (µg/m³ vs ppm/ppb for
gases). Values are converted to µg/m³ (molar-mass conversion at 25 °C,
24.45 L/mol) before NAQI computation; CO is then converted µg->mg for aqi.py.
PM sensors in India report µg/m³ and pass through unchanged.

Caps (free tier is 60 req/min, 2,000/hour per key): request starts are paced
to ~54/min with 429/5xx retry-backoff in _get(); locations cached 30 min;
latest-table up to 12 fresh locations (24h freshness filter); hourly frame
uses the nearest 15 fresh locations × AQI-relevant sensors only.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from aqi import compute_aqi
from forecasting.cities import CITY_COORDS

BASE = Path(__file__).resolve().parent.parent
API_BASE = "https://api.openaq.org/v3"
CACHE_DIR = BASE / "data" / "cache"
DISK_CACHE_TTL_SECONDS = 1800  # matches the app's in-process caches; survives restarts


def _disk_fresh(path, ttl=DISK_CACHE_TTL_SECONDS):
    try:
        return path.exists() and (time.time() - path.stat().st_mtime) < ttl
    except OSError:
        return False
PARAM_MAP = {"pm25": "PM2.5", "pm10": "PM10", "no": "NO", "no2": "NO2", "nox": "NOx",
             "nh3": "NH3", "so2": "SO2", "o3": "O3", "co": "CO"}
MOLAR_MASS = {"no": 30.0, "no2": 46.0, "nox": 46.0, "so2": 64.0, "o3": 48.0, "co": 28.0, "nh3": 17.0}
PM25_PARAMETER_ID = 2


class OpenAQNotConfigured(RuntimeError):
    pass


def get_api_key():
    key = os.environ.get("OPENAQ_API_KEY", "").strip()
    if key:
        return key
    env_file = BASE / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("OPENAQ_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def is_configured():
    return get_api_key() is not None


# OpenAQ free tier: 60 requests/minute and 2,000/hour per API key (docs/rate-limits).
# Pace request *starts* to ~54/min across all threads and retry 429/5xx with backoff,
# so parallel fetching cannot burst past the per-minute limit (observed 429s in testing).
_RATE_LOCK = threading.Lock()
_next_slot = [0.0]
_MIN_INTERVAL = 1.1


def _wait_for_slot():
    with _RATE_LOCK:
        now = time.monotonic()
        slot = max(now, _next_slot[0])
        _next_slot[0] = slot + _MIN_INTERVAL
    time.sleep(max(0.0, slot - now))


def _retry_delay(error, attempt):
    retry_after = None
    headers = getattr(error, "headers", None) or getattr(error, "hdrs", None)
    if headers is not None:
        try:
            retry_after = float(headers.get("Retry-After"))
        except (TypeError, ValueError):
            retry_after = None
    if retry_after is not None:
        return min(retry_after, 60.0)
    return 20.0 if getattr(error, "code", None) == 429 else min(2.0 ** attempt * 2, 30.0)


def _get(path, params=None):
    key = get_api_key()
    if not key:
        raise OpenAQNotConfigured(
            "OPENAQ_API_KEY is not set. Get a free key at https://explore.openaq.org "
            "(Settings -> API key), then set it in your environment or in a .env file "
            "next to app.py (see .env.example).")
    url = API_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    import json as _json
    import urllib.request as _req
    last_exc = None
    for attempt in range(4):
        _wait_for_slot()
        request = _req.Request(url, headers={"X-API-Key": key, "Accept": "application/json"})
        try:
            with _req.urlopen(request, timeout=30) as response:  # 3.82: was 90s (4 attempts worst-case bound)
                return _json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if (exc.code == 429 or exc.code >= 500) and attempt < 3:
                time.sleep(_retry_delay(exc, attempt))
                continue
            raise
        except urllib.error.URLError as exc:
            last_exc = exc
            if attempt < 3:
                time.sleep(min(2.0 ** attempt * 2, 30.0))
                continue
            raise
    raise last_exc  # pragma: no cover - loop always returns or raises


def convert_to_ugm3(value, parameter_name, units):
    """Convert an OpenAQ sensor value to µg/m³ (approximate molar conversion for ppm/ppb)."""
    if value is None:
        return None
    u = str(units or "").strip().lower()
    v = float(value)
    if "mg" in u:
        return v * 1000.0
    if u == "ppm":
        mw = MOLAR_MASS.get(str(parameter_name).lower())
        return v * mw * 1000.0 / 24.45 if mw else v
    if u == "ppb":
        mw = MOLAR_MASS.get(str(parameter_name).lower())
        return v * mw / 24.45 if mw else v
    return v  # µg/m³ (or unknown units passed through, documented)


# ------------------------------------------------------------------ parsing (mock-tested)
def parse_locations(payload):
    """Normalise a /v3/locations response into a flat DataFrame (one row per location)."""
    rows = []
    for loc in payload.get("results", []):
        coords = loc.get("coordinates") or {}
        last = loc.get("datetimeLast") or {}
        rows.append({
            "location_id": loc.get("id"), "name": loc.get("name"),
            "locality": loc.get("locality") or "",
            "latitude": coords.get("latitude"), "longitude": coords.get("longitude"),
            "distance_m": loc.get("distance"),
            "datetime_last_utc": last.get("utc") if isinstance(last, dict) else last,
            "sensors": loc.get("sensors", []),
        })
    return pd.DataFrame(rows)


def location_is_fresh(datetime_last_utc, cutoff):
    """True if a location's last-ever reading is at/after cutoff (or unknown -> keep).

    OpenAQ's /latest returns a location's most recent reading *ever*, which for
    retired stations can be years old (observed: 2016/2018/2020 in Delhi search
    results). Freshness filtering is therefore essential for anything labelled
    "live". Unknown timestamps are kept (the hourly query will simply be empty
    for a dead sensor).
    """
    if not datetime_last_utc:
        return True
    try:
        ts = pd.Timestamp(datetime_last_utc)
    except (TypeError, ValueError):
        return True
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts >= pd.Timestamp(cutoff).tz_convert("UTC") if pd.Timestamp(cutoff).tzinfo else ts >= pd.Timestamp(cutoff, tz="UTC")


def relevant_sensors(location_row):
    """Sensors of a location measuring NAQI pollutants: [{sensor_id, parameter, units, aqi_name}]."""
    out = []
    for sensor in location_row.get("sensors", []):
        param = sensor.get("parameter") or {}
        name = str(param.get("name", "")).lower()
        if name in PARAM_MAP:
            out.append({"sensor_id": sensor.get("id"), "parameter": name,
                        "units": param.get("units", ""), "aqi_name": PARAM_MAP[name]})
    return out


def parse_latest(payload, sensors_by_id):
    """Parse /v3/locations/{id}/latest results into [{aqi_name, value_ugm3, datetime_utc, units}]."""
    rows = []
    for item in payload.get("results", []):
        sensor_id = item.get("sensorsId") or item.get("sensors_id")
        meta = sensors_by_id.get(sensor_id, {})
        if not meta:
            continue
        dt = item.get("datetime") or {}
        rows.append({
            "parameter": meta["parameter"], "aqi_name": meta["aqi_name"],
            "value_ugm3": convert_to_ugm3(item.get("value"), meta["parameter"], meta.get("units")),
            "units": meta.get("units"),
            "datetime_utc": dt.get("utc") if isinstance(dt, dict) else dt,
        })
    return rows


def parse_hourly(payload, parameter_name, units):
    """Parse /v3/sensors/{id}/hours results into a DataFrame[Timestamp(IST, naive), value_ugm3]."""
    rows = []
    for item in payload.get("results", []):
        period = item.get("period") or {}
        start = (period.get("datetimeFrom") or {}).get("utc") or (period.get("datetimeFrom") or {}).get("local")
        if start is None:
            continue
        rows.append({"Timestamp": pd.Timestamp(start).tz_convert("Asia/Kolkata").tz_localize(None)
                     if pd.Timestamp(start).tzinfo is not None else pd.Timestamp(start),
                     "value_ugm3": convert_to_ugm3(item.get("value"), parameter_name, units)})
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.dropna(subset=["value_ugm3"]).sort_values("Timestamp")
    return df


def _aqi_from_medians(medians):
    """medians: aqi_name -> µg/m³ (CO converted to mg/m³ here). Returns (aqi, category, dominant)."""
    row = dict(medians)
    if row.get("CO") is not None:
        row["CO"] = row["CO"] / 1000.0
    aqi, _idx, category, dominant = compute_aqi(row)
    return aqi, category, dominant


# ------------------------------------------------------------------ live calls
def fetch_city_locations(city, pages=3, radius_m=25000):
    """Cached (30 min via forecasting.live._cached) geo-radius location search."""
    from forecasting.live import _cached
    return _cached(f"openaq_locations:{city}:{pages}:{radius_m}",
                   lambda: _fetch_city_locations_uncached(city, pages, radius_m))


def fetch_locations_near(lat, lon, pages=2, radius_m=25000):
    """Level 3.85: worldwide geo-radius location search (no iso filter),
    cached like fetch_city_locations. Used by the global lookup path."""
    from forecasting.live import _cached
    return _cached(f"openaq_locations_coords:{lat:.4f}:{lon:.4f}:{pages}:{radius_m}",
                   lambda: _fetch_locations_near_uncached(lat, lon, pages, radius_m))


def _fetch_city_locations_uncached(city, pages=3, radius_m=25000):
    lat, lon = CITY_COORDS[city]
    return _fetch_locations_near_uncached(lat, lon, pages, radius_m, iso="IN")


def _fetch_locations_near_uncached(lat, lon, pages, radius_m, iso=None):
    frames = []
    for page in range(1, pages + 1):
        params = {"coordinates": f"{lat:.4f},{lon:.4f}", "radius": radius_m,
                  "parameters_id": PM25_PARAMETER_ID, "limit": 100, "page": page}
        if iso:
            params["iso"] = iso
        payload = _get("/locations", params)
        page_df = parse_locations(payload)
        if page_df.empty:
            break
        frames.append(page_df)
        if len(page_df) < 100:
            break
    if not frames:
        return pd.DataFrame()
    locations = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["location_id"])
    if "distance_m" in locations:
        locations = locations.sort_values("distance_m", na_position="last")
    return locations.reset_index(drop=True)


def _read_disk_rows(cache_path):
    try:
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    rows = cached.get("rows") if isinstance(cached, dict) else None
    return rows if isinstance(rows, list) else None


# Level 3.71: stale-while-revalidate single-flight guard (one bg refresh/city).
_REFRESH_LOCK = threading.Lock()
_REFRESHING = set()


def _refresh_latest_table(city, max_locations, fresh_hours, cache_path, coords=None, process_key=None):
    try:
        _fetch_latest_table_network(city, max_locations, fresh_hours, cache_path, coords=coords)
        try:
            from forecasting import live as _live_mod
            _live_mod._CACHE.pop(process_key or f"openaq_latest:{city}", None)
        except Exception:
            pass
    except Exception:
        pass  # background refresh must never surface into a request
    finally:
        with _REFRESH_LOCK:
            _REFRESHING.discard(city)


def _schedule_latest_table_refresh(city, max_locations, fresh_hours, cache_path, coords=None, process_key=None):
    with _REFRESH_LOCK:
        if city in _REFRESHING:
            return
        _REFRESHING.add(city)
    threading.Thread(target=_refresh_latest_table,
                     args=(city, max_locations, fresh_hours, cache_path, coords, process_key),
                     daemon=True).start()


def fetch_latest_table_coords(lat, lon, city_label, max_locations=12, fresh_hours=24, force=False):
    """Level 3.87: latest-table for explicit coordinates (worldwide dashboard).
    Disk cache is geo-keyed; SWR/process-cache keys follow the coordinates."""
    process_key = f"openaq_latest_geo:{lat:.4f},{lon:.4f}"
    return fetch_city_latest_table(city_label, max_locations, fresh_hours,
                                   force=force, coords=(lat, lon), process_key=process_key)


def fetch_city_latest_table(city, max_locations=12, fresh_hours=24, force=False, coords=None, process_key=None):
    """Latest measured values per *fresh* location near a city.

    Only locations whose readings are within `fresh_hours` of now are returned
    (checked on both the location's datetimeLast and the actual latest
    timestamps), duplicates by station name are collapsed keeping the freshest,
    so retired stations with years-old "latest" values never appear as live.

    Level 3.71 stale-while-revalidate: a disk cache older than the TTL but
    younger than 4x TTL is served immediately while a single background
    thread refetches (paced calls would otherwise floor the first request
    after expiry at ~13s); older/absent caches fetch synchronously as before.
    """
    cache_path = (CACHE_DIR / f"openaq_latest_geo_{coords[0]:.4f}_{coords[1]:.4f}.json"
                  if coords else CACHE_DIR / f"openaq_latest_{city}.json")
    if not force and cache_path.exists():
        if _disk_fresh(cache_path):
            rows = _read_disk_rows(cache_path)
            if rows is not None:
                return rows
        else:
            try:
                age = time.time() - cache_path.stat().st_mtime
            except OSError:
                age = None
            if age is not None and age < DISK_CACHE_TTL_SECONDS * 4:
                rows = _read_disk_rows(cache_path)
                if rows is not None:
                    _schedule_latest_table_refresh(city, max_locations, fresh_hours, cache_path,
                                                   coords=coords, process_key=process_key)
                    return rows
    return _fetch_latest_table_network(city, max_locations, fresh_hours, cache_path, coords=coords)


def _fetch_latest_table_network(city, max_locations, fresh_hours, cache_path, coords=None):
    from datetime import timedelta as _td
    cutoff = datetime.now(timezone.utc) - _td(hours=fresh_hours)
    locations = (fetch_locations_near(coords[0], coords[1], pages=3) if coords
                 else fetch_city_locations(city))
    # Cheap pre-filter (no network): fresh by datetimeLast and has NAQI sensors.
    # Level 3.64: cap candidates at max_locations (was 2x). Every per-location
    # fetch pays the global 1.1s pacing slot, so 24 candidates floored a cold
    # /live at ~26s; candidates are pre-filtered fresh, so 12 suffices.
    candidates = []
    for _, loc in locations.iterrows():
        if len(candidates) >= max_locations:
            break
        if location_is_fresh(loc.get("datetime_last_utc"), cutoff) and relevant_sensors(loc):
            candidates.append(loc.to_dict())

    def _fetch_one(loc):
        sensors = relevant_sensors(loc)
        by_id = {s["sensor_id"]: s for s in sensors}
        try:
            payload = _get(f"/locations/{int(loc['location_id'])}/latest", {"limit": 100})
        except Exception:
            return None
        latest = parse_latest(payload, by_id)
        if not latest:
            return None
        stamps = [r["datetime_utc"] for r in latest if r.get("datetime_utc")]
        if stamps and not location_is_fresh(max(stamps), cutoff):
            return None
        medians = {r["aqi_name"]: r["value_ugm3"] for r in latest if r["value_ugm3"] is not None}
        aqi, category, dominant = _aqi_from_medians(medians)
        return {
            "location": loc["name"], "locality": loc.get("locality") or city,
            "datetime_utc": max(stamps) if stamps else None,
            "parameters": {k: (round(v, 2) if v is not None else None) for k, v in medians.items()},
            "aqi": aqi, "category": category, "dominant": dominant,
        }

    with ThreadPoolExecutor(max_workers=6) as pool:
        collected = [row for row in pool.map(_fetch_one, candidates) if row is not None]
    best_by_name = {}
    for row in collected:
        prev = best_by_name.get(row["location"])
        if prev is None or (row["datetime_utc"] or "") > (prev["datetime_utc"] or ""):
            best_by_name[row["location"]] = row
    rows = list(best_by_name.values())[:max_locations]
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = cache_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps({"fetched_at": datetime.now(timezone.utc).isoformat(),
                                        "rows": rows}, default=str), encoding="utf-8")
        tmp_path.replace(cache_path)  # Level 3.71: atomic (bg refresh may overlap reads)
    except Exception:
        pass  # cache write failure must never break the live response
    return rows


def build_openaq_frame(city, days=14, max_locations=15, use_cache=True):
    lat, lon = CITY_COORDS[city]
    cache_path = CACHE_DIR / f"openaq_frame_{city}_{days}d.csv.gz"
    return _build_openaq_frame_impl(lat, lon, city, days, max_locations, use_cache, cache_path)


def build_openaq_frame_coords(lat, lon, city_label, days=14, max_locations=15, use_cache=True):
    """Level 3.85/3.86: frame for explicit coordinates (worldwide OpenAQ mode)."""
    cache_path = CACHE_DIR / f"openaq_frame_geo_{lat:.4f}_{lon:.4f}_{days}d.csv.gz"
    return _build_openaq_frame_impl(lat, lon, city_label, days, max_locations, use_cache, cache_path)


def _build_openaq_frame_impl(lat, lon, city, days, max_locations, use_cache, cache_path):
    """Last `days` of OpenAQ hourly measurements -> Level-2 frame schema (measured).

    Weather columns are filled from the Open-Meteo weather-forecast history
    (same source as live mode); AQI is computed from OpenAQ-measured pollutant
    medians across the city's locations each hour. Results are disk-cached for
    DISK_CACHE_TTL_SECONDS (survives restarts); pass use_cache=False to refetch
    (the ingestion job does this so accumulated segments are always fresh).
    """
    if use_cache and _disk_fresh(cache_path):
        try:
            return pd.read_csv(cache_path, parse_dates=["Timestamp"])
        except Exception:
            pass  # corrupt cache -> rebuild below
    locations = fetch_locations_near(lat, lon, pages=2)
    if locations.empty:
        raise RuntimeError(f"OpenAQ returned no locations within 25 km of {city}.")
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    if "datetime_last_utc" in locations.columns:
        fresh_mask = locations["datetime_last_utc"].map(lambda v: location_is_fresh(v, start))
        if fresh_mask.any():
            locations = locations[fresh_mask].reset_index(drop=True)
    def fmt(d):
        return d.strftime("%Y-%m-%dT%H:%M:%SZ")
    per_param = {name: [] for name in PARAM_MAP.values()}
    # Only AQI-relevant sensors for the frame (~5-7 per location; NO/NOx skipped
    # to halve request count against the 60/min free-tier limit).
    frame_params = {"pm25", "pm10", "no2", "so2", "o3", "co", "nh3"}
    tasks = []
    for _, loc in locations.head(max_locations).iterrows():
        for sensor in relevant_sensors(loc):
            if sensor["parameter"] in frame_params:
                tasks.append((loc["location_id"], sensor))

    def _fetch_sensor(task):
        location_id, sensor = task
        try:
            payload = _get(f"/sensors/{int(sensor['sensor_id'])}/hours", {
                "datetime_from": fmt(start), "datetime_to": fmt(now), "limit": 1000, "page": 1})
        except Exception:
            return sensor["aqi_name"], None
        series = parse_hourly(payload, sensor["parameter"], sensor["units"])
        if series.empty:
            return sensor["aqi_name"], None
        series = series.assign(location_id=location_id)
        return sensor["aqi_name"], series

    # Parallel fetch, but request starts are paced in _get() to the free-tier
    # 60/min limit; pool.map() keeps results deterministic.
    with ThreadPoolExecutor(max_workers=6) as pool:
        for aqi_name, series in pool.map(_fetch_sensor, tasks):
            if series is not None:
                per_param[aqi_name].append(series)
    hourly_rows = {}
    station_counts = {}
    for aqi_name, frames in per_param.items():
        if not frames:
            continue
        combined = pd.concat(frames, ignore_index=True)
        combined["Hour"] = combined["Timestamp"].dt.floor("h")
        grouped = combined.groupby("Hour", as_index=False).agg(
            value=("value_ugm3", "median"), nloc=("location_id", "nunique"))
        for _, r in grouped.iterrows():
            hourly_rows.setdefault(r["Hour"], {})[aqi_name] = r["value"]
            if aqi_name == "PM2.5":
                station_counts[r["Hour"]] = r["nloc"]
    if not hourly_rows:
        raise RuntimeError(f"OpenAQ returned no hourly measurements for {city} in the last {days} days.")
    idx = pd.date_range(min(hourly_rows), max(hourly_rows), freq="h")
    frame = pd.DataFrame(index=idx).reset_index(names="Timestamp")
    frame["City"] = city
    aqi_values = []
    pollutant_rows = pd.DataFrame(hourly_rows).T.reset_index(names="Timestamp")
    for _, row in pollutant_rows.iterrows():
        med = {k: (None if pd.isna(row.get(k)) else float(row.get(k)))
               for k in PARAM_MAP.values() if k in pollutant_rows.columns}
        aqi, _c, _d = _aqi_from_medians(med)
        aqi_values.append(aqi)
    aqi_by_ts = {ts: a for ts, a in zip(pollutant_rows["Timestamp"], aqi_values)}
    frame["AQI"] = frame["Timestamp"].map(aqi_by_ts)
    frame["stations_reporting"] = frame["Timestamp"].map(station_counts)
    # Weather history (Open-Meteo forecast API, past_days) -- same source as live mode.
    from forecasting.live_forecast import _fetch_openmeteo_hourly
    weather_vars = ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                    "wind_direction_10m,surface_pressure,precipitation")
    w_raw = _fetch_openmeteo_hourly("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
        "hourly": weather_vars, "past_days": days, "forecast_days": 1})
    weather = w_raw.rename(columns={
        "temperature_2m": "temp_c", "relative_humidity_2m": "humidity_pct",
        "wind_speed_10m": "wind_speed_kph", "wind_direction_10m": "wind_direction_deg",
        "surface_pressure": "pressure_hpa", "precipitation": "precipitation_mm"})
    keep = ["Timestamp", "temp_c", "humidity_pct", "wind_speed_kph",
            "wind_direction_deg", "pressure_hpa", "precipitation_mm"]
    weather = weather[[c for c in keep if c in weather.columns]]
    frame = frame.merge(weather, on="Timestamp", how="left")
    from forecasting.live_forecast import _complete_hourly_grid
    cols = ["City", "Timestamp", "AQI", "stations_reporting"] + [c for c in keep if c != "Timestamp" and c in frame.columns]
    result = _complete_hourly_grid(frame[cols].sort_values("Timestamp"))
    if use_cache:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            result.to_csv(cache_path, index=False, compression="gzip")
        except Exception:
            pass  # cache write failure must never break the response
    return result


def main():
    import sys
    city = sys.argv[sys.argv.index("--city") + 1] if "--city" in sys.argv else "Delhi"
    if not is_configured():
        print("OPENAQ_API_KEY is not set.")
        print("Get a free key: https://explore.openaq.org -> sign up -> Settings -> API key.")
        print("Then set it in your shell ($env:OPENAQ_API_KEY='...') or in a .env file next to app.py.")
        return 2
    table = fetch_city_latest_table(city)
    print(f"OpenAQ latest measured locations near {city}: {len(table)}")
    for row in table:
        print(f"  {row['location']} ({row['locality']}) AQI={row['aqi']} {row['category']} "
              f"PM2.5={row['parameters'].get('PM2.5')} at {row['datetime_utc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
