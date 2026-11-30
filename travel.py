"""Transparent distance-based estimates, not flight routes or live fares."""
import json
import math
from functools import lru_cache
from app.config import settings

ORIGINS = {
    "Toronto": (43.6532, -79.3832), "Oshawa": (43.8971, -78.8658),
    "Ottawa": (45.4215, -75.6972), "Montreal": (45.5017, -73.5673),
    "Vancouver": (49.2827, -123.1207), "Calgary": (51.0447, -114.0719),
    "New York": (40.7128, -74.0060), "London": (51.5074, -0.1278),
    "Paris": (48.8566, 2.3522), "Tehran": (35.6892, 51.3890),
    "Singapore": (1.3521, 103.8198), "Kuala Lumpur": (3.1390, 101.6869),
}

@lru_cache(maxsize=1)
def coordinates():
    coords = {k.casefold(): v for k, v in ORIGINS.items()}
    try:
        for row in json.loads((settings.data_dir / 'provenance.json').read_text()):
            c = row.get('coords', {})
            if 'lat' in c and 'lon' in c:
                coords[row['name'].casefold()] = (c['lat'], c['lon'])
    except (OSError, KeyError, ValueError):
        pass
    return coords


def estimate_hours(origin, destination_name):
    coords = coordinates()
    a, b = coords.get(origin.strip().casefold()), coords.get(destination_name.casefold())
    if a is None or b is None:
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    km = 6371 * 2 * math.asin(min(1, math.sqrt(h)))
    return round(km / 800 + 1, 1)
