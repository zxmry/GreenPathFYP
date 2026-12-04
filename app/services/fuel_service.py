"""Live Malaysian fuel prices from data.gov.my (weekly), cached in-process."""

import logging
import time

import requests

log = logging.getLogger(__name__)

FUEL_API_URL = "https://api.data.gov.my/data-catalogue?id=fuelprice&limit=1&sort=-date"
CACHE_SECONDS = 6 * 60 * 60   # prices change weekly

# Last known prices (data.gov.my, 2026-12-03). Used only if the API is down;
# update these when prices change.
FALLBACK_PRICES = {"date": "2026-12-03", "ron95": 3.42, "ron97": 3.65, "diesel": 4.42}

_cache = {"at": 0.0, "data": None}


def get_latest_fuel_prices():
    if _cache["data"] and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["data"]

    try:
        response = requests.get(FUEL_API_URL, timeout=10)
        response.raise_for_status()
        json_data = response.json()

        # data.gov.my returns a list; older versions wrapped it in "data".
        if isinstance(json_data, dict):
            json_data = json_data.get("data") or []
        latest = json_data[0]

        data = {
            "date":   latest.get("date"),
            "ron95":  latest.get("ron95"),
            "ron97":  latest.get("ron97"),
            "diesel": latest.get("diesel"),
        }
        _cache.update(at=time.time(), data=data)
        return data
    except Exception as e:
        log.warning("Fuel price API error, using fallback prices: %s", e)
        return {**FALLBACK_PRICES, "fallback": True}
