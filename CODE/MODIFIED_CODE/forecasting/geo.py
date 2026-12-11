"""Level 3.85: place-name -> coordinates resolver for worldwide lookup.

Uses the free Open-Meteo geocoding API (GeoNames-derived: cities, towns and
villages worldwide, no key). Accepts a place name or a direct "lat,lon"
pair. Results (including misses) are cached in-process; network failures
are not cached and simply return None so callers degrade to their
no-data path. This is what lets detection work for any place on Earth:
OpenAQ stations and the CAMS model are both global, only the Indian
snapshot/dataset origins are India-specific.
"""
import re
import urllib.parse

from forecasting import live as live_mod

_CACHE = {}
_COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def resolve_place(query):
    """{'name', 'lat', 'lon', 'country', 'admin1', 'population'} or None."""
    q = str(query or "").strip()
    if not q:
        return None
    m = _COORD_RE.match(q)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return {"name": f"{lat:.4f},{lon:.4f}", "lat": lat, "lon": lon,
                    "country": None, "admin1": None, "population": None}
        return None
    key = q.lower()
    if key in _CACHE:
        return _CACHE[key]
    url = ("https://geocoding-api.open-meteo.com/v1/search?"
           + urllib.parse.urlencode({"name": q, "count": 5, "language": "en", "format": "json"}))
    try:
        payload = live_mod._fetch_json(url, timeout=10)
    except Exception:
        return None  # transient network failure: not cached, caller degrades
    results = payload.get("results") or []
    if not results:
        _CACHE[key] = None
        return None
    # Prefer an exact (case-insensitive) name match so a small village is not
    # shadowed by a larger same-name city elsewhere in the top-5 relevance list.
    best = next((r for r in results if str(r.get("name", "")).lower() == key), results[0])
    place = {"name": best.get("name"), "lat": float(best["latitude"]), "lon": float(best["longitude"]),
             "country": best.get("country"), "admin1": best.get("admin1"),
             "population": best.get("population")}
    _CACHE[key] = place
    return place
