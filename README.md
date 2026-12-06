# 🌿 GreenPath — AI-Optimised Sustainable Last-Mile Delivery

A Flask-based web application for optimising last-mile delivery routes using a **Genetic Algorithm** (TSP solver). Built as a Final Year Project at the International Islamic University Malaysia (IIUM) for SME couriers and independent delivery operators in the Klang Valley region.

---

## 📁 Project Structure

```
GreenPathFYP/
├── README.md                        # This file
├── requirements.txt                 # Web app dependencies
├── requirements-rl.txt              # Extra dependencies for RL research
├── config.py                        # Centralised configuration
├── run.py                           # Local entry point
├── api/index.py                     # Vercel entry point
├── vercel.json                      # Vercel routing
├── tests/                           # Unit + API tests (python -m unittest)
├── greenpath.db                     # Local SQLite database (auto-created, not in git)
│
├── app/                             # Flask web application
│   ├── __init__.py                  # App factory — calls init_db() on startup
│   ├── auth.py                      # Login / signup / logout (hashed passwords)
│   ├── api.py                       # All API endpoints
│   ├── database.py                  # SQLite locally, Postgres via DATABASE_URL
│   │
│   ├── core/                        # Business logic
│   │   ├── metrics.py               # Vehicle-aware time, CO₂ and fuel cost calculations
│   │   ├── routing.py               # Tour length helpers (baseline, GA, exact)
│   │   └── time_windows.py          # Stop time window validation and feasibility check
│   │
│   ├── graph/                       # Road network graph module
│   │   └── road_graph.py            # NetworkX graph construction and PNG visualisation
│   │
│   ├── services/                    # External API wrappers
│   │   ├── geo_service.py           # Geocoding (Nominatim) + OSRM distance/duration matrix
│   │   ├── fuel_service.py          # Live Malaysian fuel prices from data.gov.my
│   │   └── history_service.py       # Route history save / retrieve / cumulative stats
│   │
│   └── solver/                      # Optimisation algorithms
│       ├── genetic.py               # Genetic Algorithm TSP solver
│       └── exact.py                 # Exact Held-Karp solver (benchmark)
│
├── rl/                              # Reinforcement Learning research package
│   ├── delivery_env.py              # Synthetic grid environment (kept for reference)
│   ├── real_delivery_env.py         # Real OSRM-based Gymnasium environment
│   └── train_real_dqn.py            # DQN training, evaluation and GA comparison
│
├── models/                          # Saved RL models and results
│   ├── env_config_real.json         # Serialised environment config
│   └── results_real.json            # Three-algorithm comparison results
│
├── static/                          # Frontend assets
│   ├── greenPath.css
│   └── greenPath.js
│
└── templates/                       # HTML templates
    ├── index.html                   # Main dashboard
    └── login.html                   # Login / signup page
```

---

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

RL training and graph images need extra packages:

```bash
pip install -r requirements-rl.txt
```

Use Python 3.10 or newer if you can. macOS's built-in Python 3.9 is past end-of-life and its old SSL library cannot connect to some HTTPS services (which is why `OSRM_BASE_URL` defaults to plain http).

### 2. Run the app

```bash
python run.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser. Set `FLASK_DEBUG=1` for debug mode, and `SECRET_KEY` to keep logins across restarts.

The SQLite database (`greenpath.db`) is created automatically on first run — no setup needed.

### 3. Run the tests

```bash
python -m unittest -v
```

The tests use a temporary database and mock all network calls, so they run offline.

---

## 🗄️ Database

GreenPath uses **SQLite** locally. When the `DATABASE_URL` environment variable is set to a Postgres URL, the same code uses **Postgres** instead (needed on Vercel). Tables are created automatically when the app starts.

Passwords are stored as salted PBKDF2 hashes. Accounts created before hashing was added are upgraded automatically the next time they log in.

### Schema

| Table | Purpose |
|-------|---------|
| `users` | Registered delivery operators (phone, name, password, vehicle) |
| `routes` | One row per completed optimisation run with all metrics |
| `route_addresses` | Original and optimised stop sequences (linked to routes) |
| `time_windows` | Per-stop arrival constraints (linked to routes) |

### Querying the database directly

```bash
# Open SQLite shell from the project root
sqlite3 greenpath.db

# See all tables
.tables

# See all users
SELECT * FROM users;

# See all routes with user names
SELECT r.id, u.name, r.vehicle_type, r.timestamp,
       r.dist_saved_km, r.co2_saved_kg, r.fuel_saved_rm
FROM routes r
JOIN users u ON r.phone = u.phone
ORDER BY r.timestamp DESC;

# Cumulative savings per user
SELECT u.name,
       COUNT(r.id)               AS total_routes,
       ROUND(SUM(r.co2_saved_kg),  2) AS total_co2_kg,
       ROUND(SUM(r.fuel_saved_rm),  2) AS total_fuel_rm
FROM users u
LEFT JOIN routes r ON u.phone = r.phone
GROUP BY u.phone;

# Exit
.quit
```

For a visual interface, use [DB Browser for SQLite](https://sqlitebrowser.org) (free).

---

## 🧬 How the System Works

### Main optimisation pipeline (`POST /api/process-route`)

1. **Geocoding** — Addresses converted to coordinates via Nominatim (OpenStreetMap), biased to Malaysia, cached, and limited to 1 request/second per Nominatim's usage policy. Addresses that cannot be found are skipped.
2. **Distance and duration matrices** — Real road distances and driving times fetched from OSRM for all stop pairs.
3. **Baseline route** — Distance of the round trip in the user's input order.
4. **Genetic Algorithm** — Stop sequence optimised using ordered crossover (OX1), swap mutation, tournament selection and elitism over 50 generations with a population of 100. If the GA ever fails to beat the input order, the input order is kept.
5. **Exact benchmark** — The true optimum is computed with the Held-Karp algorithm (instant for ≤10 stops) and the GA's gap to it is returned in `optimization_metadata.ga_gap_percentage`.
6. **Vehicle-aware metrics** — Travel time = OSRM driving time × the vehicle's traffic factor + stop time per delivery. CO₂ is calculated from fuel burned (litres × emission factor), so CO₂ and fuel cost always agree.
7. **Live fuel prices** — Fuel costs use the current week's RON95/RON97/Diesel prices from data.gov.my (cached for 6 hours, with last-known prices as a fallback).
8. **Road network graph** — Delivery stops modelled as a weighted directed graph using NetworkX; graph statistics are returned. `render_graph_base64()` can draw it as a PNG for reports (needs matplotlib).
9. **Time window check** — If per-stop arrival windows are set, the system simulates the route leg by leg using real driving times and reports on-time, early or violated status per stop.
10. **Route history** — The completed optimisation is saved under the user's account for cumulative tracking.
11. **Visualisation** — Original and optimised routes rendered on an interactive Leaflet.js map.

---

## 🚗 Vehicle Parameters

| Parameter | Motorcycle | Car | Van | Truck |
|-----------|-----------|-----|-----|-------|
| Traffic factor (× OSRM time) | 1.05 | 1.20 | 1.35 | 1.50 |
| Stop time (min) | 3 | 5 | 8 | 12 |
| Fuel (L/100km) | 4.0 | 8.0 | 12.0 | 20.0 |
| Fuel type | RON95 | RON95 | Diesel | Diesel |
| CO₂ (kg/km, derived) | 0.092 | 0.185 | 0.322 | 0.536 |

CO₂ factors: petrol 2.31 kg/L, diesel 2.68 kg/L (typical tank-to-wheel values, e.g. UK DESNZ conversion factors).

---

## 🤖 Reinforcement Learning Research

The RL component is an **empirical research investigation**, not the production optimiser. The GA handles all production routing.

### Environment

`RealDeliveryEnv` is a Gymnasium-compatible environment built from a real OSRM distance matrix. State space includes current position, visited stop flags, distances to all unvisited stops and a simulated time-of-day traffic multiplier.

### Run RL training

```bash
python -m rl.train_real_dqn
```

Custom addresses:

```bash
python -m rl.train_real_dqn \
  --addresses "KLCC, Kuala Lumpur" "Bangsar, KL" "Shah Alam, Selangor" \
  --vehicle car \
  --timesteps 300000
```

Evaluate a saved model without retraining:

```bash
python -m rl.train_real_dqn --eval-only
```

Results saved to `models/` and `logs/`. Training curve saved to `training_curve_real.png`.

### Key finding

| Agent | Avg. distance |
|-------|--------------|
| Genetic Algorithm | 68.32 km |
| Random baseline | 89.66 km |
| DQN agent | 95.93 km |

The DQN underperformed the random agent on route distance despite clear reward improvement during training. This is expected: DQN is designed for dynamic uncertain environments, not static small-scale TSP. The GA outperforms DQN because evolutionary search is purpose-built for combinatorial optimisation over a fixed distance matrix.

---

## 🌐 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/process-route` | Main optimisation endpoint |
| `GET` | `/api/fuel-prices` | Latest Malaysian fuel prices |
| `GET` | `/api/route-history` | User's route history + cumulative stats |
| `DELETE` | `/api/route-history/<id>` | Delete a route record |

### `/api/process-route` request body

```json
{
  "addresses": ["KLCC, KL", "Bangsar, KL", "Shah Alam, Selangor"],
  "departure_time": "08:00",
  "time_windows": [
    { "address": "Bangsar, KL", "earliest": "09:00", "latest": "11:00" }
  ]
}
```

`time_windows` is optional. Leave `earliest` or `latest` as `null` for one-sided constraints.

---

## ⚙️ Configuration

Environment variables:

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Flask session secret. **Set this in production.** If missing, a random key is used and everyone is logged out on restart. |
| `DATABASE_URL` | Postgres URL. If set, Postgres is used instead of SQLite. Required on Vercel. |
| `DB_PATH` | SQLite file path (default: `greenpath.db` in project root) |
| `OSRM_BASE_URL` | OSRM server (default: public demo server over http) |
| `FLASK_DEBUG` | `1` enables debug mode for `python run.py`. Never enable on a public server. |
| `SESSION_COOKIE_SECURE` | `1` to send the login cookie over HTTPS only (set on Vercel) |

`config.py` also holds `VEHICLE_PARAMS`, `CO2_KG_PER_LITRE` and `GA_DEFAULTS`.

---

## ☁️ Deploying to Vercel

1. Create a Postgres database (for example Neon or Supabase, both available from the Vercel Marketplace) and copy its connection URL.
2. Import the GitHub repo in Vercel. `api/index.py` and `vercel.json` route every request to the Flask app.
3. In the project's Environment Variables, set:
   - `DATABASE_URL` = your Postgres URL
   - `SECRET_KEY` = a long random string (e.g. output of `python -c "import secrets; print(secrets.token_hex(32))"`)
   - `SESSION_COOKIE_SECURE` = `1`
   - `OSRM_BASE_URL` = `https://router.project-osrm.org`
4. Deploy. Tables are created on first start.

Notes:
- One optimisation takes roughly 10–20 seconds (mostly geocoding at 1 request/second). Check that your Vercel plan's function time limit allows this.
- The public OSRM and Nominatim servers are free demo services with usage limits; they are fine for an FYP demo but not for real traffic.
- The RL code, models and local database are excluded from the deployment by `.vercelignore`.

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Flask (Python 3) |
| Database | SQLite locally, Postgres (psycopg) when `DATABASE_URL` is set |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Maps | Leaflet.js + OpenStreetMap tiles |
| Charts | Chart.js |
| Geocoding | Nominatim (OpenStreetMap) |
| Routing distances | OSRM (Open Source Routing Machine) |
| Route optimisation | Custom Genetic Algorithm, Held-Karp exact benchmark |
| Graph modelling | NetworkX |
| RL training | Stable-Baselines3 (DQN) |
| Fuel prices | data.gov.my open data API |

---

## 👥 Project Team

| Name | Student ID | Role |
|------|-----------|------|
| Muhammad Zamri bin Suhaimi | 2213125 | Frontend, Flask backend, Genetic Algorithm, RL Research, documentation |
| Nabil Amri bin Mohd Redzuan | 2212011 | Backend, Flask, OSRM, Genetic Algorithm, RL Research |

**Supervisor:** Asst. Prof. Dr. Raini binti Hassan
**Institution:** Kulliyyah of Information and Communication Technology, IIUM
**Project ID:** 1622 D

---

## 📄 License

Academic FYP project — for research and educational use only.
