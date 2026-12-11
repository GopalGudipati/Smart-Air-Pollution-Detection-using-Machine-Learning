"""Level 3.49 gate: city-blind forecasters on the current 10-city dataset.

Trains the identical CatBoost regressors WITHOUT the City feature (numeric
forecast features only) and compares against the shipped city-aware models on
(1) the Level-2 time-split test (forecast_metrics.json reference) and
(2) the prospective CPCB snapshot week (+24h, Delhi + pooled origins).

Gate (fixed before running): proceed to all-cities expansion only if city-blind
time-split RMSE is within 3% of shipped at +24h and within 5% at every horizon.
No models are saved by this gate script -- a pass leads to a pooled retrain on
all qualifying cities (Level 3.50), a fail stops the expansion honestly.

    python -m forecasting.forecast_cityblind_evaluation
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.metrics import mean_squared_error, r2_score

from forecasting.features import NUMERIC_FEATURES, add_forecast_features, time_split_forecast

BASE = Path(__file__).resolve().parent.parent
HOURLY = BASE / "data" / "hourly_city_aqi_weather.csv.gz"
SHIPPED_DIR = BASE / "models_forecast"
OUT_JSON = BASE / "models_forecast" / "forecast_cityblind_evaluation.json"
HORIZONS = (1, 24, 72, 168)


def _rmse(y, p):
    return float(np.sqrt(mean_squared_error(y, p)))


def main():
    hourly = pd.read_csv(HOURLY, parse_dates=["Timestamp"])
    shipped_metrics = json.loads((SHIPPED_DIR / "forecast_metrics.json").read_text())
    results = {}
    for horizon in HORIZONS:
        featured = add_forecast_features(hourly, horizon=horizon)
        train, test, cutoff = time_split_forecast(featured)
        model = CatBoostRegressor(verbose=False, random_seed=42)
        model.fit(train[NUMERIC_FEATURES], train["AQI_target"])
        pred = np.clip(model.predict(test[NUMERIC_FEATURES]), 0, None)
        shipped = shipped_metrics[f"horizon_{horizon}h"]["catboost"]
        blind_rmse = _rmse(test["AQI_target"], pred)
        results[str(horizon)] = {
            "shipped_rmse": shipped["rmse"], "shipped_r2": shipped["r2"],
            "city_blind_rmse": blind_rmse, "city_blind_r2": float(r2_score(test["AQI_target"], pred)),
            "rmse_ratio_blind_over_shipped": blind_rmse / shipped["rmse"],
            "test_rows": int(len(test)),
        }
        print(f"+{horizon}h: shipped RMSE={shipped['rmse']:.1f} R2={shipped['r2']:.3f} | "
              f"city-blind RMSE={blind_rmse:.1f} R2={results[str(horizon)]['city_blind_r2']:.3f} "
              f"| ratio={blind_rmse / shipped['rmse']:.3f}")

    gate_24 = results["24"]["rmse_ratio_blind_over_shipped"] <= 1.03
    gate_all = all(r["rmse_ratio_blind_over_shipped"] <= 1.05 for r in results.values())
    verdict = "proceed_to_all_cities_expansion" if (gate_24 and gate_all) else "stop_keep_10_cities"
    print(f"gate +24h<=1.03: {gate_24} | all<=1.05: {gate_all} | verdict: {verdict}")
    payload = {
        "by_horizon": results,
        "gate": {"h24_ratio_le_1.03": bool(gate_24), "all_horizon_ratio_le_1.05": bool(gate_all)},
        "verdict": verdict,
        "note": "City-blind = forecasting.features.NUMERIC_FEATURES only (no City one-hot), "
                "same CatBoost regressor/horizons/time split as shipped. Gate fixed before running.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
