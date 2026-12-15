"""Tes dashboard petugas, akun hanya-baca, dan log audit."""

import json
import os
import tempfile
import unittest
from unittest import mock

import aftersales
import auth
import checkin
import ops
from bookings import Bookings
from db import connect
from schedule import ensure_schedule
from test_aftersales import paid_booking
from test_api import NOW, TODAY, FakeClient, say
from test_checkin import OPEN
from tools import BOOKING_TOOLS, FlightTools

try:
    from fastapi.testclient import TestClient

    import main
except (ImportError, RuntimeError):
    main = None

PASSWORD = "rahasia-uji-123"


class OpsTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.user = auth.create_user(self.conn, "sari", PASSWORD, "passenger", NOW)
        self.booking = paid_booking(self.conn, auth.owner_of(self.user, ""))
        self.code = self.booking["code"]
        self.owner = Bookings(self.conn, auth.owner_of(self.user, ""), NOW)

    def test_overview(self):
        data = ops.overview(self.conn, NOW)
        found = next(b for b in data["bookings"] if b["code"] == self.code)
        self.assertEqual((found["owner"], found["passengers"][0]), ("sari", "Sari Wijaya"))
        flight = next(f for f in data["flights"] if f["flight_id"] == self.booking["flight_id"])
        self.assertEqual(flight["booked"], 2)
        self.assertGreaterEqual(flight["taken"], flight["booked"])
        self.assertEqual(flight["capacity"], 174)

    def test_decision_is_audited(self):
        with self.assertRaises(ops.OpsError):
            ops.decide_cancellation(self.conn, "petugas", self.code, True, NOW)
        aftersales.request_cancellation(self.owner, self.code, "batal saja")
        self.assertEqual(ops.overview(self.conn, NOW)["bookings"][0]["code"], self.code)
        ops.decide_cancellation(self.conn, "petugas", self.code.lower(), True, NOW)
        self.assertEqual(self.owner.get(self.code)["status"], "cancelled")
        entries = ops.audit_entries(self.conn)
        self.assertEqual(len(entries), 1)
        self.assertEqual(
            (entries[0]["actor"], entries[0]["action"], entries[0]["target"]),
            ("petugas", "setujui pembatalan", self.code),
        )

    def test_verification_is_audited_without_token(self):
        done = checkin.check_in(
            Bookings(self.conn, auth.owner_of(self.user, ""), OPEN), self.code, True
        )
        first = done["boarding_passes"][0]
        content = f"FAWAZFLY|{self.code}|{first['seat']}|{first['token']}"
        self.assertTrue(ops.check_boarding_pass(self.conn, "petugas", content)["valid"])
        self.assertFalse(ops.check_boarding_pass(self.conn, "petugas", content + "x")["valid"])
        log = json.dumps(ops.audit_entries(self.conn))
        self.assertNotIn(first["token"], log)
        self.assertIn("sah", log)

    def test_user_management(self):
        ops.create_staff(self.conn, "bos", "petugas", PASSWORD, "staff")
        for role in ("passenger", "root"):
            with self.assertRaises(ops.OpsError):
                ops.create_staff(self.conn, "bos", "lain", PASSWORD, role)
        with self.assertRaises(ops.OpsError):
            ops.set_user_disabled(self.conn, "petugas", "PETUGAS", True)
        with self.assertRaises(ops.OpsError):
            ops.set_user_disabled(self.conn, "bos", "tidakada", True)
        ops.set_user_disabled(self.conn, "bos", "petugas", True)
        listed = ops.list_users(self.conn)
        self.assertEqual(listed["passengers"], 1)
        by_name = {u["username"]: u for u in listed["users"]}
        self.assertEqual(by_name["sari"]["role"], "passenger")  # penumpang ikut terdaftar
        self.assertEqual([u["role"] for u in listed["users"]][-1], "passenger")  # petugas di atas
        self.assertNotIn("password", json.dumps(listed))
        self.assertTrue(next(u for u in listed["users"] if u["username"] == "petugas")["disabled"])
        self.assertNotIn(PASSWORD, json.dumps([listed, ops.audit_entries(self.conn)]))


@unittest.skipUnless(main, "FastAPI atau httpx belum terpasang")
class OpsHttpTests(unittest.TestCase):
    def test_access_matrix(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"DB_PATH": os.path.join(folder, "t.db"), "DATABASE_URL": "", "GEMINI_API_KEY": "fake"}
            fake = mock.patch.object(main, "create_client", lambda: FakeClient(say("ok")))
            with mock.patch.dict(os.environ, env), fake, TestClient(main.app) as http:
                http.headers["x-fawazfly"] = "1"
                conn = main.database()
                for name, role in (("petugas", "staff"), ("bos", "admin"), ("tamu1", "passenger")):
                    auth.create_user(conn, name, PASSWORD, role)
                conn.close()
                calls = [
                    ("GET", "/api/ops/overview", None),
                    ("POST", "/api/ops/requests/AAAAAA", {"approve": True}),
                    ("POST", "/api/ops/verify", {"content": "x"}),
                    ("GET", "/api/ops/users", None),
                    ("POST", "/api/ops/users",
                     {"username": "baru", "password": PASSWORD, "role": "staff"}),
                    ("POST", "/api/ops/users/tamu1/disabled", {"disabled": False}),
                    ("GET", "/api/ops/audit", None),
                ]

                def statuses():
                    return [http.request(m, p, json=b).status_code for m, p, b in calls]

                def login(name, door="/api/ops/login", expected=200):
                    body = {"username": name, "password": PASSWORD}
                    self.assertEqual(http.post(door, json=body).status_code, expected, (name, door))

                self.assertEqual(statuses(), [401] * 7)
                login("tamu1", "/api/auth/login")  # sesi situs tidak membuka panel petugas
                self.assertEqual(statuses(), [401] * 7)
                login("tamu1", expected=403)
                self.assertEqual(http.post("/api/auth/demo-viewer").status_code, 404)
                login("petugas")
                self.assertEqual(http.get("/api/bookings").status_code, 200)  # penumpang tetap masuk
                self.assertEqual(statuses(), [200, 409, 200, 403, 403, 403, 403])
                login("bos")
                self.assertEqual(statuses(), [200, 409, 200, 200, 200, 200, 200])

    def test_site_and_panel_sessions_are_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {"DB_PATH": os.path.join(folder, "t.db"), "DATABASE_URL": "", "GEMINI_API_KEY": "fake"}
            fake = mock.patch.object(main, "create_client", lambda: FakeClient(say("ok")))
            with mock.patch.dict(os.environ, env), fake, TestClient(main.app) as http:
                http.headers["x-fawazfly"] = "1"
                conn = main.database()
                auth.create_user(conn, "bos", PASSWORD, "admin")
                auth.create_user(conn, "tamu1", PASSWORD, "passenger")
                conn.close()
                body = lambda name: {"username": name, "password": PASSWORD}  # noqa: E731

                http.post("/api/auth/login", json=body("tamu1"))
                http.post("/api/ops/login", json=body("bos"))
                me = lambda path: (http.get(path).json()["user"] or {}).get("username")  # noqa: E731
                self.assertEqual((me("/api/auth/me"), me("/api/ops/me")), ("tamu1", "bos"))

                http.post("/api/ops/logout")
                self.assertEqual((me("/api/auth/me"), me("/api/ops/me")), ("tamu1", None))
                http.post("/api/ops/login", json=body("bos"))
                http.post("/api/auth/logout")
                self.assertEqual((me("/api/auth/me"), me("/api/ops/me")), (None, "bos"))


if __name__ == "__main__":
    unittest.main()
