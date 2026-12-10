"""Indian National AQI (NAQI) computation per CPCB breakpoints.

AQI is the maximum of pollutant sub-indices. Categories:
0 Good (0-50), 1 Satisfactory (51-100), 2 Moderate (101-200),
3 Poor (201-300), 4 Very Poor (301-400), 5 Severe (401-500).

Concentration units: ug/m3 for PM2.5/PM10/NO2/SO2/O3/NH3, mg/m3 for CO.
"""

CATEGORIES = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]

SENSITIVE_GROUPS = ["general", "asthma", "heart", "elderly", "children"]

_GROUP_NOTES = {
    "general": "",
    "asthma": "Asthma: keep your reliever inhaler handy and avoid outdoor exertion when readings spike. ",
    "heart": "Heart condition: avoid heavy outdoor exertion and take breaks in clean indoor air. ",
    "elderly": "Elderly: limit outdoor trips, keep windows closed, and check in with family/carers. ",
    "children": "Children: keep outdoor play indoors on high-AQI days and avoid exercising near traffic. ",
}


def advisory_for(category, group="general"):
    """Health advisory for a NAQI category, personalised by sensitive group (Level 3.11)."""
    if category not in HEALTH_ADVISORY:
        return None
    return _GROUP_NOTES.get(group, "") + HEALTH_ADVISORY[category]


HEALTH_ADVISORY = {
    "Good": "Air quality is acceptable. Enjoy outdoor activities as usual.",
    "Satisfactory": "Children, elderly and sensitive people should avoid prolonged heavy exertion outdoors.",
    "Moderate": "People with lung/heart disease, children and elderly should limit outdoor exertion.",
    "Poor": "Sensitive groups should avoid outdoor exertion; wear an N95 mask if you must go out.",
    "Very Poor": "Avoid outdoor exertion. Sensitive groups should stay indoors with windows closed.",
    "Severe": "Stay indoors. Avoid all outdoor exertion, keep windows closed, use a purifier if available.",
}

# Upper concentration bound of each AQI band, using CPCB breakpoints.
BREAKPOINTS = {
    "PM2.5": [30, 60, 90, 120, 250, 380],
    "PM10": [50, 100, 250, 350, 430, 600],
    "SO2": [40, 80, 380, 800, 1600, 1600],
    "NO2": [40, 80, 180, 280, 400, 400],
    "CO": [1.0, 2.0, 10.0, 17.0, 34.0, 34.0],
    "O3": [50, 100, 168, 208, 748, 748],
    "NH3": [200, 400, 800, 1200, 1800, 1800],
}
AQI_BANDS = [(0, 50), (51, 100), (101, 200), (201, 300), (301, 400), (401, 500)]
NAQI_POLLUTANTS = list(BREAKPOINTS.keys())


def sub_index(pollutant, concentration):
    """Linear-interpolated sub-index for one pollutant, or None if missing."""
    if concentration is None:
        return None
    try:
        c = float(concentration)
    except (TypeError, ValueError):
        return None
    if c != c or c < 0:  # NaN (c != c) or negative
        return None
    uppers = BREAKPOINTS[pollutant]
    prev_c = 0.0  # upper concentration bound of the previous band (0 for the first)
    for (band_lo, band_hi), hi_c in zip(AQI_BANDS, uppers):
        if c <= hi_c:
            if hi_c == prev_c:
                return float(band_hi)
            return band_lo + (c - prev_c) * (band_hi - band_lo) / (hi_c - prev_c)
        prev_c = hi_c
    # Above the last breakpoint: extrapolate on the Severe band slope.
    slope = (AQI_BANDS[-1][1] - AQI_BANDS[-1][0]) / max(uppers[-1] - uppers[-2], 1e-9)
    return AQI_BANDS[-1][0] + (c - uppers[-2]) * slope


def compute_aqi(row):
    """Return (aqi:int|None, category_index|None, category_name, dominant_pollutant)."""
    best_value, best_pollutant = None, None
    for pollutant in NAQI_POLLUTANTS:
        value = sub_index(pollutant, row.get(pollutant))
        if value is not None and (best_value is None or value > best_value):
            best_value, best_pollutant = value, pollutant
    if best_value is None:
        return None, None, None, None
    idx = 0 if best_value <= 50 else 1 if best_value <= 100 else 2 if best_value <= 200 else 3 if best_value <= 300 else 4 if best_value <= 400 else 5
    return min(500, int(round(best_value))), idx, CATEGORIES[idx], best_pollutant
