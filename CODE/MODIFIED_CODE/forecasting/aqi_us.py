"""US EPA Air Quality Index from daily pollutant medians (Level 3.91).

Worldwide results (lookup ``place`` path) show the US AQI alongside the
Indian NAQI this app computes everywhere, so non-Indian users see their
local standard. Breakpoints follow the EPA's May-2024 revision (Federal
Register, Appendix G Table 2): PM2.5 Good now tops at 9.0 µg/m³, and the
Hazardous band is a single 301–500 segment per pollutant.

Honest approximations, by necessity from daily medians:
- EPA sub-indices use pollutant-specific averaging periods (PM 24h, O3/CO
  8h, SO2/NO2 1h); we feed daily medians into the same breakpoints, so the
  result is indicative rather than a regulatory AQI determination.
- O3 above 0.200 ppm: EPA defers to its 1-hour O3 breakpoints; we instead
  extrapolate the 201–300 segment and cap at 500.
- Concentrations are truncated (not rounded) per EPA convention before
  lookup: PM2.5 to 0.1 µg/m³, PM10/SO2/NO2 to integers, CO to 0.1 ppm,
  O3 to 0.001 ppm. Gas medians arrive in µg/m³ and are converted at 25 °C
  (molar volume 24.45 L): CO 1 ppm = 1145.7 µg/m³, NO2 1 ppb = 1.8818
  µg/m³, SO2 1 ppb = 2.620 µg/m³, O3 1 ppm = 1963 µg/m³.
"""
import math

# (category, aqi_lo, aqi_hi, conc_lo, conc_hi) per pollutant, EPA Appendix G.
_BANDS = {
    "PM2.5": [  # µg/m³, truncated to 0.1
        ("Good", 0, 50, 0.0, 9.0), ("Moderate", 51, 100, 9.1, 35.4),
        ("Unhealthy for Sensitive Groups", 101, 150, 35.5, 55.4),
        ("Unhealthy", 151, 200, 55.5, 125.4),
        ("Very Unhealthy", 201, 300, 125.5, 225.4),
        ("Hazardous", 301, 500, 225.5, 325.4)],
    "PM10": [  # µg/m³, truncated to integer
        ("Good", 0, 50, 0, 54), ("Moderate", 51, 100, 55, 154),
        ("Unhealthy for Sensitive Groups", 101, 150, 155, 254),
        ("Unhealthy", 151, 200, 255, 354),
        ("Very Unhealthy", 201, 300, 355, 424),
        ("Hazardous", 301, 500, 425, 604)],
    "O3": [  # ppm (8-hour), truncated to 0.001
        ("Good", 0, 50, 0.000, 0.054), ("Moderate", 51, 100, 0.055, 0.070),
        ("Unhealthy for Sensitive Groups", 101, 150, 0.071, 0.085),
        ("Unhealthy", 151, 200, 0.086, 0.105),
        ("Very Unhealthy", 201, 300, 0.106, 0.200),
        ("Hazardous", 301, 500, 0.201, 0.404)],
    "CO": [  # ppm (8-hour), truncated to 0.1
        ("Good", 0, 50, 0.0, 4.4), ("Moderate", 51, 100, 4.5, 9.4),
        ("Unhealthy for Sensitive Groups", 101, 150, 9.5, 12.4),
        ("Unhealthy", 151, 200, 12.5, 15.4),
        ("Very Unhealthy", 201, 300, 15.5, 30.4),
        ("Hazardous", 301, 500, 30.5, 50.4)],
    "SO2": [  # ppb (1-hour), truncated to integer
        ("Good", 0, 50, 0, 35), ("Moderate", 51, 100, 36, 75),
        ("Unhealthy for Sensitive Groups", 101, 150, 76, 185),
        ("Unhealthy", 151, 200, 186, 304),
        ("Very Unhealthy", 201, 300, 305, 604),
        ("Hazardous", 301, 500, 605, 1004)],
    "NO2": [  # ppb (1-hour), truncated to integer
        ("Good", 0, 50, 0, 53), ("Moderate", 51, 100, 54, 100),
        ("Unhealthy for Sensitive Groups", 101, 150, 101, 360),
        ("Unhealthy", 151, 200, 361, 649),
        ("Very Unhealthy", 201, 300, 650, 1249),
        ("Hazardous", 301, 500, 1250, 2049)],
}


def _sub_index(pollutant, conc):
    """EPA piecewise-linear sub-index for one truncated concentration."""
    bands = _BANDS[pollutant]
    for category, ilo, ihi, clo, chi in bands:
        if conc <= chi:
            value = (ihi - ilo) / (chi - clo) * (conc - clo) + ilo
            return int(round(min(500, max(0, value)))), category
    # Above the top breakpoint: extrapolate the Hazardous segment, cap 500.
    category, ilo, ihi, clo, chi = bands[-1]
    value = (ihi - ilo) / (chi - clo) * (conc - clo) + ilo
    return int(round(min(500, max(0, value)))), category


def _trunc(value, decimals):
    factor = 10 ** decimals
    return math.floor(value * factor) / factor


def compute_us_aqi(medians_ug):
    """(aqi, category, dominant) from daily medians in µg/m³, or Nones.

    NH3 has no US AQI breakpoint and is ignored (as in EPA practice).
    """
    converted = {}
    if medians_ug.get("PM2.5") is not None:
        converted["PM2.5"] = _trunc(float(medians_ug["PM2.5"]), 1)
    if medians_ug.get("PM10") is not None:
        converted["PM10"] = _trunc(float(medians_ug["PM10"]), 0)
    if medians_ug.get("O3") is not None:
        converted["O3"] = _trunc(float(medians_ug["O3"]) / 1963.0, 3)
    if medians_ug.get("CO") is not None:
        converted["CO"] = _trunc(float(medians_ug["CO"]) / 1145.7, 1)
    if medians_ug.get("SO2") is not None:
        converted["SO2"] = _trunc(float(medians_ug["SO2"]) / 2.620, 0)
    if medians_ug.get("NO2") is not None:
        converted["NO2"] = _trunc(float(medians_ug["NO2"]) / 1.8818, 0)
    best = (None, None, None)
    for pollutant, conc in converted.items():
        value, category = _sub_index(pollutant, conc)
        if best[0] is None or value > best[0]:
            best = (value, category, pollutant)
    return best
