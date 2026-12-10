"""CLI hourly-refresh job for the Level-3 dashboard (no scheduler dependency).

    python -m forecasting.refresh_live

Fetches current weather + CAMS air quality for all 10 cities (in parallel),
loads the CPCB snapshot, and writes data/live_snapshot.json with a
fetched_at timestamp. Run this hourly (e.g. Windows Task Scheduler / cron)
in a deployment; the Flask app also auto-refreshes its 30-minute cache on
request, so this file is a durable offline record/fallback, not required
for the page to work.
"""
import json
from pathlib import Path

from forecasting import live
from forecasting.cities import FORECAST_CITIES

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "live_snapshot.json"


def main():
    cities = live.fetch_all_cities_current(force=True)
    df = live.load_snapshot()
    snapshot = {}
    for city in FORECAST_CITIES:
        view = live.snapshot_city_view(df, city)
        if view:
            snapshot[city] = {k: view[k] for k in
                              ("stations", "latest_time", "medians", "aqi", "category", "dominant")}
    payload = {
        "fetched_at": cities[0]["fetched_at"] if cities and "fetched_at" in cities[0] else None,
        "cities_current_cams_weather": cities,
        "cpcb_snapshot_period_ist": [str(df["Timestamp"].min()), str(df["Timestamp"].max())],
        "cpcb_snapshot_city_naqi": snapshot,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print(f"Wrote {OUT}")
    for row in cities:
        print(f"{row['city']:<12} temp={row.get('temp_c')}C humidity={row.get('humidity_pct')}% "
              f"CAMS PM2.5={row.get('pm2_5_cams')} PM10={row.get('pm10_cams')} NO2={row.get('no2_cams')}")
    for city, view in snapshot.items():
        print(f"CPCB snapshot {city:<12} NAQI={view['aqi']} ({view['category']}, dominant {view['dominant']}) "
              f"from {view['stations']} stations, latest {view['latest_time']}")


if __name__ == "__main__":
    main()
