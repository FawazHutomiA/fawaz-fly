"""Tes Sprint 3: cek booking, ganti kursi, pembatalan."""

import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import aftersales
from bookings import BookingError, Bookings
from db import connect
from schedule import ensure_schedule
from test_api import NOW, TODAY, FakeClient, say, sign_in
from test_booking import FLIGHT, free_seats
from tools import FlightTools

try:
    from fastapi.testclient import TestClient

    import main
except (ImportError, RuntimeError):
    main = None


def paid_booking(conn, session="owner", count=2, name="Sari Wijaya"):
    mine = Bookings(conn, session, NOW)
    held = mine.hold(FLIGHT, free_seats(conn, count))
    return mine.pay(held["code"], {s: name for s in held["seats"]})


class AfterSalesTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.booking = paid_booking(self.conn)
        self.code = self.booking["code"]
        self.owner = Bookings(self.conn, "owner", NOW)
        self.guest = Bookings(self.conn, "guest", NOW)

    def test_lookup_grants_access_only_with_matching_name(self):
        for code, name in ((self.code, "Sari"), (self.code, ""), ("AAAAAA", "Wijaya")):
            with self.assertRaisesRegex(BookingError, "tidak cocok"):
                aftersales.lookup(self.guest, code, name)
        with self.assertRaises(BookingError):
            self.guest.get(self.code)
        found = aftersales.lookup(self.guest, self.code.lower(), "  WIJAYA ")
        self.assertEqual(found["code"], self.code)
        self.assertEqual(self.guest.mine()[0]["code"], self.code)
        with self.assertRaises(BookingError):
            Bookings(self.conn, "third", NOW).get(self.code)

    def test_lookup_is_rate_limited(self):
        with mock.patch.object(aftersales, "MAX_LOOKUPS_PER_SESSION", 2):
            for _ in range(2):
                with self.assertRaisesRegex(BookingError, "tidak cocok"):
                    aftersales.lookup(self.guest, self.code, "salah")
            with self.assertRaisesRegex(BookingError, "Terlalu banyak"):
                aftersales.lookup(self.guest, self.code, "Wijaya")
        with mock.patch.object(aftersales, "MAX_LOOKUPS_TOTAL", 2):
            with self.assertRaisesRegex(BookingError, "Terlalu banyak"):
                aftersales.lookup(Bookings(self.conn, "other", NOW), self.code, "Wijaya")

    def test_seat_change_needs_confirmation(self):
        old = self.booking["seats"][0]
        new = free_seats(self.conn, 1)[0]
        proposed = aftersales.propose_seat_change(self.owner, self.code, old, new.lower())
        self.assertEqual(proposed["seats"], self.booking["seats"])  # belum berubah
        self.assertEqual(proposed["pending_change"]["new_seat"], new)
        changed = aftersales.confirm_seat_change(self.owner, self.code)
        self.assertIn(new, changed["seats"])
        self.assertNotIn(old, changed["seats"])
        self.assertEqual(changed["passengers"][new], "Sari Wijaya")
        self.assertEqual(changed["total"], self.booking["total"] + proposed["pending_change"]["extra"])
        self.assertIn(old, free_seats(self.conn, 200))
        self.assertIsNone(changed["pending_change"])
        with self.assertRaises(BookingError):
            aftersales.confirm_seat_change(self.owner, self.code)

    def test_upgrade_costs_extra_and_downgrade_is_free(self):
        old = self.booking["seats"][0]
        business = free_seats(self.conn, 1, "business")[0]
        up = aftersales.propose_seat_change(self.owner, self.code, old, business)
        self.assertGreater(up["pending_change"]["extra"], 0)
        aftersales.confirm_seat_change(self.owner, self.code)
        down = aftersales.propose_seat_change(self.owner, self.code, business, old)
        self.assertEqual(down["pending_change"]["extra"], 0)

    def test_seat_taken_before_confirmation(self):
        old, new = self.booking["seats"][0], free_seats(self.conn, 1)[0]
        aftersales.propose_seat_change(self.owner, self.code, old, new)
        self.guest.hold(FLIGHT, [new])
        with self.assertRaisesRegex(BookingError, "diambil"):
            aftersales.confirm_seat_change(self.owner, self.code)
        self.assertEqual(self.owner.get(self.code)["seats"], self.booking["seats"])
        self.assertNotIn(old, free_seats(self.conn, 200))  # kursi lama tidak lepas

    def test_invalid_expired_and_late_changes(self):
        old, new = self.booking["seats"][0], free_seats(self.conn, 1)[0]
        for wrong in (("99Z", new), (old, "99Z"), (old, self.booking["seats"][1]), (new, old)):
            with self.assertRaises(BookingError, msg=wrong):
                aftersales.propose_seat_change(self.owner, self.code, *wrong)
        with self.assertRaises(BookingError):
            aftersales.propose_seat_change(self.guest, self.code, old, new)
        aftersales.propose_seat_change(self.owner, self.code, old, new)
        later = Bookings(self.conn, "owner", NOW + timedelta(minutes=11))
        with self.assertRaisesRegex(BookingError, "kedaluwarsa"):
            aftersales.confirm_seat_change(later, self.code)
        # FF105 tanggal 2 berangkat 15.00 WIB = 08.00 UTC
        late = Bookings(self.conn, "owner", datetime(2026, 12, 2, 7, 1, tzinfo=timezone.utc))
        with self.assertRaisesRegex(BookingError, "1 jam"):
            aftersales.propose_seat_change(late, self.code, old, new)

    def test_exit_row_change_needs_consent(self):
        old, new = self.booking["seats"][0], free_seats(self.conn, 1, exit_row=True)[0]
        aftersales.propose_seat_change(self.owner, self.code, old, new)
        with self.assertRaisesRegex(BookingError, "darurat"):
            aftersales.confirm_seat_change(self.owner, self.code)
        self.assertIn(new, aftersales.confirm_seat_change(self.owner, self.code, True)["seats"])

    def test_cancellation_is_decided_by_admin(self):
        asked = aftersales.request_cancellation(self.owner, self.code, "jadwal   berubah")
        self.assertEqual((asked["status"], asked["cancel_request"]["status"]), ("paid", "open"))
        with self.assertRaisesRegex(BookingError, "diproses"):
            aftersales.propose_seat_change(self.owner, self.code, asked["seats"][0], "20A")
        self.assertEqual(len(aftersales.open_requests(self.conn)), 1)
        self.assertTrue(aftersales.resolve_cancellation(self.conn, self.code, False, NOW))
        self.assertEqual(self.owner.get(self.code)["status"], "paid")
        aftersales.request_cancellation(self.owner, self.code, "tetap ingin batal")
        self.assertTrue(aftersales.resolve_cancellation(self.conn, self.code, True, NOW))
        self.assertFalse(aftersales.resolve_cancellation(self.conn, self.code, True, NOW))
        self.assertEqual(self.owner.mine()[0]["status"], "cancelled")
        for seat in self.booking["seats"]:
            self.assertIn(seat, free_seats(self.conn, 200))

    def test_agent_can_only_propose(self):
        tools = FlightTools(self.conn, NOW, "owner", role="passenger")
        old, new = self.booking["seats"][0], free_seats(self.conn, 1)[0]
        result = tools.run(
            "propose_seat_change", {"code": self.code, "old_seat": old, "new_seat": new}
        )
        self.assertNotIn("passengers", result["booking"])
        self.assertEqual(result["booking"]["seats"], self.booking["seats"])
        for forbidden in ("confirm_seat_change", "lookup", "resolve_cancellation", "pay"):
            self.assertIn("Tool tidak dikenal", tools.run(forbidden, {})["error"])
        stranger = FlightTools(self.conn, NOW, "stranger", role="passenger")
        self.assertIn("error", stranger.run("request_cancellation", {"code": self.code, "reason": "iseng"}))


class ConcurrentChangeTests(unittest.TestCase):
    def test_two_bookings_race_for_one_seat(self):
        for _ in range(5):
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "race.db")
                conn = connect(path)
                ensure_schedule(conn, TODAY)
                people = [paid_booking(conn, f"s{n}", 1) for n in range(6)]
                target = free_seats(conn, 1)[0]
                for n, booking in enumerate(people):
                    aftersales.propose_seat_change(
                        Bookings(conn, f"s{n}", NOW), booking["code"], booking["seats"][0], target
                    )
                conn.close()
                start, won, errors = threading.Barrier(len(people)), [], []

                def worker(n, code):
                    own = connect(path)
                    try:
                        start.wait()
                        aftersales.confirm_seat_change(Bookings(own, f"s{n}", NOW), code)
                        won.append(code)
                    except BookingError:
                        pass
                    except Exception as e:  # galat tak terduga harus menggagalkan tes
                        errors.append(e)
                    finally:
                        own.close()

                threads = [
                    threading.Thread(target=worker, args=(n, b["code"])) for n, b in enumerate(people)
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
                conn = connect(path)
                stored = conn.execute(
                    "SELECT COUNT(*) FROM taken_seats WHERE booking_code IS NOT NULL"
                ).fetchone()[0]
                conn.close()
                self.assertEqual((errors, len(won), stored), ([], 1, len(people)))


@unittest.skipUnless(main, "FastAPI atau httpx belum terpasang")
class AfterSalesHttpTests(unittest.TestCase):
    def test_flow_from_another_browser(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"DB_PATH": os.path.join(folder, "t.db"), "DATABASE_URL": "", "GEMINI_API_KEY": "fake"}
            fake = mock.patch.object(main, "create_client", lambda: FakeClient(say("ok")))
            with mock.patch.dict(os.environ, env), fake, TestClient(main.app) as http:
                sign_in(http)
                conn = main.database()
                flight = conn.execute("SELECT id FROM flights ORDER BY date DESC LIMIT 1").fetchone()[0]
                conn.close()
                view = http.get(f"/api/flights/{flight}/seats").json()["seats"]
                free = [s["seat"] for s in view if s["available"] and not s["exit_row"]]
                code = http.post("/api/holds", json={"flight_id": flight, "seats": free[:1]}).json()["code"]
                http.post(f"/api/bookings/{code}/pay", json={"names": {free[0]: "Dewi Lestari"}})
                http.cookies.clear()
                self.assertEqual(http.get("/api/bookings").status_code, 401)
                sign_in(http)  # akun lain
                self.assertEqual(http.get("/api/bookings").json(), {"bookings": []})
                wrong = http.post("/api/lookup", json={"code": code, "last_name": "x"})
                self.assertEqual(wrong.status_code, 409)
                self.assertEqual(
                    http.post("/api/lookup", json={"code": code, "last_name": "lestari"}).status_code, 200
                )
                base = f"/api/bookings/{code}"
                http.post(f"{base}/seat-change", json={"old_seat": free[0], "new_seat": free[1]})
                done = http.post(f"{base}/seat-change/confirm", json={})
                self.assertEqual(done.json()["seats"], [free[1]])
                asked = http.post(f"{base}/cancel-request", json={"reason": "batal saja"})
                self.assertEqual(asked.json()["cancel_request"]["status"], "open")


if __name__ == "__main__":
    unittest.main()
