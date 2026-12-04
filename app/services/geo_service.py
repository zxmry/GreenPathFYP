"""Geocoding (Nominatim) and road routing (OSRM) services."""

import logging
from functools import lru_cache

import requests
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim

from config import (
    GEO_USER_AGENT, GEO_TIMEOUT, GEO_COUNTRY, OSRM_BASE_URL, OSRM_TIMEOUT,
)

log = logging.getLogger(__name__)

_geolocator = Nominatim(user_agent=GEO_USER_AGENT, timeout=GEO_TIMEOUT)
# Nominatim's usage policy allows at most 1 request per second.
_geocode = RateLimiter(_geolocator.geocode, min_delay_seconds=1, max_retries=1)


# --- Part 1: Geocoding (Address -> Coordinates) ---

# ponytail: in-process cache only; a shared cache (Redis/DB) if many instances.
@lru_cache(maxsize=1024)
def get_coordinates(address):
    """Convert an address string to (latitude, longitude), or None."""
    try:
        location = _geocode(address, country_codes=GEO_COUNTRY)
    except Exception as e:
        log.warning("Geocoding error for %r: %s", address, e)
        return None
    if not location:
        log.info("Geocoding found nothing for %r", address)
        return None
    log.info("Geocoded %r -> (%s, %s)", address, location.latitude, location.longitude)
    return (location.latitude, location.longitude)


# --- Part 2: OSRM (Coordinates -> Distance / Duration Matrix) ---

def _coords_string(coordinates):
    # OSRM wants "lon,lat;lon,lat"
    return ";".join(f"{lon},{lat}" for lat, lon in coordinates)


def get_matrices(coordinates):
    """
    Fetch road distance (metres) and duration (seconds) matrices from OSRM.
    Returns (distances, durations) or (None, None) on failure.
    """
    if not coordinates or len(coordinates) < 2:
        return None, None

    url = (f"{OSRM_BASE_URL}/table/v1/driving/{_coords_string(coordinates)}"
           f"?annotations=distance,duration")
    try:
        response = requests.get(url, timeout=OSRM_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        return data.get("distances"), data.get("durations")
    except Exception as e:
        log.warning("OSRM table error: %s", e)
        return None, None


def get_distance_matrix(coordinates):
    """Road distance matrix only (metres). Kept for the RL scripts."""
    return get_matrices(coordinates)[0]


def get_route_shape(coordinates):
    """Detailed road geometry ([lat, lon] points) for an ordered stop list."""
    if not coordinates or len(coordinates) < 2:
        return None

    url = (f"{OSRM_BASE_URL}/route/v1/driving/{_coords_string(coordinates)}"
           f"?overview=full&geometries=geojson")
    try:
        response = requests.get(url, timeout=OSRM_TIMEOUT)
        response.raise_for_status()
        routes = response.json().get("routes") or []
        if not routes:
            return None
        # OSRM returns [lon, lat]; Leaflet needs [lat, lon].
        return [[lat, lon] for lon, lat in routes[0]["geometry"]["coordinates"]]
    except Exception as e:
        log.warning("OSRM route error: %s", e)
        return None
