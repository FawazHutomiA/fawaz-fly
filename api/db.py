"""Koneksi dan skema: SQLite untuk lokal, PostgreSQL (Neon) untuk Vercel.

SQL di proyek ini memakai placeholder "?" dan sintaks yang sama untuk keduanya.
Waktu disimpan sebagai teks UTC berformat tetap, sehingga bisa dibandingkan sebagai string.
"""

import os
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
    booking_code TEXT,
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
CREATE INDEX IF NOT EXISTS bookings_session ON bookings (session_id, status);
CREATE TABLE IF NOT EXISTS passengers (
    booking_code TEXT NOT NULL REFERENCES bookings (code),
    seat TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (booking_code, seat)
);
CREATE TABLE IF NOT EXISTS booking_access (
    session_id TEXT NOT NULL,
    code TEXT NOT NULL REFERENCES bookings (code),
    PRIMARY KEY (session_id, code)
);
CREATE TABLE IF NOT EXISTS lookup_attempts (
    session_id TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lookup_created ON lookup_attempts (created);
CREATE TABLE IF NOT EXISTS seat_changes (
    code TEXT PRIMARY KEY REFERENCES bookings (code),
    session_id TEXT NOT NULL,
    old_seat TEXT NOT NULL,
    new_seat TEXT NOT NULL,
    extra INTEGER NOT NULL,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cancel_requests (
    code TEXT PRIMARY KEY REFERENCES bookings (code),
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'approved', 'rejected')),
    created TEXT NOT NULL,
    resolved TEXT
);
CREATE TABLE IF NOT EXISTS boarding_passes (
    code TEXT NOT NULL REFERENCES bookings (code),
    seat TEXT NOT NULL,
    token TEXT NOT NULL,
    issued TEXT NOT NULL,
    PRIMARY KEY (code, seat)
);
CREATE TABLE IF NOT EXISTS extras (
    code TEXT NOT NULL REFERENCES bookings (code),
    seat TEXT NOT NULL,
    baggage_kg INTEGER NOT NULL DEFAULT 0,
    meal TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (code, seat)
);
CREATE TABLE IF NOT EXISTS extra_proposals (
    code TEXT PRIMARY KEY REFERENCES bookings (code),
    session_id TEXT NOT NULL,
    seat TEXT NOT NULL,
    baggage_kg INTEGER NOT NULL,
    meal TEXT NOT NULL,
    price INTEGER NOT NULL,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('passenger', 'staff', 'admin')),
    created TEXT NOT NULL,
    disabled INTEGER NOT NULL DEFAULT 0,
    verified INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS email_tokens (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users (id),
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users (id),
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS flight_delays (
    flight_id TEXT PRIMARY KEY REFERENCES flights (id),
    minutes INTEGER NOT NULL,
    note TEXT NOT NULL,
    updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reschedule_proposals (
    code TEXT PRIMARY KEY REFERENCES bookings (code),
    session_id TEXT NOT NULL,
    flight_id TEXT NOT NULL REFERENCES flights (id),
    seats TEXT NOT NULL,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    created TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_created ON audit_log (created);
CREATE TABLE IF NOT EXISTS auth_events (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS auth_events_created ON auth_events (kind, created);
CREATE TABLE IF NOT EXISTS chat_owners (
    session_id TEXT PRIMARY KEY,
    owner TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy_vectors (
    source_id TEXT PRIMARY KEY,
    digest TEXT NOT NULL,
    vector TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    history TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS usage_log (
    session_id TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_created ON usage_log (created);
"""

_prepared_urls: set[str] = set()


def _conflict_errors() -> tuple[type[Exception], ...]:
    """Galat yang berarti permintaan bentrok dengan permintaan lain (kursi sudah diambil)."""
    errors: tuple[type[Exception], ...] = (sqlite3.IntegrityError,)
    try:
        import psycopg
        import psycopg.errors

        # TransactionRollback = kelas induk deadlock dan serialization failure
        errors += (psycopg.IntegrityError, psycopg.errors.TransactionRollback)
    except ImportError:  # SQLite saja
        pass
    return errors


CONFLICT_ERRORS = _conflict_errors()


def database_url() -> str:
    """DATABASE_URL (PostgreSQL Neon), di Vercel maupun di komputer lokal lewat api/.env.
    Jika kosong, file SQLite di DB_PATH (bawaan fawazfly.db)."""
    return os.getenv("DATABASE_URL") or os.getenv("DB_PATH", "fawazfly.db")


class Postgres:
    """Membuat koneksi psycopg (autocommit) dipakai seperti koneksi sqlite3 di proyek ini."""

    def __init__(self, raw):
        self.raw = raw
        self._transactions = []

    def execute(self, sql: str, params=()):
        return self.raw.execute(sql.replace("?", "%s"), tuple(params) or None)

    def executemany(self, sql: str, rows) -> None:
        with self.raw.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)

    def __enter__(self):
        transaction = self.raw.transaction()
        transaction.__enter__()
        self._transactions.append(transaction)
        return self

    def __exit__(self, *error):
        return self._transactions.pop().__exit__(*error)

    def close(self) -> None:
        self.raw.close()


def prepare_postgres(conn: Postgres) -> None:
    with conn:
        conn.execute("SELECT pg_advisory_xact_lock(74121)")  # cegah dua instance membuat tabel
        conn.execute(SCHEMA)
        # Database lama belum punya kolom verified (akun lama dianggap sudah terverifikasi).
        conn.execute(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS verified INTEGER NOT NULL DEFAULT 1"
        )


def connect(path: str = ":memory:"):
    """Buka koneksi dan buat tabel. Satu koneksi per thread atau permintaan."""
    if path.startswith(("postgres://", "postgresql://")):
        import psycopg  # hanya dibutuhkan untuk PostgreSQL

        # prepare_threshold=None: aman untuk connection pooler (PgBouncer)
        conn = Postgres(psycopg.connect(path, autocommit=True, prepare_threshold=None))
        if path not in _prepared_urls:
            prepare_postgres(conn)
            _prepared_urls.add(path)
        return conn

    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    # Database Sprint 1 belum punya kolom booking_code.
    if "booking_code" not in [c[1] for c in conn.execute("PRAGMA table_info(taken_seats)")]:
        with conn:
            conn.execute("ALTER TABLE taken_seats ADD COLUMN booking_code TEXT")
    if "verified" not in [c[1] for c in conn.execute("PRAGMA table_info(users)")]:
        with conn:
            conn.execute("ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 1")
    return conn
