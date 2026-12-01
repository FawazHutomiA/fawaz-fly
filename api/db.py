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
    booking_code TEXT,  -- NULL berarti kursi terisi bawaan simulasi
    PRIMARY KEY (flight_id, seat)
);
CREATE TABLE IF NOT EXISTS bookings (
    code TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    flight_id TEXT NOT NULL REFERENCES flights (id),
    seats TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('held', 'paid', 'expired', 'cancelled')),
    total INTEGER NOT NULL,
    hold_expires TEXT NOT NULL,
    created TEXT NOT NULL,
    paid_at TEXT
);
CREATE TABLE IF NOT EXISTS passengers (
    booking_code TEXT NOT NULL REFERENCES bookings (code),
    seat TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (booking_code, seat)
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
    # Database Sprint 1 belum punya kolom booking_code.
    if "booking_code" not in [c[1] for c in conn.execute("PRAGMA table_info(taken_seats)")]:
        with conn:
            conn.execute("ALTER TABLE taken_seats ADD COLUMN booking_code TEXT")
    return conn
