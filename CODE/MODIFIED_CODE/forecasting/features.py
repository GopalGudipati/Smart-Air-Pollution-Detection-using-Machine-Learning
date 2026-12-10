"""Feature engineering for hourly AQI forecasting.

Forecast origin = time t (the last hour for which AQI + weather are known).
Target = AQI at t + HORIZON hours (direct forecasting, one model per horizon).
Every feature uses only data at or before t -- rolling windows include the
current hour but nothing from the future -- so there is no leakage.
"""
import pandas as pd

DEFAULT_HORIZON = 24

LAG_HOURS = [1, 2, 3, 6, 12, 24, 48, 168]
WEATHER_COLUMNS = ["temp_c", "humidity_pct", "wind_speed_kph", "wind_direction_deg",
                   "pressure_hpa", "precipitation_mm"]

NUMERIC_FEATURES = (
    ["AQI_current"]
    + [f"AQI_lag{h}" for h in LAG_HOURS]
    + ["AQI_roll24_mean", "AQI_roll24_std", "AQI_roll168_mean", "AQI_roll168_std",
       "AQI_diff_1h", "AQI_diff_24h", "stations_reporting"]
    + WEATHER_COLUMNS
    + ["wind_speed_roll24_mean", "temp_roll24_mean", "humidity_roll24_mean"]
    + ["hour", "month", "dayofweek_target", "is_weekend_target"]
)
CATEGORICAL_FEATURES = ["City"]
FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES
TARGET = "AQI_target"


def add_forecast_features(df, horizon=DEFAULT_HORIZON):
    """df must be sorted by City/Timestamp on a complete hourly grid per city."""
    out = df.sort_values(["City", "Timestamp"]).copy()
    out["target_timestamp"] = out["Timestamp"] + pd.Timedelta(hours=horizon)
    out["hour"] = out["Timestamp"].dt.hour
    out["month"] = out["Timestamp"].dt.month
    try:
        _dow = out["Timestamp"].dt.day_of_week
    except AttributeError:  # pandas < 2.2
        _dow = out["Timestamp"].dt.dayofweek
    target_dow = (_dow + horizon // 24) % 7
    out["dayofweek_target"] = target_dow
    out["is_weekend_target"] = (target_dow >= 5).astype(int)

    pieces = []
    for _city, grp in out.groupby("City", sort=False):
        g = grp.copy()
        aqi = g["AQI"]
        g["AQI_current"] = aqi
        for h in LAG_HOURS:
            g[f"AQI_lag{h}"] = aqi.shift(h)
        g["AQI_roll24_mean"] = aqi.rolling(24, min_periods=1).mean()
        g["AQI_roll24_std"] = aqi.rolling(24, min_periods=12).std()
        g["AQI_roll168_mean"] = aqi.rolling(168, min_periods=24).mean()
        g["AQI_roll168_std"] = aqi.rolling(168, min_periods=48).std()
        g["AQI_diff_1h"] = aqi - aqi.shift(1)
        g["AQI_diff_24h"] = aqi - aqi.shift(24)
        # Weather rolling means use current + past weather only.
        if "wind_speed_kph" in g:
            g["wind_speed_roll24_mean"] = g["wind_speed_kph"].rolling(24, min_periods=1).mean()
        if "temp_c" in g:
            g["temp_roll24_mean"] = g["temp_c"].rolling(24, min_periods=1).mean()
        if "humidity_pct" in g:
            g["humidity_roll24_mean"] = g["humidity_pct"].rolling(24, min_periods=1).mean()
        g[TARGET] = aqi.shift(-horizon)
        pieces.append(g)
    featured = pd.concat(pieces, ignore_index=True)
    for col in NUMERIC_FEATURES:
        if col not in featured.columns:
            featured[col] = pd.NA
    return featured


def time_split_forecast(featured, test_fraction=0.20):
    """Train: target_time <= cutoff. Test: origin_time >= cutoff. Gap rows dropped."""
    start, end = featured["Timestamp"].min(), featured["Timestamp"].max()
    cutoff = start + (1 - test_fraction) * (end - start)
    train = featured[(featured["target_timestamp"] <= cutoff) & featured[TARGET].notna()]
    test = featured[(featured["Timestamp"] >= cutoff) & featured[TARGET].notna()]
    return train.reset_index(drop=True), test.reset_index(drop=True), cutoff


def category_for_aqi(value):
    """CPCB category name for a (predicted) AQI value."""
    if value is None or pd.isna(value):
        return None
    if value <= 50:
        return "Good"
    if value <= 100:
        return "Satisfactory"
    if value <= 200:
        return "Moderate"
    if value <= 300:
        return "Poor"
    if value <= 400:
        return "Very Poor"
    return "Severe"
