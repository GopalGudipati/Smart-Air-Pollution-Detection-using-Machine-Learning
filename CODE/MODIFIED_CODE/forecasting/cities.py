"""Cities used for Level-2 forecasting, with approximate centroid coordinates.

Coordinates are only used to fetch Open-Meteo (ERA5) weather for the city;
the AQI values themselves are official CPCB station measurements aggregated
as the hourly median across that city's stations.
"""

CITY_COORDS = {
    "Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777),
    "Bengaluru": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Kolkata": (22.5726, 88.3639),
    "Pune": (18.5204, 73.8567),
    "Ahmedabad": (23.0225, 72.5714),
    "Lucknow": (26.8467, 80.9462),
    "Patna": (25.5941, 85.1376),
}
FORECAST_CITIES = list(CITY_COORDS.keys())
