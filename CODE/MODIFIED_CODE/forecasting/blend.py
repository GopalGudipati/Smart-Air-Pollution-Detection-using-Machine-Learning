"""Blended forecaster: alpha * ML model + (1 - alpha) * persistence.

Persistence = the AQI_current feature (last measured hour), already present in
the Level-2 feature frame. Evaluation (forecasting/blend_evaluation.py,
README_LEVEL39.md): alpha tuned on the 2022-23 test segment is 0.9 at every
horizon but does NOT transfer to future segments (snapshot week +24h RMSE
57.4 at alpha=0.9 vs 47.7 persistence), whereas the equal blend alpha=0.5 is
near-best on every segment/horizon (and beats both components on the OpenAQ
segment at +24h/+72h). The app therefore uses alpha=0.5 as a robust default --
a retrospective choice across the three evaluated segments, to be re-validated
on the next future segment.

The wrapper is applied at runtime around any fitted Level-2 pipeline, so no
extra model files are stored. predict() accepts the FEATURES DataFrame (as in
app.py); with plain arrays (no AQI_current column) it falls back to the model.
"""
import numpy as np
import pandas as pd


def blend_interval(current_aqi, q_low, q_high, alpha=0.5, point=None):
    """Blend a quantile interval with persistence, mirroring BlendedForecaster.

    lo/hi are blended with the same alpha, clipped at 0, sorted (quantile
    crossing is possible), and widened to include the blended point forecast
    when given. Non-finite quantile inputs fall back to the point forecast.
    """
    def _blend(q):
        if q is None or not np.isfinite(q):
            return None
        return alpha * float(q) + (1.0 - alpha) * float(current_aqi)

    lo, hi = _blend(q_low), _blend(q_high)
    if lo is None and hi is None:
        lo = hi = float(point) if point is not None else float(current_aqi)
    elif lo is None:
        lo = hi
    elif hi is None:
        hi = lo
    lo, hi = max(0.0, min(lo, hi)), max(0.0, max(lo, hi))
    if point is not None and np.isfinite(point):
        lo, hi = min(lo, float(point)), max(hi, float(point))
    return lo, hi


class BlendedForecaster:
    def __init__(self, base_model, alpha=0.5):
        self.base_model = base_model
        self.alpha = float(alpha)

    def predict(self, X):
        model_pred = np.asarray(self.base_model.predict(X), dtype=float).ravel()
        if hasattr(X, "columns") and "AQI_current" in X.columns:
            persistence = pd.to_numeric(X["AQI_current"], errors="coerce").to_numpy(dtype=float)
            blended = self.alpha * model_pred + (1.0 - self.alpha) * persistence
            blended = np.where(np.isfinite(persistence), blended, model_pred)
        else:
            blended = model_pred
        return np.clip(blended, 0, None)
