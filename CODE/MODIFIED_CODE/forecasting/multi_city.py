"""Level-3.11: blended forecasts for all dashboard cities at once.

Used by /forecast (dataset/snapshot modes) to render a ranked multi-city table.
The caller supplies per-city frames (City/Timestamp/AQI/weather schema) and an
already-blended pipeline; this module handles per-city feature building and
last-origin prediction, sorted by predicted AQI descending.
"""
import pandas as pd

from forecasting.features import FEATURES, add_forecast_features, category_for_aqi


def predict_all_cities(frames_by_city, pipeline, horizon=24):
    rows = []
    for city, frame in frames_by_city.items():
        if frame is None or len(frame) == 0:
            continue
        featured = add_forecast_features(frame, horizon=horizon)
        usable = featured[featured["AQI_current"].notna()]
        if usable.empty:
            continue
        last = usable.iloc[[-1]]
        predicted = float(pd.Series(pipeline.predict(last[FEATURES])).clip(lower=0).iloc[0])
        rows.append({
            "city": city,
            "origin_time": str(last["Timestamp"].iloc[0]),
            "current_aqi": round(float(last["AQI_current"].iloc[0]), 1),
            "predicted_aqi": round(predicted, 1),
            "category": category_for_aqi(predicted),
        })
    return sorted(rows, key=lambda r: r["predicted_aqi"], reverse=True)
