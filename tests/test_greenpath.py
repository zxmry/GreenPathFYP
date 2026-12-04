"""GreenPath tests. Run from the project root:  python -m unittest -v

No network access needed: geocoding, OSRM and fuel prices are mocked.
"""

import itertools
import os
import random
import tempfile
import unittest
from unittest import mock

import config
import app.database

# Use a throwaway SQLite file, never the real greenpath.db. Set on the
# modules directly: test discovery may import config before this file.
config.DB_PATH = os.path.join(tempfile.mkdtemp(), "test.db")
app.database.DATABASE_URL = None

from app import create_app                                   # noqa: E402
from app.auth import hash_password, verify_password          # noqa: E402
from app.core.metrics import calculate_time_metrics, get_vehicle_params, co2_per_km  # noqa: E402
from app.core.routing import tour_length, UNREACHABLE        # noqa: E402
from app.core.time_windows import check_route_feasibility    # noqa: E402
from app.solver.exact import solve_exact                     # noqa: E402
from app.solver.genetic import GeneticOptimizer              # noqa: E402


def random_matrix(n, rng):
    """Asymmetric road-like matrix (metres)."""
    return [[0 if i == j else rng.randint(500, 20000) for j in range(n)] for i in range(n)]


def brute_force(matrix):
    n = len(matrix)
    return min(tour_length(matrix, (0,) + p) for p in itertools.permutations(range(1, n)))


class SolverTests(unittest.TestCase):
    def test_exact_matches_brute_force(self):
        rng = random.Random(1)
        for n in range(2, 9):
            m = random_matrix(n, rng)
            order, length = solve_exact(m)
            self.assertEqual(sorted(order), list(range(n)))
            self.assertEqual(order[0], 0)
            self.assertEqual(length, tour_length(m, order))
            self.assertEqual(length, brute_force(m))

    def test_ga_returns_valid_tour_close_to_optimum(self):
        rng = random.Random(2)
        for n in (4, 6, 8):
            m = random_matrix(n, rng)
            route, dist = GeneticOptimizer(m, seed=0).solve()
            self.assertEqual(sorted(route), list(range(n)))
            self.assertEqual(dist, tour_length(m, route))
            self.assertLessEqual(dist, solve_exact(m)[1] * 1.10)   # within 10%

    def test_unreachable_leg_is_penalised(self):
        m = [[0, None], [5, 0]]
        self.assertEqual(tour_length(m, [0, 1]), UNREACHABLE + 5)


class MetricsTests(unittest.TestCase):
    def test_vehicle_mapping(self):
        self.assertEqual(get_vehicle_params("GreenPath Truck")["fuel_type"], "diesel")
        self.assertEqual(get_vehicle_params("GreenPath Truck")["efficiency_l_per_100km"], 20.0)
        self.assertEqual(get_vehicle_params("GreenPath Bike")["efficiency_l_per_100km"], 4.0)
        self.assertEqual(get_vehicle_params("GreenPath Van")["efficiency_l_per_100km"], 12.0)
        self.assertEqual(get_vehicle_params("GreenPath Car")["efficiency_l_per_100km"], 8.0)

    def test_co2_comes_from_fuel_burned(self):
        car = get_vehicle_params("car")
        litres_per_km = car["efficiency_l_per_100km"] / 100
        self.assertAlmostEqual(co2_per_km(car), litres_per_km * config.CO2_KG_PER_LITRE["ron95"])

    def test_time_and_co2_savings(self):
        m = calculate_time_metrics(100, 80, 120, 90, 3, "GreenPath Car")
        car = get_vehicle_params("car")
        self.assertAlmostEqual(m["time_saved_minutes"], 30 * car["traffic_factor"], places=1)
        self.assertAlmostEqual(m["co2_saved_kg"], 20 * co2_per_km(car), places=2)
        self.assertEqual(m["distance_savings_km"], 20)


class TimeWindowTests(unittest.TestCase):
    def test_schedule_uses_each_leg(self):
        addrs = ["Depot", "A", "B"]
        windows = [
            {"address": "A", "earliest": "08:30", "latest": "09:00"},
            {"address": "B", "earliest": "", "latest": "08:40"},
        ]
        r = check_route_feasibility(addrs, [10, 20], 5, windows, "08:00")
        a, b = r["stop_schedule"]
        self.assertEqual(a["estimated_arrival"], "08:10")
        self.assertEqual(a["status"], "early_wait_20min")
        # waits until 08:30, 5 min stop, 20 min drive → 08:55, after 08:40
        self.assertEqual(b["estimated_arrival"], "08:55")
        self.assertEqual(b["status"], "violated")
        self.assertFalse(r["feasible"])

    def test_midnight_earliest_is_respected(self):
        r = check_route_feasibility(
            ["Depot", "A"], [5], 5,
            [{"address": "A", "earliest": "00:00", "latest": "00:03"}], "00:00",
        )
        self.assertEqual(r["stop_schedule"][0]["status"], "violated")


class AuthTests(unittest.TestCase):
    def test_hash_and_legacy_plaintext(self):
        stored = hash_password("secret123")
        self.assertNotIn("secret123", stored)
        self.assertEqual(verify_password(stored, "secret123"), (True, False))
        self.assertEqual(verify_password(stored, "wrong"), (False, False))
        self.assertEqual(verify_password("secret123", "secret123"), (True, True))
        self.assertEqual(verify_password("secret123", "nope"), (False, True))


COORDS = {"A": (3.15, 101.71), "B": (3.07, 101.52), "C": (3.13, 101.67), "D": (3.11, 101.64)}
# Typed order A→B→C→D→A is 48 km; the best tours are 38 km.
DIST = [
    [0,     20000, 5000,  8000],
    [20000, 0,     16000, 9000],
    [5000,  16000, 0,     4000],
    [8000,  9000,  4000,  0],
]


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        patches = [
            mock.patch("app.api.get_coordinates", side_effect=lambda a: COORDS.get(a)),
            mock.patch("app.api.get_matrices", return_value=(DIST, [[d / 10 for d in r] for r in DIST])),
            mock.patch("app.api.get_route_shape", return_value=None),
            mock.patch("app.services.fuel_service.get_latest_fuel_prices",
                       return_value={"date": "2026-01-01", "ron95": 3.0, "ron97": 3.5, "diesel": 4.0}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def signup(self, phone="0110000000", password="password123", vehicle="GreenPath Car"):
        return self.client.post("/login", data={
            "action": "signup", "name": "Tester", "phone": phone,
            "vehicle": vehicle, "password": password,
        })

    def test_api_requires_login(self):
        r = self.client.post("/api/process-route", json={"addresses": ["A", "B"]})
        self.assertEqual(r.status_code, 401)

    def test_signup_stores_hash_and_login_works(self):
        self.signup(phone="0111111111")
        from app.database import get_connection
        conn = get_connection()
        stored = conn.execute("SELECT password FROM users WHERE phone = ?", ("0111111111",)).fetchone()[0]
        conn.close()
        self.assertTrue(stored.startswith("pbkdf2:"))

        self.client.get("/logout")
        r = self.client.post("/login", data={"action": "login", "phone": "0111111111", "password": "password123"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/dashboard", r.headers["Location"])

    def test_rejects_unknown_vehicle(self):
        r = self.signup(phone="0112222222", vehicle="Rocket")
        self.assertEqual(r.status_code, 200)   # form re-rendered, no redirect

    def test_process_route_end_to_end(self):
        self.signup(phone="0113333333")
        r = self.client.post("/api/process-route", json={"addresses": ["A", "B", "C", "D"]})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        data = r.get_json()
        comp = data["route_comparison"]
        self.assertEqual(comp["original_distance_km"], 48.0)          # 20+16+4+8
        self.assertEqual(data["optimization_metadata"]["optimal_distance_km"], 38.0)
        self.assertEqual(comp["optimized_distance_km"], 38.0)
        self.assertEqual(data["routes"]["optimized_route"][0], "A")   # starts at depot
        self.assertAlmostEqual(comp["co2_saved_kg"], 10 * comp["co2_per_km"], places=2)

        hist = self.client.get("/api/route-history").get_json()
        self.assertEqual(hist["cumulative_stats"]["total_routes"], 1)

    def test_too_many_stops_rejected(self):
        self.signup(phone="0114444444")
        r = self.client.post("/api/process-route", json={"addresses": [str(i) for i in range(11)]})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
