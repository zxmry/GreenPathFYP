"""
Time Window Validation for GreenPath (FYP2).

Allows users to set earliest and latest arrival times per delivery stop.
The GA still determines the route sequence; this module checks whether
the optimised sequence can satisfy the time windows and flags violations.

This is a soft-constraint implementation — the GA is not re-architected
to hard-enforce windows (that would require VRPTW which is out of scope),
but violations are clearly reported to the user so they can adjust
departure time or stop order manually.

Time window format expected from frontend
-----------------------------------------
[
  {"address": "KL Tower, KL",  "earliest": "09:00", "latest": "11:00"},
  {"address": "Bangsar, KL",   "earliest": "14:00", "latest": "16:30"}
]
All times are 24-hour "HH:MM" strings.
"""

from datetime import datetime


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_time(time_str):
    """Parse "HH:MM" → datetime.time object.  Returns None on failure."""
    try:
        return datetime.strptime(time_str.strip(), "%H:%M").time()
    except (ValueError, AttributeError):
        return None


def _time_to_minutes(t):
    """datetime.time → minutes since midnight."""
    return t.hour * 60 + t.minute


# ── Public API ────────────────────────────────────────────────────────────────

def validate_time_windows(time_windows):
    """
    Basic sanity check on the time window list supplied by the user.

    Returns
    -------
    (bool, str)  — (is_valid, error_message_or_empty_string)
    """
    if not time_windows:
        return True, ""

    for tw in time_windows:
        if "address" not in tw:
            return False, "Each time window must include an 'address' field."

        earliest = _parse_time(tw.get("earliest", ""))
        latest   = _parse_time(tw.get("latest",   ""))

        if tw.get("earliest") and earliest is None:
            return False, f"Invalid earliest time '{tw['earliest']}' for {tw['address']}."
        if tw.get("latest") and latest is None:
            return False, f"Invalid latest time '{tw['latest']}' for {tw['address']}."
        if earliest and latest and earliest >= latest:
            return False, (
                f"Earliest time must be before latest time for {tw['address']}."
            )

    return True, ""


def check_route_feasibility(
    optimized_addresses,
    leg_minutes,
    stop_time_min,
    time_windows,
    departure_time="08:00",
):
    """
    Simulate the optimised route against user-defined time windows.

    Parameters
    ----------
    optimized_addresses : list[str]
        Optimised order, first = depot (a repeated depot at the end is ignored).
    leg_minutes : list[float]
        Driving minutes (traffic-adjusted) for each leg: leg_minutes[i] is
        the time from optimized_addresses[i] to optimized_addresses[i + 1].
    stop_time_min : float
        Minutes spent at each delivery stop.
    time_windows : list[dict]
        [{"address": ..., "earliest": "HH:MM", "latest": "HH:MM"}, ...]
    departure_time : str
        "HH:MM" when the driver leaves the depot.

    Returns
    -------
    dict: feasible (bool), violations (list[str]),
          stop_schedule (list of {address, estimated_arrival, status, window})
    """
    if not time_windows:
        return {"feasible": True, "violations": [], "stop_schedule": []}

    window_map = {}
    for tw in time_windows:
        e = _parse_time(tw.get("earliest", ""))
        l = _parse_time(tw.get("latest",   ""))
        window_map[tw["address"]] = {
            "earliest_min": _time_to_minutes(e) if e else None,
            "latest_min":   _time_to_minutes(l) if l else None,
        }

    dep_t = _parse_time(departure_time) or _parse_time("08:00")
    current_min = _time_to_minutes(dep_t)

    stops_only = optimized_addresses[1:]
    if stops_only and stops_only[-1] == optimized_addresses[0]:
        stops_only = stops_only[:-1]

    schedule   = []
    violations = []

    for addr, travel in zip(stops_only, leg_minutes):
        current_min += travel
        arrival_str = _minutes_to_str(current_min)

        status = "on_time"
        window = window_map.get(addr)

        if window:
            e_min = window["earliest_min"]
            l_min = window["latest_min"]

            if e_min is not None and current_min < e_min:
                # Arrived too early: wait until the window opens.
                wait = e_min - current_min
                current_min = e_min
                status = f"early_wait_{int(wait)}min"
            elif l_min is not None and current_min > l_min:
                status = "violated"
                violations.append(
                    f"'{addr}': estimated arrival {arrival_str} is after "
                    f"latest window {_minutes_to_str(l_min)}."
                )

        schedule.append({
            "address":           addr,
            "estimated_arrival": arrival_str,
            "status":            status,
            "window":            window,
        })

        current_min += stop_time_min

    return {
        "feasible":      not violations,
        "violations":    violations,
        "stop_schedule": schedule,
    }


def _minutes_to_str(minutes):
    h = int(minutes // 60) % 24
    m = int(minutes % 60)
    return f"{h:02d}:{m:02d}"