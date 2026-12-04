"""Route metrics: time, CO₂ and fuel cost, all vehicle-aware.

Time  = OSRM road duration × vehicle traffic factor + stop time per stop.
CO₂   = litres of fuel burned × emission factor for that fuel, so the CO₂
        and fuel-cost figures are always consistent with each other.
"""

import logging

from config import VEHICLE_PARAMS, CO2_KG_PER_LITRE

log = logging.getLogger(__name__)


def get_vehicle_params(vehicle_type):
    """Map a stored vehicle label (e.g. "GreenPath Bike") to its parameters."""
    v = (vehicle_type or "").lower()
    if any(w in v for w in ("motorcycle", "moto", "bike")):
        return VEHICLE_PARAMS["motorcycle"]
    if any(w in v for w in ("truck", "lorry")):
        return VEHICLE_PARAMS["truck"]
    if "van" in v:
        return VEHICLE_PARAMS["van"]
    return VEHICLE_PARAMS["car"]


def co2_per_km(params):
    """kg CO₂ per km = L/km × kg CO₂/L."""
    return params["efficiency_l_per_100km"] / 100 * CO2_KG_PER_LITRE[params["fuel_type"]]


def _pct(saved, base):
    return (saved / base) * 100 if base > 0 else 0


def calculate_time_metrics(
    original_distance_km,
    optimized_distance_km,
    original_road_minutes,
    optimized_road_minutes,
    num_stops,
    vehicle_type="car",
):
    """
    Time, distance and CO₂ metrics for the original vs optimised route.

    *_road_minutes are OSRM free-flow driving times for each full route.
    """
    params         = get_vehicle_params(vehicle_type)
    traffic_factor = params["traffic_factor"]
    stop_time_min  = params["stop_time_minutes"]
    rate           = co2_per_km(params)

    stop_total  = num_stops * stop_time_min
    orig_total  = original_road_minutes  * traffic_factor + stop_total
    opt_total   = optimized_road_minutes * traffic_factor + stop_total
    time_saved  = orig_total - opt_total

    dist_saved = original_distance_km - optimized_distance_km
    orig_co2   = original_distance_km  * rate
    opt_co2    = optimized_distance_km * rate

    return {
        "original_travel_minutes":     round(orig_total, 1),
        "optimized_travel_minutes":    round(opt_total, 1),
        "time_saved_minutes":          round(time_saved, 1),
        "distance_savings_km":         round(dist_saved, 2),
        "distance_savings_percentage": round(_pct(dist_saved, original_distance_km), 1),
        "time_savings_percentage":     round(_pct(time_saved, orig_total), 1),
        "original_co2_kg":             round(orig_co2, 2),
        "optimized_co2_kg":            round(opt_co2, 2),
        "co2_saved_kg":                round(orig_co2 - opt_co2, 2),
        "num_stops":                   num_stops,
        "stop_time_minutes":           stop_time_min,
        "traffic_factor":              traffic_factor,
        "co2_per_km":                  round(rate, 4),
        "vehicle_type":                vehicle_type,
    }


def calculate_fuel_cost_metrics(original_distance_km, optimized_distance_km, vehicle_type):
    """Fuel cost using vehicle efficiency and live data.gov.my prices."""
    from app.services.fuel_service import get_latest_fuel_prices

    params     = get_vehicle_params(vehicle_type)
    efficiency = params["efficiency_l_per_100km"]
    fuel_type  = params["fuel_type"]

    prices      = get_latest_fuel_prices()
    price_per_l = prices.get(fuel_type) or prices.get("ron95")
    log.info("Fuel calc: %s → %s L/100km @ RM%s/L (%s)",
             vehicle_type, efficiency, price_per_l, fuel_type.upper())

    orig_cost = original_distance_km  / 100 * efficiency * price_per_l
    opt_cost  = optimized_distance_km / 100 * efficiency * price_per_l
    saved     = orig_cost - opt_cost

    return {
        "original_fuel_cost_rm":        round(orig_cost, 2),
        "optimized_fuel_cost_rm":       round(opt_cost, 2),
        "fuel_cost_saved_rm":           round(saved, 2),
        "fuel_cost_savings_percentage": round(_pct(saved, orig_cost), 1),
        "fuel_efficiency_l_per_100km":  efficiency,
        "fuel_price_rm_per_l":          price_per_l,
        "fuel_type":                    fuel_type.upper(),
    }
