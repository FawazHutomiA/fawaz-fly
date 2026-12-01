"""Koneksi dan skema SQLite. SQL memakai placeholder "?" agar mudah dipindah ke PostgreSQL."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS flights (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    date TEXT NOT NULL,
    departs TEXT NOT NULL,
    arrives TEXT NOT NULL,
    base_fare INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS flights_route ON flights (origin, destination, date);
CREATE TABLE IF NOT EXISTS taken_seats (
    flight_id TEXT NOT NULL REFERENCES flights (id),
    seat TEXT NOT NULL,
    PRIMARY KEY (flight_id, seat)
);
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    history TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS usage_log (
    session_id TEXT NOT NULL,
    created TEXT NOT NULL
);
"""


def connect(path: str = ":memory:") -> sqlite3.Connection:
    """Buka koneksi dan buat tabel. Satu koneksi per thread."""
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn
