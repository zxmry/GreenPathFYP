"""API blueprint: route optimisation, route history and fuel prices."""

import logging

from flask import Blueprint, jsonify, request, session

from app.auth import login_required
from app.core.metrics import (
    calculate_time_metrics, calculate_fuel_cost_metrics, get_vehicle_params,
)
from app.core.routing import leg, tour_length
from app.core.time_windows import validate_time_windows, check_route_feasibility
from app.graph.road_graph import build_delivery_graph, get_graph_stats
from app.services.fuel_service import get_latest_fuel_prices
from app.services.geo_service import get_coordinates, get_matrices, get_route_shape
from app.services.history_service import (
    save_route, get_user_routes, get_cumulative_stats, delete_route,
)
from app.solver.exact import solve_exact
from app.solver.genetic import GeneticOptimizer
from config import GA_DEFAULTS

log = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__)

MAX_STOPS = 10
MAX_ADDRESS_LEN = 200
FALLBACK_SPEED_KMH = 35   # only if OSRM returns no durations


# ── Fuel prices ───────────────────────────────────────────────────────────────

@api_bp.route("/api/fuel-prices", methods=["GET"])
def fuel_prices():
    return jsonify(get_latest_fuel_prices())


# ── Route history ─────────────────────────────────────────────────────────────

@api_bp.route("/api/route-history", methods=["GET"])
@login_required
def route_history():
    phone = session["user"]["phone"]
    return jsonify({
        "routes": get_user_routes(phone),
        "cumulative_stats": get_cumulative_stats(phone),
    })


@api_bp.route("/api/route-history/<route_id>", methods=["DELETE"])
@login_required
def delete_route_record(route_id):
    delete_route(session["user"]["phone"], route_id)
    return jsonify({"status": "deleted"})


# ── Main optimisation endpoint ────────────────────────────────────────────────

def _rotate_to_depot(order):
    z = order.index(0)
    return order[z:] + order[:z]


@api_bp.route("/api/process-route", methods=["POST"])
@login_required
def process_route():
    data = request.get_json(silent=True) or {}
    raw_addresses = data.get("addresses")
    if not isinstance(raw_addresses, list):
        return jsonify({"error": "No addresses provided"}), 400
    raw_addresses = [a.strip() for a in raw_addresses if isinstance(a, str) and a.strip()]
    if len(raw_addresses) > MAX_STOPS:
        return jsonify({"error": f"Maximum {MAX_STOPS} delivery stops allowed"}), 400
    if any(len(a) > MAX_ADDRESS_LEN for a in raw_addresses):
        return jsonify({"error": "Address too long"}), 400

    time_windows   = data.get("time_windows") or []
    departure_time = data.get("departure_time", "08:00")

    if time_windows:
        valid, err = validate_time_windows(time_windows)
        if not valid:
            return jsonify({"error": f"Invalid time windows: {err}"}), 400

    # 1. Geocoding
    coords, addresses = [], []
    for addr in raw_addresses:
        coord = get_coordinates(addr)
        if coord:
            coords.append(list(coord))
            addresses.append(addr)
    if len(coords) < 2:
        return jsonify({"error": "Need at least 2 valid addresses"}), 400

    # 2. Road distance (m) and duration (s) matrices
    dist, dur = get_matrices(coords)
    if not dist:
        return jsonify({"error": "Failed to get road distances from OSRM"}), 502
    if not dur:
        dur = [[None if d is None else d / 1000 / FALLBACK_SPEED_KMH * 3600 for d in row]
               for row in dist]

    # 3. Baseline: the order the user typed
    original_order = list(range(len(addresses)))
    original_m = tour_length(dist, original_order)

    # 4. Genetic Algorithm (never return something worse than the baseline)
    ga_order, ga_m = GeneticOptimizer(distance_matrix=dist, **GA_DEFAULTS).solve()
    ga_order = _rotate_to_depot(ga_order)
    kept_original = ga_m >= original_m
    best_order, best_m = (original_order, original_m) if kept_original else (ga_order, ga_m)

    # Benchmark: exact optimum (Held-Karp) to report the GA's optimality gap
    _, optimal_m = solve_exact(dist)
    ga_gap_pct = (ga_m - optimal_m) / optimal_m * 100 if optimal_m else 0

    optimized_addresses = [addresses[i] for i in best_order]
    optimized_coords    = [coords[i] for i in best_order]

    # 5. Road geometry for the map
    orig_closed = coords + [coords[0]]
    opt_closed  = optimized_coords + [optimized_coords[0]]
    original_route_shape  = get_route_shape(orig_closed) or orig_closed
    optimized_route_shape = get_route_shape(opt_closed)  or opt_closed

    # 6. Vehicle-aware metrics
    vehicle   = session["user"].get("vehicle", "car")
    params    = get_vehicle_params(vehicle)
    num_stops = len(addresses) - 1          # deliveries, excluding the depot

    metrics = calculate_time_metrics(
        original_m / 1000, best_m / 1000,
        tour_length(dur, original_order) / 60, tour_length(dur, best_order) / 60,
        num_stops, vehicle,
    )
    fuel_metrics = calculate_fuel_cost_metrics(original_m / 1000, best_m / 1000, vehicle)
    metrics["original_distance_km"]  = round(original_m / 1000, 2)
    metrics["optimized_distance_km"] = round(best_m / 1000, 2)

    # 7. Graph statistics of the delivery network
    G, _ = build_delivery_graph(dist, addresses, best_order)
    graph_stats = get_graph_stats(G)

    # 8. Time windows, using real per-leg driving times
    leg_minutes = [
        leg(dur, a, b) / 60 * params["traffic_factor"]
        for a, b in zip(best_order, best_order[1:])
    ]
    tw_result = check_route_feasibility(
        optimized_addresses, leg_minutes, params["stop_time_minutes"],
        time_windows, departure_time,
    )

    # 9. Save to history
    save_route(
        phone           = session["user"]["phone"],
        addresses       = addresses,
        optimized_route = optimized_addresses,
        vehicle_type    = vehicle,
        metrics         = {**metrics, **fuel_metrics},
        time_windows    = time_windows or None,
    )
    log.info("Optimised %d stops: %.2f → %.2f km (GA gap to optimum %.1f%%)",
             len(addresses), original_m / 1000, best_m / 1000, ga_gap_pct)

    return jsonify({
        "status": "success",
        "optimization_metadata": {
            "algorithm":           "Genetic Algorithm (TSP Solver)",
            "generations":         GA_DEFAULTS["generations"],
            "population_size":     GA_DEFAULTS["pop_size"],
            "ga_distance_km":      round(ga_m / 1000, 2),
            "optimal_distance_km": round(optimal_m / 1000, 2),
            "ga_gap_percentage":   round(ga_gap_pct, 2),
            "kept_original_order": kept_original,
        },
        "route_comparison": {
            "original_distance_km":        metrics["original_distance_km"],
            "optimized_distance_km":       metrics["optimized_distance_km"],
            "distance_saved_km":           metrics["distance_savings_km"],
            "distance_savings_percentage": metrics["distance_savings_percentage"],
            "original_co2_kg":             metrics["original_co2_kg"],
            "optimized_co2_kg":            metrics["optimized_co2_kg"],
            "co2_saved_kg":                metrics["co2_saved_kg"],
            "original_travel_minutes":     metrics["original_travel_minutes"],
            "optimized_travel_minutes":    metrics["optimized_travel_minutes"],
            "time_saved_minutes":          metrics["time_saved_minutes"],
            "time_savings_percentage":     metrics["time_savings_percentage"],
            "original_fuel_cost_rm":       fuel_metrics["original_fuel_cost_rm"],
            "optimized_fuel_cost_rm":      fuel_metrics["optimized_fuel_cost_rm"],
            "fuel_cost_saved_rm":          fuel_metrics["fuel_cost_saved_rm"],
            "fuel_cost_savings_percentage":fuel_metrics["fuel_cost_savings_percentage"],
            "fuel_type":                   fuel_metrics["fuel_type"],
            "vehicle_type":                vehicle,
            "stop_time_minutes":           metrics["stop_time_minutes"],
            "traffic_factor":              metrics["traffic_factor"],
            "co2_per_km":                  metrics["co2_per_km"],
            "num_stops":                   num_stops,
        },
        "routes": {
            "original_route":        addresses + [addresses[0]],
            "optimized_route":       optimized_addresses + [optimized_addresses[0]],
            "original_route_shape":  original_route_shape,
            "optimized_route_shape": optimized_route_shape,
            "stops_coordinates":     optimized_coords,
        },
        "graph": {"stats": graph_stats},
        "time_windows": {
            "feasible":      tw_result["feasible"],
            "violations":    tw_result["violations"],
            "stop_schedule": tw_result["stop_schedule"],
        },
        "debug_info": {
            "total_addresses_submitted": len(raw_addresses),
            "successfully_geocoded":     len(addresses),
        },
    })
