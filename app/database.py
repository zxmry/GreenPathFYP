"""
GreenPath — database layer.

Uses SQLite locally (greenpath.db). When the DATABASE_URL environment
variable is set (e.g. a Neon / Supabase Postgres URL on Vercel), the
same code talks to Postgres instead, because serverless hosts do not
keep local files between requests.

Callers only use get_connection(), then .execute(sql, params),
.executemany(), `with conn:` (commit/rollback) and .close(). SQL is
written with `?` placeholders; the Postgres wrapper converts them.

Schema
------
users            phone (PK), name, password (hashed), vehicle, created_at
routes           id (PK), phone → users, timestamp, vehicle_type, metrics…
route_addresses  route_id → routes, address, position, is_optimised
time_windows     route_id → routes, address, earliest, latest
"""

import logging
import os
import sqlite3

import config

log = logging.getLogger(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL")

if os.environ.get("VERCEL") and not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Vercel does not keep local files, so "
        "SQLite cannot be used there: add a Postgres database (e.g. Neon)."
    )

SCHEMA = """
    CREATE TABLE IF NOT EXISTS users (
        phone       TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        password    TEXT NOT NULL,
        vehicle     TEXT NOT NULL,
        created_at  TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS routes (
        id              TEXT PRIMARY KEY,
        phone           TEXT NOT NULL REFERENCES users(phone) ON DELETE CASCADE,
        timestamp       TEXT NOT NULL,
        vehicle_type    TEXT NOT NULL,
        orig_dist_km    REAL DEFAULT 0,
        opt_dist_km     REAL DEFAULT 0,
        dist_saved_km   REAL DEFAULT 0,
        time_saved_min  REAL DEFAULT 0,
        co2_saved_kg    REAL DEFAULT 0,
        fuel_saved_rm   REAL DEFAULT 0,
        orig_time_min   REAL DEFAULT 0,
        opt_time_min    REAL DEFAULT 0
    );

    CREATE INDEX IF NOT EXISTS idx_routes_timestamp
        ON routes(phone, timestamp DESC);

    CREATE TABLE IF NOT EXISTS route_addresses (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        route_id     TEXT    NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
        address      TEXT    NOT NULL,
        position     INTEGER NOT NULL,
        is_optimised INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS time_windows (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        route_id    TEXT NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
        address     TEXT NOT NULL,
        earliest    TEXT,
        latest      TEXT
    );
"""


class _PostgresConnection:
    """Minimal sqlite3-style wrapper around a psycopg connection."""

    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        self._conn = psycopg.connect(url, row_factory=dict_row)

    def execute(self, sql, params=()):
        return self._conn.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql, seq):
        with self._conn.cursor() as cur:
            cur.executemany(sql.replace("?", "%s"), list(seq))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()

    def close(self):
        self._conn.close()


def get_connection():
    """Return a connection whose rows can be read like dicts: row["phone"]."""
    if DATABASE_URL:
        return _PostgresConnection(DATABASE_URL)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they do not exist. Safe to call repeatedly."""
    conn = get_connection()
    with conn:
        if DATABASE_URL:
            conn.execute(SCHEMA.replace(
                "INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY"
            ))
        else:
            conn.executescript(SCHEMA)
    conn.close()
    log.info("Database initialised: %s", "Postgres" if DATABASE_URL else config.DB_PATH)
