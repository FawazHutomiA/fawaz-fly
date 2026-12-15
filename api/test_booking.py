"""Tes booking, termasuk pemesanan bersamaan."""

import os
import sqlite3
import tempfile
import threading
import unittest
from datetime import timedelta
from unittest import mock

import bookings
import seats
from bookings import HOLD_MINUTES, BookingError, Bookings
from db import connect
from schedule import ensure_schedule
from test_api import NOW, TODAY, FakeClient, say, sign_in
from tools import FlightTools

try:
    from fastapi.testclient import TestClient

    import main
except (ImportError, RuntimeError):
    main = None

FLIGHT = "FF105-20261202"


def free_seats(conn, count, cabin="economy", exit_row=False):
    taken = FlightTools(conn, NOW)._taken(FLIGHT)
    found = [
        s for s in seats.all_seats(cabin)
        if s not in taken and (int(s[:-1]) in seats.EXIT_ROWS) == exit_row
    ]
    return found[:count]


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.mine = Bookings(self.conn, "a", NOW)
        self.other = Bookings(self.conn, "b", NOW)

    def names(self, booking):
        return {seat: "Budi Contoh" for seat in booking["seats"]}

    def test_hold_then_pay(self):
        wanted = free_seats(self.conn, 2)
        held = self.mine.hold(FLIGHT, [s.lower() for s in wanted])
        fare = 720_000
        self.assertEqual(held["total"], sum(seats.seat_info(s, fare)["price"] for s in wanted))
        self.assertEqual(held["status"], "held")
        self.assertEqual(held["hold_expires"], "2026-12-01T03:10:00Z")
        paid = self.mine.pay(held["code"], self.names(held))
        self.assertEqual((paid["status"], len(paid["passengers"])), ("paid", 2))
        with self.assertRaises(BookingError):
            self.mine.pay(held["code"], self.names(held))

    def test_taken_seat_cannot_be_held_and_nothing_is_partial(self):
        first, second, third = free_seats(self.conn, 3)
        self.other.hold(FLIGHT, [first])
        old = self.mine.hold(FLIGHT, [third])
        with self.assertRaises(BookingError):
            self.mine.hold(FLIGHT, [second, first])
        self.assertNotIn(second, FlightTools(self.conn, NOW)._taken(FLIGHT))
        self.assertEqual(self.mine.mine()[0]["code"], old["code"])  # tahanan lama tetap ada

    def test_new_hold_replaces_old(self):
        first, second = free_seats(self.conn, 2)
        self.mine.hold(FLIGHT, [first])
        self.mine.hold(FLIGHT, [first, second])
        self.assertEqual(len(self.mine.mine()), 1)
        self.mine.cancel_hold()
        self.assertEqual(self.mine.mine(), [])
        self.assertIn(first, free_seats(self.conn, 200))

    def test_expiry_releases_seats_and_blocks_payment(self):
        seat = free_seats(self.conn, 1)
        held = self.mine.hold(FLIGHT, seat)
        later = NOW + timedelta(minutes=HOLD_MINUTES)
        with self.assertRaises(BookingError):
            Bookings(self.conn, "a", later).pay(held["code"], self.names(held))
        self.assertEqual(Bookings(self.conn, "a", later).get(held["code"])["status"], "expired")
        Bookings(self.conn, "b", later).hold(FLIGHT, seat)

    def test_paid_seat_survives_expiry_and_cancel(self):
        seat = free_seats(self.conn, 1)
        held = self.mine.hold(FLIGHT, seat)
        self.mine.pay(held["code"], self.names(held))
        self.mine.cancel_hold()
        later = Bookings(self.conn, "b", NOW + timedelta(hours=1))
        with self.assertRaises(BookingError):
            later.hold(FLIGHT, seat)

    def test_other_session_has_no_access(self):
        held = self.mine.hold(FLIGHT, free_seats(self.conn, 1))
        for action in (
            lambda: self.other.get(held["code"]),
            lambda: self.other.pay(held["code"], self.names(held)),
        ):
            with self.assertRaises(BookingError):
                action()
        self.other.cancel_hold()
        self.assertEqual(self.mine.get(held["code"])["status"], "held")
        self.assertEqual(self.other.mine(), [])

    def test_invalid_requests(self):
        free = free_seats(self.conn, 5)
        for wanted in ([], free, [free[0], free[0]], ["99Z"], [12], "14A"):
            with self.assertRaises(BookingError, msg=wanted):
                self.mine.hold(FLIGHT, wanted)
        with self.assertRaises(BookingError):
            self.mine.hold("FF101-20261201", ["14A"])  # sudah berangkat
        held = self.mine.hold(FLIGHT, free[:1])
        for name in ("", "A", "12345", "<script>", "x" * 41):
            with self.assertRaises(BookingError, msg=name):
                self.mine.pay(held["code"], {free[0]: name})
        self.assertEqual(self.mine.get(held["code"])["status"], "held")

    def test_exit_row_needs_consent_and_agent_cannot_take_it(self):
        seat = free_seats(self.conn, 1, exit_row=True)
        tools = FlightTools(self.conn, NOW, "a", role="passenger")
        self.assertIn("error", tools.run("hold_seats", {"flight_id": FLIGHT, "seat_numbers": seat}))
        held = self.mine.hold(FLIGHT, seat)
        with self.assertRaises(BookingError):
            self.mine.pay(held["code"], self.names(held))
        self.assertEqual(self.mine.pay(held["code"], self.names(held), True)["status"], "paid")

    def test_agent_tools(self):
        tools = FlightTools(self.conn, NOW, "a", role="passenger")
        seat = free_seats(self.conn, 1)
        held = tools.run("hold_seats", {"flight_id": FLIGHT, "seat_numbers": seat})["booking"]
        view = tools.seat_map_view(FLIGHT)["seats"]
        self.assertTrue(next(s for s in view if s["seat"] == seat[0])["mine"])
        self.mine.pay(held["code"], self.names(held))
        shown = tools.run("get_booking", {})["bookings"][0]
        self.assertEqual(shown["status"], "paid")
        self.assertNotIn("passengers", shown)
        self.assertIn("Tool tidak dikenal", tools.run("pay", {})["error"])  # agent tak bisa bayar

    def test_hold_limit(self):
        first, second = free_seats(self.conn, 2)
        with mock.patch.object(bookings, "MAX_ACTIVE_HOLDS", 1):
            self.mine.hold(FLIGHT, [first])
            with self.assertRaises(BookingError):
                self.other.hold(FLIGHT, [second])
            self.mine.hold(FLIGHT, [second])  # mengganti tahanan sendiri tetap boleh

    def test_sprint_1_database_is_migrated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            old = sqlite3.connect(path)
            old.execute(
                "CREATE TABLE taken_seats (flight_id TEXT NOT NULL, seat TEXT NOT NULL, "
                "PRIMARY KEY (flight_id, seat))"
            )
            old.close()
            for _ in range(2):
                conn = connect(path)
                ensure_schedule(conn, TODAY)
                Bookings(conn, "a", NOW).hold(FLIGHT, free_seats(conn, 1))
                conn.close()


class ConcurrencyTests(unittest.TestCase):
    def race(self, requests):
        """Jalankan banyak permintaan hold bersamaan, masing-masing dengan koneksi sendiri."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "race.db")
            conn = connect(path)
            ensure_schedule(conn, TODAY)
            pool = free_seats(conn, 8)
            conn.close()
            start = threading.Barrier(len(requests))
            winners, errors = [], []

            def worker(number, picks):
                own = connect(path)
                try:
                    start.wait()
                    booking = Bookings(own, f"s{number}", NOW).hold(FLIGHT, [pool[i] for i in picks])
                    winners.append(booking["seats"])
                except BookingError:
                    pass
                except Exception as e:  # kegagalan tak terduga harus menggagalkan tes
                    errors.append(e)
                finally:
                    own.close()

            threads = [threading.Thread(target=worker, args=(n, p)) for n, p in enumerate(requests)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            conn = connect(path)
            stored = conn.execute(
                "SELECT COUNT(*) FROM taken_seats WHERE booking_code IS NOT NULL"
            ).fetchone()[0]
            conn.close()
            self.assertEqual(errors, [])
            return winners, stored

    def test_same_seat_has_exactly_one_winner(self):
        for _ in range(5):
            winners, stored = self.race([[0]] * 20)
            self.assertEqual((len(winners), stored), (1, 1))

    def test_overlapping_requests_never_double_book(self):
        for _ in range(5):
            winners, stored = self.race([[i % 8, (i + 1) % 8] for i in range(20)])
            booked = [seat for group in winners for seat in group]
            self.assertEqual(len(booked), len(set(booked)))
            self.assertEqual(stored, len(booked))
            self.assertGreater(len(winners), 0)


@unittest.skipUnless(main, "FastAPI atau httpx belum terpasang")
class BookingHttpTests(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "t.db")
            env = {"DB_PATH": path, "DATABASE_URL": "", "GEMINI_API_KEY": "fake"}
            fake = mock.patch.object(main, "create_client", lambda: FakeClient(say("ok")))
            with mock.patch.dict(os.environ, env), fake, TestClient(main.app) as http:
                sign_in(http)
                conn = main.database()
                flight, = conn.execute(
                    "SELECT id FROM flights ORDER BY date DESC LIMIT 1"
                ).fetchone()
                conn.close()
                view = http.get(f"/api/flights/{flight}/seats").json()["seats"]
                seat = next(s["seat"] for s in view if s["available"] and not s["exit_row"])
                held = http.post("/api/holds", json={"flight_id": flight, "seats": [seat]})
                code = held.json()["code"]
                bad = http.post(f"/api/bookings/{code}/pay", json={"names": {}})
                self.assertEqual(bad.status_code, 409)
                paid = http.post(f"/api/bookings/{code}/pay", json={"names": {seat: "Sari"}})
                self.assertEqual(paid.json()["status"], "paid")
                self.assertEqual(http.get("/api/bookings").json()["bookings"][0]["code"], code)
                self.assertEqual(http.post("/api/reset").status_code, 200)
                self.assertEqual(http.get("/api/bookings").json()["bookings"][0]["code"], code)
                http.post("/api/auth/logout")
                self.assertEqual(http.get("/api/bookings").status_code, 401)


if __name__ == "__main__":
    unittest.main()
