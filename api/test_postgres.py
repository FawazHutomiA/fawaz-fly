"""Tes dukungan PostgreSQL.

Bagian pertama berjalan tanpa database. Bagian kedua hanya jalan jika FLY_TEST_DATABASE_URL
diisi dengan koneksi UNPOOLED dari Neon; tes itu bekerja di schema sementara lalu menghapusnya.
"""

import os
import secrets
import threading
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from unittest import mock
from urllib.parse import quote

import db
from bookings import BookingError, Bookings
from schedule import ensure_schedule
from test_api import NOW, TODAY
from test_booking import FLIGHT, free_seats

TEST_URL = os.getenv("FLY_TEST_DATABASE_URL", "")


class TranslationTests(unittest.TestCase):
    def test_placeholders_and_transactions(self):
        raw = mock.Mock()
        raw.transaction.return_value = nullcontext()
        conn = db.Postgres(raw)
        with conn:
            conn.execute("SELECT * FROM t WHERE a = ? AND b = ?", (1, 2))
        raw.execute.assert_called_with("SELECT * FROM t WHERE a = %s AND b = %s", (1, 2))
        conn.execute("SELECT 1")
        raw.execute.assert_called_with("SELECT 1", None)

    def test_schema_is_portable(self):
        for sqlite_only in ("AUTOINCREMENT", "PRAGMA", "rowid", "INSERT OR"):
            self.assertNotIn(sqlite_only, db.SCHEMA)

    def test_conflict_errors_include_sqlite(self):
        import sqlite3

        self.assertIn(sqlite3.IntegrityError, db.CONFLICT_ERRORS)

    def test_database_url_choice(self):
        clean = {k: v for k, v in os.environ.items() if k not in
                 ("FLY_DATABASE_URL", "DATABASE_URL", "VERCEL", "DB_PATH")}
        with mock.patch.dict(os.environ, {**clean, "DATABASE_URL": "postgres://lokal"}, clear=True):
            self.assertEqual(db.database_url(), "fawazfly.db")  # diabaikan di lokal
        with mock.patch.dict(os.environ, {**clean, "DATABASE_URL": "postgres://x", "VERCEL": "1"}, clear=True):
            self.assertEqual(db.database_url(), "postgres://x")
        with mock.patch.dict(os.environ, {**clean, "FLY_DATABASE_URL": "postgres://y"}, clear=True):
            self.assertEqual(db.database_url(), "postgres://y")


@unittest.skipUnless(TEST_URL, "FLY_TEST_DATABASE_URL belum diisi")
class RealPostgresTests(unittest.TestCase):
    def setUp(self):
        self.schema = "uji_" + secrets.token_hex(6)
        admin = db.connect(TEST_URL)
        admin.execute(f"CREATE SCHEMA {self.schema}")
        admin.close()
        separator = "&" if "?" in TEST_URL else "?"
        self.url = f"{TEST_URL}{separator}options={quote('-c search_path=' + self.schema)}"
        self.addCleanup(self.drop)

    def drop(self):
        admin = db.connect(TEST_URL)
        admin.execute(f"DROP SCHEMA {self.schema} CASCADE")
        admin.close()

    def test_full_booking_flow(self):
        conn = db.connect(self.url)
        ensure_schedule(conn, TODAY)
        wanted = free_seats(conn, 2)
        mine = Bookings(conn, "a", NOW)
        held = mine.hold(FLIGHT, wanted)
        self.assertEqual(held["status"], "held")
        paid = mine.pay(held["code"], {s: "Budi Contoh" for s in wanted})
        self.assertEqual((paid["status"], len(paid["passengers"])), ("paid", 2))
        with self.assertRaises(BookingError):
            Bookings(conn, "b", NOW).hold(FLIGHT, wanted[:1])
        self.assertEqual(Bookings(conn, "a", NOW).mine()[0]["code"], held["code"])
        conn.close()

    def test_concurrent_holds_never_double_book(self):
        setup = db.connect(self.url)
        ensure_schedule(setup, TODAY)
        pool = free_seats(setup, 8)
        setup.close()
        requests = [[i % 8, (i + 1) % 8] for i in range(24)]
        start, winners, errors = threading.Barrier(len(requests)), [], []

        def worker(number, picks):
            own = db.connect(self.url)
            try:
                start.wait()
                booking = Bookings(own, f"s{number}", NOW).hold(FLIGHT, [pool[i] for i in picks])
                winners.append(booking["seats"])
            except BookingError:
                pass
            except Exception as e:  # galat tak terduga harus menggagalkan tes
                errors.append(e)
            finally:
                own.close()

        threads = [threading.Thread(target=worker, args=(n, p)) for n, p in enumerate(requests)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        check = db.connect(self.url)
        stored = check.execute(
            "SELECT COUNT(*) FROM taken_seats WHERE booking_code IS NOT NULL"
        ).fetchone()[0]
        check.close()
        booked = [seat for group in winners for seat in group]
        self.assertEqual(errors, [])
        self.assertEqual(len(booked), len(set(booked)))
        self.assertEqual(stored, len(booked))
        self.assertGreater(len(winners), 0)

    def test_expiry(self):
        conn = db.connect(self.url)
        ensure_schedule(conn, TODAY)
        wanted = free_seats(conn, 1)
        Bookings(conn, "a", NOW).hold(FLIGHT, wanted)
        later = datetime(2026, 12, 1, 3, 11, tzinfo=timezone.utc)
        Bookings(conn, "b", later).hold(FLIGHT, wanted)  # tahanan a sudah kedaluwarsa
        conn.close()


if __name__ == "__main__":
    unittest.main()
