"""Level-3 live data layer.

Two live(-ish) sources, both free and keyless, clearly labelled in the UI:

1. Open-Meteo APIs (fetched at request time, cached 30 minutes):
   - Weather forecast API: current + hourly forecast (temperature, humidity,
     wind, pressure, precipitation) for a city's coordinates.
   - Air Quality API (Copernicus CAMS): current + hourly forecast of PM2.5,
     PM10, NO2, O3, SO2, CO. For India this is the ~45 km CAMS *global model*
     output -- a model forecast, NOT a CPCB ground measurement. The dashboard
     labels it as such everywhere.
2. CPCB 15-minute snapshot (Vonter/india-cpcb-aqi, data/latest-air-quality.parquet):
   a static file covering one week (2025-12-24 23:45 UTC .. 2025-12-31 23:45 UTC)
   of measured pollutants + meteorology at 543 stations. Used for the
   "latest measured" station table and a measured city NAQI (Level-1 aqi.py).
   Its timestamps are always displayed so nobody mistakes it for live data.

Cache: module-level dict with a 30-minute TTL -- the first /live visit (or
?refresh=1) refetches; later visits reuse. `python -m forecasting.refresh_live`
forces a fetch and writes data/live_snapshot.json for offline inspection.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

from aqi import CATEGORIES, HEALTH_ADVISORY, compute_aqi
from forecasting.cities import CITY_COORDS, FORECAST_CITIES

BASE = Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = BASE / "data" / "latest-air-quality.parquet"
SNAPSHOT_URL = ("https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/"
                "data/latest-air-quality.parquet")
CACHE_TTL_SECONDS = 1800

_CACHE = {}
SNAPSHOT_COLUMN_MAP = {
    "Ozone": "O3", "AT": "temp_c", "RH": "humidity_pct", "WS": "wind_speed_kph",
    "WD": "wind_direction_deg", "RF": "rainfall_mm", "BP": "pressure_mmhg",
}


def _fetch_json(url, timeout=60):
    """GET JSON with bounded retry on 429/5xx/network errors (Level 3.40).

    Render's shared egress IP draws Open-Meteo HTTP 429s (observed production
    live-mode failures); transient bursts clear within seconds, while a
    persistent quota still surfaces as the caller's graceful error after the
    final attempt. Non-retryable 4xx raise immediately. Total wait is capped
    at ~3 s of sleeps (Retry-After honoured up to 3 s): the first deployment
    allowed up to 70 s of waits and Render's proxy timed out into an HTML 502
    gateway page instead of the app's JSON error -- waits must stay well
    under the proxy limit (post-deploy finding, Level 3.40 fixup).
    """
    delays = (1.0, 2.0)
    last_exc = None
    for attempt in range(3):
        wait = delays[min(attempt, len(delays) - 1)]
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "TK123941-air-pollution/level3"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise
            last_exc = exc
            headers = getattr(exc, "headers", None)
            retry_after = headers.get("Retry-After") if headers is not None else None
            if retry_after:
                try:
                    wait = min(float(retry_after), 3.0)
                except (TypeError, ValueError):
                    pass
        except (urllib.error.URLError, OSError) as exc:
            last_exc = exc
        if attempt < 2:
            time.sleep(wait)
    raise last_exc


def _cached(key, producer, force=False):
    now = time.monotonic()
    entry = _CACHE.get(key)
    if entry is not None and not force and (now - entry[0]) < CACHE_TTL_SECONDS:
        return entry[1]
    value = producer()
    _CACHE[key] = (now, value)
    return value


# ---------------------------------------------------------------- Open-Meteo
def fetch_city_live(city, forecast_days=7):
    lat, lon = CITY_COORDS[city]
    return fetch_city_live_coords(lat, lon, city, forecast_days=forecast_days)


def fetch_city_live_coords(lat, lon, city_label, forecast_days=7):
    """fetch_city_live for explicit coordinates (Level 3.87: worldwide dashboard)."""
    weather_vars = "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,surface_pressure,precipitation"
    weather_params = {
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
        "current": weather_vars, "hourly": weather_vars, "forecast_days": forecast_days,
    }
    aq_vars = "pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide"
    aq_params = {
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
        "current": aq_vars, "hourly": aq_vars, "forecast_days": forecast_days,
    }
    weather_url = ("https://api.open-meteo.com/v1/forecast?"
                   + urllib.parse.urlencode(weather_params))
    air_url = ("https://air-quality-api.open-meteo.com/v1/air-quality?"
               + urllib.parse.urlencode(aq_params))
    # Level 3.73: fetch the independent weather/AQ pair concurrently (error
    # precedence unchanged: the weather result/exception surfaces first).
    with ThreadPoolExecutor(max_workers=2) as pool:
        # Level 3.81: 15s per attempt (was default 60s) so a hung upstream
        # degrades to the graceful error path instead of stalling the worker
        # past proxy timeouts (3 attempts + <=3s waits ~= 48s worst case).
        weather_future = pool.submit(_fetch_json, weather_url, 15)
        air_future = pool.submit(_fetch_json, air_url, 15)
        weather = weather_future.result()
        air = air_future.result()

    def hourly_frame(payload, rename):
        df = pd.DataFrame(payload.get("hourly", {})).rename(columns=rename)
        df["Timestamp"] = pd.to_datetime(df.get("time"), errors="coerce")
        return df.dropna(subset=["Timestamp"]).sort_values("Timestamp")

    w_hourly = hourly_frame(weather, {
        "temperature_2m": "temp_c", "relative_humidity_2m": "humidity_pct",
        "wind_speed_10m": "wind_speed_kph", "wind_direction_10m": "wind_direction_deg",
        "surface_pressure": "pressure_hpa", "precipitation": "precipitation_mm"})
    a_hourly = hourly_frame(air, {
        "pm2_5": "pm2_5_cams", "pm10": "pm10_cams", "nitrogen_dioxide": "no2_cams",
        "ozone": "o3_cams", "sulphur_dioxide": "so2_cams", "carbon_monoxide": "co_cams"})
    hourly = w_hourly.merge(a_hourly, on="Timestamp", how="outer").sort_values("Timestamp")
    return {
        "city": city_label,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "weather_current": weather.get("current", {}),
        "aq_current": air.get("current", {}),
        "hourly": hourly,
    }


def get_city_dashboard(city, force=False):
    return _cached(f"dashboard:{city}", lambda: fetch_city_live(city), force=force)


def get_city_dashboard_coords(lat, lon, city_label, force=False):
    """Dashboard cache for explicit coordinates (Level 3.87: worldwide)."""
    return _cached(f"dashboard_geo:{lat:.4f},{lon:.4f}",
                   lambda: fetch_city_live_coords(lat, lon, city_label), force=force)


def fetch_all_cities_current(force=False):
    def producer():
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {city: pool.submit(fetch_city_live, city, 1) for city in FORECAST_CITIES}
            rows = []
            for city, future in futures.items():
                try:
                    data = future.result(timeout=90)
                except Exception:
                    rows.append({"city": city, "lat": CITY_COORDS[city][0],
                                 "lon": CITY_COORDS[city][1], "error": "fetch failed"})
                    continue
                wc, ac = data["weather_current"], data["aq_current"]
                rows.append({
                    "city": city, "lat": CITY_COORDS[city][0], "lon": CITY_COORDS[city][1],
                    "fetched_at": data["fetched_at"],
                    "temp_c": wc.get("temperature_2m"), "humidity_pct": wc.get("relative_humidity_2m"),
                    "wind_speed_kph": wc.get("wind_speed_10m"),
                    "pm2_5_cams": ac.get("pm2_5"), "pm10_cams": ac.get("pm10"),
                    "no2_cams": ac.get("nitrogen_dioxide"),
                })
            return rows
    return _cached("all_cities_current", producer, force=force)


# ---------------------------------------------------------------- CPCB snapshot
def download_snapshot(force=False):
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SNAPSHOT_PATH.exists() and not force:
        return SNAPSHOT_PATH
    urllib.request.urlretrieve(SNAPSHOT_URL, SNAPSHOT_PATH)
    _CACHE.pop("snapshot_df", None)
    return SNAPSHOT_PATH


def _normalise_snapshot(df):
    rename = {}
    for col in df.columns:
        short = col.split(" (")[0].strip()  # 'PM2.5 (µg/m³)' -> 'PM2.5' (unit glyphs may be mojibake)
        rename[col] = SNAPSHOT_COLUMN_MAP.get(short, short)
    df = df.rename(columns=rename)
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="coerce", utc=True).dt.tz_convert("Asia/Kolkata")
    # Downcast for the 512MB free-tier RAM cap: float32 numerics + category strings
    # (360k rows) roughly halves this cached frame without changing medians materially.
    for col in ["City", "State", "Station Name", "Station ID"]:
        if col in df.columns:
            df[col] = df[col].astype("category")
    numeric_cols = df.select_dtypes(include="number").columns
    df[numeric_cols] = df[numeric_cols].astype("float32")
    return df


def load_snapshot(force=False):
    def producer():
        download_snapshot(force=force)
        return _normalise_snapshot(pd.read_parquet(SNAPSHOT_PATH))
    return _cached("snapshot_df", producer, force=force)


def snapshot_city_view(df, city):
    """Latest-per-station measured view for one city + measured city NAQI from medians."""
    sub = df[df["City"] == city]
    if sub.empty:
        return None
    # A station's final row in the file can be all-NaN (station went offline);
    # use its latest row that actually measured a pollutant instead.
    pollutant_present = [c for c in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3", "NH3"] if c in sub.columns]
    if pollutant_present:
        usable = sub[sub[pollutant_present].notna().any(axis=1)]
        if not usable.empty:
            sub = usable
    latest_idx = sub.groupby("Station Name")["Timestamp"].idxmax()
    latest = sub.loc[latest_idx].sort_values("PM2.5", ascending=False)
    pollutant_cols = [c for c in ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "SO2", "CO", "O3"]
                      if c in latest.columns]
    medians = {c: float(latest[c].median()) if latest[c].notna().any() else None for c in pollutant_cols}
    aqi, _idx, category, dominant = compute_aqi(medians)
    station_rows = []
    for _, row in latest.head(12).iterrows():
        station_rows.append({
            "station": row.get("Station Name"),
            "time": row["Timestamp"].strftime("%Y-%m-%d %H:%M") if pd.notna(row.get("Timestamp")) else None,
            **{c: (None if pd.isna(row.get(c)) else round(float(row.get(c)), 2)) for c in pollutant_cols},
            "temp_c": None if pd.isna(row.get("temp_c")) else round(float(row.get("temp_c")), 1),
        })
    return {
        "city": city,
        "stations": int(latest.shape[0]),
        "latest_time": str(latest["Timestamp"].max()),
        "earliest_station_latest": str(latest["Timestamp"].min()),
        "medians": {k: (round(v, 2) if v is not None else None) for k, v in medians.items()},
        "aqi": aqi, "category": category, "dominant": dominant,
        "advisory": HEALTH_ADVISORY.get(category) if category else None,
        "station_rows": station_rows,
        "period_start": str(df["Timestamp"].min()), "period_end": str(df["Timestamp"].max()),
    }


# ---------------------------------------------------------------- SVG chart
def svg_line_chart(times, values, title="", unit="", width=760, height=240, forecast_point=None):
    """Dependency-free SVG line chart (dark-dashboard friendly).

    Missing values break the line instead of being dropped, so the x-axis
    stays honestly spaced in time. `forecast_point=(steps_ahead, value, label)`
    extends the axis by steps_ahead hours and draws a dashed connector to a
    diamond marker at the forecast value (Level 3.10, /forecast page).
    """
    series = [(str(t), (None if v is None or pd.isna(v) else float(v))) for t, v in zip(times, values)]
    vals = [v for _, v in series if v is not None]
    if len(vals) < 2:
        return "<p>Not enough hourly data to draw a chart.</p>"
    if forecast_point is not None:
        vals = vals + [float(forecast_point[1])]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.1 or 1.0
    lo, hi = max(0.0, lo - pad), hi + pad
    left, right, top, bottom = 52, width - 16, 34, height - 30
    n = len(series) + (int(forecast_point[0]) if forecast_point else 0)

    def xy(i, v):
        return left + i * (right - left) / max(n - 1, 1), top + (hi - v) * (bottom - top) / (hi - lo)

    path_parts, prev_valid = [], False
    for i, (_t, v) in enumerate(series):
        if v is None:
            prev_valid = False
            continue
        x, y = xy(i, v)
        path_parts.append(f"{'L' if prev_valid else 'M'}{x:.1f},{y:.1f}")
        prev_valid = True
    path = " ".join(path_parts)
    forecast_svg = ""
    if forecast_point is not None:
        steps, fval, flabel = int(forecast_point[0]), float(forecast_point[1]), str(forecast_point[2])
        fx, fy = xy(len(series) - 1 + steps, fval)
        lx, ly = xy(len(series) - 1, series[-1][1] if series[-1][1] is not None else fval)
        r = 6
        forecast_svg = (
            f'<line class="chart-forecast" x1="{lx:.1f}" y1="{ly:.1f}" x2="{fx:.1f}" y2="{fy:.1f}" stroke="#0284c7" stroke-width="2" stroke-dasharray="5,4"/>'
            f'<polygon class="chart-forecast" points="{fx:.1f},{fy - r:.1f} {fx + r:.1f},{fy:.1f} {fx:.1f},{fy + r:.1f} {fx - r:.1f},{fy:.1f}" fill="#0284c7"/>'
            f'<text class="chart-forecast" x="{fx:.1f}" y="{fy - r - 6:.1f}" fill="#0284c7" font-size="11" text-anchor="end">{escape(flabel)}</text>')
    grid = ""
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gy_val = lo + frac * (hi - lo)
        _gx, gy = xy(0, gy_val)
        grid += (f'<line class="chart-grid" x1="{left}" y1="{gy:.1f}" x2="{right}" y2="{gy:.1f}" stroke="#dbe4ec"/>'
                 f'<text class="chart-axis" x="{left - 6}" y="{gy + 4:.1f}" fill="#5b6b7a" font-size="11" text-anchor="end">{gy_val:.0f}</text>')
    finite = [(i, v) for i, (_t, v) in enumerate(series) if v is not None]
    max_i, max_v = max(finite, key=lambda p: p[1])
    mx, my = xy(max_i, max_v)
    obs_n = len(series)
    x_labels = "".join(
        f'<text class="chart-axis" x="{xy(i, series[i][1] or lo)[0]:.1f}" y="{height - 8}" fill="#5b6b7a" font-size="11" text-anchor="middle">'
        f'{escape(series[i][0])}</text>'
        for i in {0, obs_n // 2, obs_n - 1})
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{escape(title)}">'
        f'<rect class="chart-panel" x="0" y="0" width="{width}" height="{height}" fill="#f8fafc" rx="8"/>'
        f'<text class="chart-title" x="{left}" y="20" fill="#16222e" font-size="14" font-weight="bold">{escape(title)} ({escape(unit)})</text>'
        f'{grid}<path d="{path}" fill="none" stroke="#d97706" stroke-width="2"/>{forecast_svg}'
        f'<circle class="chart-peak" cx="{mx:.1f}" cy="{my:.1f}" r="4" fill="#ff5c5c"/>'
        f'<text class="chart-peak" x="{mx:.1f}" y="{my - 8:.1f}" fill="#b91c1c" font-size="11" text-anchor="middle">peak {max_v:.0f}</text>'
        f'{x_labels}</svg>'
    )


__all__ = ["CATEGORIES", "fetch_city_live", "get_city_dashboard", "fetch_all_cities_current",
           "download_snapshot", "load_snapshot", "snapshot_city_view", "svg_line_chart"]
