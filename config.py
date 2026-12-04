"""Centralised configuration for GreenPath application."""

import logging
import os
import secrets

log = logging.getLogger(__name__)

# ── Flask ────────────────────────────────────────────────────────────────────
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    # A random key keeps sessions unforgeable; set SECRET_KEY in production
    # so logins survive restarts and work across serverless instances.
    SECRET_KEY = secrets.token_hex(32)
    log.warning("SECRET_KEY not set: using a random key (sessions reset on restart).")

DEBUG = os.environ.get("FLASK_DEBUG") == "1"

# ── Vehicle Parameters ───────────────────────────────────────────────────────
#
# Travel time = OSRM road duration (free-flow car) × traffic_factor.
# CO₂ is derived from fuel burned, so fuel cost and CO₂ always agree:
#   kg CO₂ = litres × CO2_KG_PER_LITRE[fuel_type]
#
VEHICLE_PARAMS = {
    "motorcycle": {
        "traffic_factor":         1.05,    # lane-splitting → little congestion
        "stop_time_minutes":      3,       # quick drop-off, no loading
        "efficiency_l_per_100km": 4.0,
        "fuel_type":              "ron95",
    },
    "car": {
        "traffic_factor":         1.20,    # 20% KL congestion penalty
        "stop_time_minutes":      5,
        "efficiency_l_per_100km": 8.0,
        "fuel_type":              "ron95",
    },
    "van": {
        "traffic_factor":         1.35,    # heavier, restricted lanes
        "stop_time_minutes":      8,       # loading / unloading
        "efficiency_l_per_100km": 12.0,
        "fuel_type":              "diesel",
    },
    "truck": {
        "traffic_factor":         1.50,    # lorries: slowest in traffic
        "stop_time_minutes":      12,
        "efficiency_l_per_100km": 20.0,
        "fuel_type":              "diesel",
    },
}

# Tank-to-wheel emission factors (kg CO₂ per litre burned), UK DESNZ /
# IPCC typical values: petrol ≈ 2.31, diesel ≈ 2.68.
CO2_KG_PER_LITRE = {
    "ron95":  2.31,
    "ron97":  2.31,
    "diesel": 2.68,
}

# ── Genetic Algorithm Defaults ───────────────────────────────────────────────
GA_DEFAULTS = {
    "pop_size":      100,
    "elite_size":    10,
    "mutation_rate": 0.05,   # per-position swap chance; routes are ≤10 stops
    "generations":   50,
}

# ── Geocoding ────────────────────────────────────────────────────────────────
GEO_USER_AGENT = "GreenPath-FYP/1.0 (IIUM final year project)"
GEO_TIMEOUT    = 10
GEO_COUNTRY    = "my"     # bias Nominatim results to Malaysia

# ── OSRM ─────────────────────────────────────────────────────────────────────
# The public demo server is fine for development; point OSRM_BASE_URL at
# your own OSRM instance for anything beyond a demo. Plain http by default
# because macOS's system Python 3.9 (LibreSSL 2.8) cannot complete the TLS
# handshake with it; on Python 3.10+ / Vercel set
# OSRM_BASE_URL=https://router.project-osrm.org
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "http://router.project-osrm.org")
OSRM_TIMEOUT  = 30

# ── SQLite Database (used when DATABASE_URL is not set) ──────────────────────
DB_PATH = os.environ.get(
    "DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "greenpath.db")
)
