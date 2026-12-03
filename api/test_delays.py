"""Tes delay dan jadwal ulang."""

import json
import os
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

import aftersales
import auth
import checkin
import delays
import ops
import seats
from bookings import BookingError, Bookings
from db import connect
from schedule import ensure_schedule
from test_aftersales import paid_booking
from test_api import NOW, TODAY, FakeClient, say
from test_booking import FLIGHT, free_seats
from test_checkin import OPEN
from tools import FlightTools

try:
    from fastapi.testclient import TestClient

    import main
except (ImportError, RuntimeError):
    main = None

OTHER = "FF101-20261203"


class DelayTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.booking = paid_booking(self.conn)
        self.code = self.booking["code"]
        self.mine = Bookings(self.conn, "owner", NOW)

    def delay(self, minutes=120, flight=FLIGHT):
        delays.set_delay(self.conn, flight, minutes, "cuaca  buruk", NOW)

    def test_set_and_clear(self):
        self.delay()
        shown = self.mine.get(self.code)["delay"]
        self.assertEqual((shown["minutes"], shown["note"]), (120, "cuaca buruk"))
        self.assertEqual(shown["new_departs"], "2026-12-02 17:00")  # semula 15.00
        self.delay(0)
        self.assertIsNone(self.mine.get(self.code)["delay"])
        for wrong in (14, -5, 721, "60", 1.5):
            with self.assertRaises(BookingError, msg=wrong):
                delays.set_delay(self.conn, FLIGHT, wrong, "", NOW)
        with self.assertRaises(BookingError):
            delays.set_delay(self.conn, "NOPE", 60, "", NOW)

    def test_only_long_delays_allow_reschedule(self):
        for minutes in (0, 45):
            self.delay(minutes)
            with self.assertRaisesRegex(BookingError, "minimal 60"):
                delays.options(self.mine, self.code)

    def test_options(self):
        self.delay()
        self.delay(60, OTHER)  # penerbangan yang juga delay tidak ditawarkan
        found = delays.options(self.mine, self.code)["options"]
        ids = [o["flight_id"] for o in found]
        self.assertTrue(ids)
        self.assertNotIn(FLIGHT, ids)
        self.assertNotIn(OTHER, ids)
        for option in found:
            self.assertTrue("2026-12-02" <= option["date"] <= "2026-12-04")
            self.assertEqual(len(option["seats"]), 2)
            self.assertFalse(delays._taken(self.conn, option["flight_id"]) & set(option["seats"]))
        with self.assertRaises(BookingError):
            delays.options(Bookings(self.conn, "x", NOW), self.code)

    def test_propose_then_confirm_moves_everything(self):
        first = self.booking["seats"][0]
        checkin.propose_extras(self.mine, self.code, first, 10, "")
        checkin.confirm_extras(self.mine, self.code)
        checkin.check_in(Bookings(self.conn, "owner", OPEN), self.code, True)
        self.delay()
        target = delays.options(self.mine, self.code)["options"][0]
        proposed = delays.propose(self.mine, self.code, target["flight_id"].lower())
        self.assertEqual(proposed["flight_id"], FLIGHT)  # belum pindah
        moved = delays.confirm(self.mine, self.code)
        self.assertEqual(moved["flight_id"], target["flight_id"])
        self.assertEqual(moved["seats"], target["seats"])
        self.assertEqual(set(moved["passengers"]), set(target["seats"]))
        self.assertEqual(moved["extras"][target["seats"][0]]["baggage_kg"], 10)
        self.assertEqual((moved["checked_in"], moved["delay"]), (False, None))
        self.assertEqual(moved["total"], self.booking["total"] + 400_000)  # tanpa biaya pindah
        self.assertFalse(delays._taken(self.conn, FLIGHT) & set(self.booking["seats"]))
        with self.assertRaises(BookingError):
            delays.confirm(self.mine, self.code)

    def test_seat_assignment(self):
        self.assertEqual(delays.assign_seats(["14A", "14B"], set()), ["14A", "14B"])
        moved = delays.assign_seats(["14A", "14B"], {"14A"})
        self.assertEqual(moved[1], "14B")
        self.assertEqual(seats.seat_info(moved[0], 0)["position"], "window")
        self.assertNotIn(moved[0], ("14A", "14B"))
        self.assertEqual(delays.assign_seats(["1A"], {"1A"})[0][-1] in "AF", True)
        self.assertIsNone(delays.assign_seats(["1A"], set(seats.all_seats("business"))))
        exit_free = delays.assign_seats(["14A"], set(seats.all_seats("economy")) - {"12A"})
        self.assertIsNone(exit_free)  # tidak dipindah paksa ke pintu darurat

    def test_seat_taken_between_proposal_and_confirm(self):
        self.delay()
        target = delays.options(self.mine, self.code)["options"][0]
        delays.propose(self.mine, self.code, target["flight_id"])
        Bookings(self.conn, "other", NOW).hold(target["flight_id"], target["seats"][:1])
        with self.assertRaisesRegex(BookingError, "diambil"):
            delays.confirm(self.mine, self.code)
        self.assertEqual(self.mine.get(self.code)["flight_id"], FLIGHT)

    def test_invalid_expired_and_revoked(self):
        self.delay()
        with self.assertRaises(BookingError):
            delays.propose(self.mine, self.code, "FF201-20261202")  # rute lain
        target = delays.options(self.mine, self.code)["options"][0]["flight_id"]
        delays.propose(self.mine, self.code, target)
        with self.assertRaisesRegex(BookingError, "kedaluwarsa"):
            delays.confirm(Bookings(self.conn, "owner", NOW + timedelta(minutes=11)), self.code)
        self.delay(0)  # delay dicabut admin
        with self.assertRaisesRegex(BookingError, "minimal 60"):
            delays.confirm(self.mine, self.code)

    def test_agent_and_audit(self):
        ops.change_delay(self.conn, "bos", FLIGHT.lower(), 90, "teknis", NOW)
        self.assertEqual(ops.audit_entries(self.conn)[0]["action"], "tetapkan delay")
        guest = FlightTools(self.conn, NOW)
        self.assertEqual(guest.run("get_flight_status", {"flight_id": FLIGHT})["status"], "terlambat")
        self.assertTrue(guest.run("get_reschedule_options", {"code": self.code})["login_required"])
        tools = FlightTools(self.conn, NOW, "owner", role="passenger")
        target = tools.run("get_reschedule_options", {"code": self.code})["options"][0]
        result = tools.run(
            "propose_reschedule", {"code": self.code, "new_flight_id": target["flight_id"]}
        )
        self.assertEqual(result["booking"]["flight_id"], FLIGHT)
        self.assertNotIn("Sari", json.dumps(result))
        self.assertIn("Tool tidak dikenal", tools.run("confirm_reschedule", {})["error"])
        self.assertIn("Tool tidak dikenal", tools.run("set_delay", {})["error"])
        flights = tools.run(
            "search_flights", {"origin": "CGK", "destination": "DPS", "date": "2026-12-02"}
        )["flights"]
        self.assertEqual(next(f for f in flights if f["flight_id"] == FLIGHT)["delay_minutes"], 90)

    def test_approved_cancellation_drops_proposal(self):
        self.delay()
        target = delays.options(self.mine, self.code)["options"][0]["flight_id"]
        delays.propose(self.mine, self.code, target)
        aftersales.request_cancellation(self.mine, self.code, "batal saja")
        aftersales.resolve_cancellation(self.conn, self.code, True, NOW)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM reschedule_proposals").fetchone()[0], 0
        )


@unittest.skipUnless(main, "FastAPI atau httpx belum terpasang")
class DelayHttpTests(unittest.TestCase):
    def test_only_admin_sets_delay(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"DB_PATH": os.path.join(folder, "t.db"), "GEMINI_API_KEY": "fake"}
            fake = mock.patch.object(main, "create_client", lambda: FakeClient(say("ok")))
            with mock.patch.dict(os.environ, env), fake, TestClient(main.app) as http:
                http.headers["x-fawazfly"] = "1"
                conn = main.database()
                auth.create_user(conn, "petugas", "rahasia-uji-123", "staff")
                auth.create_user(conn, "bos", "rahasia-uji-123", "admin")
                flight = conn.execute(
                    "SELECT id FROM flights ORDER BY date DESC LIMIT 1"
                ).fetchone()[0]
                conn.close()
                path, body = f"/api/ops/flights/{flight}/delay", {"minutes": 90, "note": "x"}
                self.assertEqual(http.post(path, json=body).status_code, 401)
                http.post("/api/auth/demo-viewer")
                self.assertEqual(http.post(path, json=body).status_code, 403)
                for name, expected in (("petugas", 403), ("bos", 200)):
                    http.post("/api/auth/login",
                              json={"username": name, "password": "rahasia-uji-123"})
                    self.assertEqual(http.post(path, json=body).status_code, expected, name)


if __name__ == "__main__":
    unittest.main()
