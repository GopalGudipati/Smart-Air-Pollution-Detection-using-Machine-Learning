"""Level-3.5: feed fresh origins into the Level-2 forecaster.

Three origins/modes, all producing the same frame schema the Level-2
features expect (City, Timestamp, AQI, stations_reporting, weather...):

``dataset``  (existing behaviour) Last hour of the 2017-2023 CPCB training set.
``snapshot`` Measured CPCB 15-min snapshot (Dec 2025 week) aggregated to
             city-hour median AQI (per-row NAQI via aqi.py, then hourly
             median), ERA5 weather for that week. Origin = 2026-01-01.
             This is the freshest *measured* origin available keyless.
``live``     Experimental: last 14 days of CAMS-model AQI (computed from
             CAMS PM2.5/PM10/NO2/SO2/O3/CO with the same NAQI breakpoints)
             + Open-Meteo weather-forecast API history, origin = current
             hour. CAMS is a ~45 km model over India, not ground truth, and
             the Level-2 model was trained on CPCB measurements -- expect
             domain shift. ``validate_cams_vs_snapshot`` quantifies it.

CPCB direct-portal ingestion was probed 2026-12-10: the dataRepository
endpoints used by Vonter/india-cpcb-aqi's fetch.py now return HTTP 404
(the CCR portal was redesigned), so the snapshot file is the reliable
measured source. See README_LEVEL35.md.
"""
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from aqi import compute_aqi
from forecasting import live as live_mod
from forecasting.cities import CITY_COORDS
from forecasting.data import fetch_weather_city

AQ_VARS = "pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide"
AQ_RENAME = {"pm2_5": "pm2_5_cams", "pm10": "pm10_cams", "nitrogen_dioxide": "no2_cams",
             "ozone": "o3_cams", "sulphur_dioxide": "so2_cams", "carbon_monoxide": "co_cams_ugm3"}


def _aqi_from_pollutant_rows(df, column_map):
    """column_map: NAQI pollutant -> source column. Returns int AQI (capped 500) or NaN."""
    sub = pd.DataFrame({aqi_col: df[src] for aqi_col, src in column_map.items() if src in df.columns})
    if "CO" in sub.columns and "co_cams_ugm3" in column_map.values():
        sub["CO"] = pd.to_numeric(sub["CO"], errors="coerce") / 1000.0  # CAMS CO is µg/m³; NAQI uses mg/m³
    labels = sub.apply(compute_aqi, axis=1, result_type="expand")
    return pd.to_numeric(labels[0], errors="coerce")


def _complete_hourly_grid(frame):
    if frame.empty:
        return frame
    frame = frame.sort_values("Timestamp").drop_duplicates(subset=["Timestamp"], keep="last")
    full = pd.date_range(frame["Timestamp"].min(), frame["Timestamp"].max(), freq="h")
    out = frame.set_index("Timestamp").reindex(full)
    out.index.name = "Timestamp"
    return out.reset_index()


# ------------------------------------------------------------------ snapshot
def snapshot_city_hourly_aqi(snapshot_df, city):
    """City-hour median measured AQI from the 15-min CPCB snapshot."""
    actual = next((c for c in snapshot_df["City"].dropna().unique()
                   if str(c).strip() == str(city).strip()), city)
    sub = snapshot_df[snapshot_df["City"] == actual].copy()
    if sub.empty:
        return sub
    sub["AQI_row"] = _aqi_from_pollutant_rows(
        sub, {"PM2.5": "PM2.5", "PM10": "PM10", "NO2": "NO2", "SO2": "SO2",
              "CO": "CO", "O3": "O3", "NH3": "NH3"})
    sub["Hour"] = sub["Timestamp"].dt.floor("h").dt.tz_localize(None)
    hourly = (sub.dropna(subset=["AQI_row"])
              .groupby("Hour", as_index=False)
              .agg(AQI=("AQI_row", "median"),
                   stations_reporting=("Station Name", "nunique")))
    hourly = hourly.rename(columns={"Hour": "Timestamp"})
    hourly["City"] = city
    return hourly[["City", "Timestamp", "AQI", "stations_reporting"]]


def snapshot_weather_hourly(snapshot_df, city):
    """Hourly medians of the snapshot's own meteorology (Level 3.50, no coords needed).

    Normalised snapshot columns carry station instruments: temp_c/humidity_pct/
    wind_direction_deg as-is, WS renamed wind_speed_kph but still in m/s (x3.6 -> km/h),
    RF renamed rainfall_mm (= precipitation_mm), BP renamed pressure_mmhg (x1.33322 -> hPa).
    """
    actual = next((c for c in snapshot_df["City"].dropna().unique()
                   if str(c).strip() == str(city).strip()), city)
    sub = snapshot_df[snapshot_df["City"] == actual].copy()
    if sub.empty:
        return sub
    sub["Hour"] = sub["Timestamp"].dt.floor("h").dt.tz_localize(None)
    hourly = sub.groupby("Hour", as_index=False).median(numeric_only=True).rename(columns={"Hour": "Timestamp"})

    def _col(name, scale=1.0):
        return hourly[name] * scale if name in hourly.columns else np.nan

    out = pd.DataFrame({
        "City": city, "Timestamp": hourly["Timestamp"],
        "temp_c": _col("temp_c"), "humidity_pct": _col("humidity_pct"),
        "wind_speed_kph": _col("wind_speed_kph", 3.6),
        "wind_direction_deg": _col("wind_direction_deg"),
        "pressure_hpa": _col("pressure_mmhg", 1.33322),
        "precipitation_mm": _col("rainfall_mm"),
    })
    return out.sort_values("Timestamp").reset_index(drop=True)


def build_snapshot_frame(city, snapshot_df=None):
    """Measured snapshot week + weather, ready for add_forecast_features.

    Coordinate cities keep the ERA5 weather merge (unchanged behaviour); other
    snapshot cities fall back to the snapshot's own measured meteorology (3.50).
    """
    if snapshot_df is None:
        snapshot_df = live_mod.load_snapshot()
    # Level 3.82: start the ERA5 weather fetch before the aggregation below.
    # Its date range comes from a cheap slice of the raw snapshot (same
    # min/max dates as the aggregated hourly frame), so the network call
    # overlaps the ~0.6-0.9s groupby/NAQI compute instead of following it.
    # Error precedence is unchanged: aggregation errors surface first, and
    # the empty-city early return never waits for the weather future.
    weather_pool = None
    weather_future = None
    if city in CITY_COORDS:
        stamps = snapshot_df.loc[snapshot_df["City"] == city, "Timestamp"]
        if not stamps.empty:
            weather_pool = ThreadPoolExecutor(max_workers=1)
            weather_future = weather_pool.submit(
                fetch_weather_city, city,
                stamps.min().date().isoformat(), stamps.max().date().isoformat())
    try:
        hourly = snapshot_city_hourly_aqi(snapshot_df, city)
        if hourly.empty:
            return hourly
        if weather_future is not None:
            weather = weather_future.result()
        else:
            weather = snapshot_weather_hourly(snapshot_df, city)
    finally:
        if weather_pool is not None:
            weather_pool.shutdown(wait=False)
    merged = hourly.merge(weather, on=["City", "Timestamp"], how="left")
    return _complete_hourly_grid(merged.sort_values("Timestamp"))


def snapshot_daily_city_pollutants(snapshot_df, cities):
    """City-day median pollutants from the 15-min CPCB snapshot, with NAQI labels.

    Returns one row per city-day with Level-1 schema columns (City, Date,
    pollutants..., month, dayofweek) plus AQI/AQI_Category/AQI_Category_Name/
    Dominant_Pollutant computed via aqi.compute_aqi on the daily medians.
    Used for the Level-1 future-holdout evaluation (Level 3.14).
    """
    cols = [c for c in ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
                        "Benzene", "Toluene", "Xylene"] if c in snapshot_df.columns]
    sub = snapshot_df[snapshot_df["City"].isin(cities)].copy()
    if sub.empty:
        return sub
    sub["Date"] = sub["Timestamp"].dt.floor("D")
    daily = sub.groupby(["City", "Date"], as_index=False)[cols].median()
    labels = daily.apply(compute_aqi, axis=1, result_type="expand")
    labels.columns = ["AQI", "AQI_Category", "AQI_Category_Name", "Dominant_Pollutant"]
    daily = pd.concat([daily.reset_index(drop=True), labels], axis=1)
    daily = daily[daily["AQI_Category"].notna()].copy()
    daily["AQI_Category"] = daily["AQI_Category"].astype(int)
    daily["month"] = daily["Date"].dt.month
    try:
        daily["dayofweek"] = daily["Date"].dt.day_of_week
    except AttributeError:  # pandas < 2.2
        daily["dayofweek"] = daily["Date"].dt.dayofweek
    return daily.sort_values(["City", "Date"]).reset_index(drop=True)


# ------------------------------------------------------------------ live CAMS
def _fetch_openmeteo_hourly(base_url, params):
    url = base_url + "?" + urllib.parse.urlencode(params)
    payload = live_mod._fetch_json(url, timeout=20)  # Level 3.81: was 90s (proxy/worker budget)
    hourly = payload.get("hourly", {})
    df = pd.DataFrame(hourly)
    if "time" not in df.columns:
        return pd.DataFrame(columns=["Timestamp"])
    df["Timestamp"] = pd.to_datetime(df["time"], errors="coerce")
    return df


def fetch_cams_hourly_coords(lat, lon, extra_params):
    """CAMS hourly for explicit coordinates (Level 3.85: CAMS is global)."""
    params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
              "hourly": AQ_VARS, **extra_params}
    raw = _fetch_openmeteo_hourly("https://air-quality-api.open-meteo.com/v1/air-quality", params)
    if raw.empty:
        return raw
    return raw.rename(columns=AQ_RENAME)


def fetch_cams_hourly(city, extra_params):
    lat, lon = CITY_COORDS[city]
    return fetch_cams_hourly_coords(lat, lon, extra_params)


def build_live_frame(city, days=14):
    """Last `days` of CAMS-derived AQI + weather-forecast-API history to now."""
    lat, lon = CITY_COORDS[city]
    return build_live_frame_coords(lat, lon, city, days=days)


def build_live_frame_coords(lat, lon, city_label, days=14):
    """build_live_frame for explicit coordinates (Level 3.86: worldwide)."""
    now_hour = pd.Timestamp.now(tz="Asia/Kolkata").floor("h").tz_localize(None)
    weather_vars = ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                    "wind_direction_10m,surface_pressure,precipitation")
    w_params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
                "hourly": weather_vars, "past_days": days, "forecast_days": 1}
    # Level 3.74: fetch CAMS + weather histories concurrently (error
    # precedence unchanged: the CAMS result/exception surfaces first).
    with ThreadPoolExecutor(max_workers=2) as pool:
        aq_future = pool.submit(fetch_cams_hourly_coords, lat, lon, {"past_days": days, "forecast_days": 1})
        w_future = pool.submit(_fetch_openmeteo_hourly,
                               "https://api.open-meteo.com/v1/forecast", w_params)
        aq = aq_future.result()
        w_raw = w_future.result()
    aq["AQI"] = _aqi_from_pollutant_rows(
        aq, {"PM2.5": "pm2_5_cams", "PM10": "pm10_cams", "NO2": "no2_cams",
             "SO2": "so2_cams", "CO": "co_cams_ugm3", "O3": "o3_cams"})
    weather = w_raw.rename(columns={
        "temperature_2m": "temp_c", "relative_humidity_2m": "humidity_pct",
        "wind_speed_10m": "wind_speed_kph", "wind_direction_10m": "wind_direction_deg",
        "surface_pressure": "pressure_hpa", "precipitation": "precipitation_mm"})
    keep_w = ["Timestamp", "temp_c", "humidity_pct", "wind_speed_kph",
              "wind_direction_deg", "pressure_hpa", "precipitation_mm"]
    weather = weather[[c for c in keep_w if c in weather.columns]]
    merged = aq.merge(weather, on="Timestamp", how="outer")
    merged = merged[(merged["Timestamp"] >= now_hour - pd.Timedelta(days=days)) &
                    (merged["Timestamp"] <= now_hour)]
    merged["City"] = city_label
    merged["stations_reporting"] = np.nan  # CAMS is a grid model; no stations report it
    frame = merged[["City", "Timestamp", "AQI", "stations_reporting"] +
                   [c for c in keep_w if c != "Timestamp" and c in merged.columns]]
    return _complete_hourly_grid(frame.sort_values("Timestamp"))


# ------------------------------------------------------------------ validation
def validate_cams_vs_snapshot(city, snapshot_df=None):
    """Domain-shift check: CAMS-derived AQI vs measured CPCB AQI over the snapshot week."""
    if snapshot_df is None:
        snapshot_df = live_mod.load_snapshot()
    measured = snapshot_city_hourly_aqi(snapshot_df, city)
    if measured.empty:
        return None
    aq = fetch_cams_hourly(city, {"start_date": measured["Timestamp"].min().date().isoformat(),
                                  "end_date": measured["Timestamp"].max().date().isoformat()})
    aq["AQI_cams"] = _aqi_from_pollutant_rows(
        aq, {"PM2.5": "pm2_5_cams", "PM10": "pm10_cams", "NO2": "no2_cams",
             "SO2": "so2_cams", "CO": "co_cams_ugm3", "O3": "o3_cams"})
    both = measured.merge(aq[["Timestamp", "AQI_cams"]], on="Timestamp", how="inner").dropna()
    if len(both) < 24:
        return {"city": city, "n_hours": int(len(both)), "note": "insufficient overlap"}
    diff = both["AQI_cams"] - both["AQI"]
    return {
        "city": city, "n_hours": int(len(both)),
        "correlation": float(both["AQI"].corr(both["AQI_cams"])),
        "rmse": float(np.sqrt((diff ** 2).mean())),
        "mae": float(diff.abs().mean()),
        "bias_cams_minus_cpcb": float(diff.mean()),
        "mean_cpcb_aqi": float(both["AQI"].mean()), "mean_cams_aqi": float(both["AQI_cams"].mean()),
    }
