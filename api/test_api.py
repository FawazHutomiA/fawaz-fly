"""Tes tanpa API key. Tes HTTP dilewati jika FastAPI atau httpx belum terpasang."""

import os
import secrets
import tempfile
import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest import mock

import chat
import seats
from agent import FALLBACK, MAX_STEPS, system_prompt
from db import connect
from schedule import ensure_schedule
from tools import TOOL_DECLARATIONS, FlightTools

try:
    from fastapi.testclient import TestClient

    import main
except (ImportError, RuntimeError):
    main = None

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)  # 10.00 WIB


class Step(SimpleNamespace):
    def model_dump(self, **_):
        return dict(vars(self))


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.interactions = self

    def create(self, **kw):
        self.requests.append({**kw, "input": list(kw["input"])})
        return self.replies.pop(0)


def call(name, arguments):
    step = Step(type="function_call", id="c1", name=name, arguments=arguments)
    return SimpleNamespace(steps=[step], output_text="")


def say(text):
    return SimpleNamespace(steps=[Step(type="model_output")], output_text=text)


def sign_in(http):
    """Login sebagai akun penumpang baru (sudah terverifikasi) pada TestClient."""
    import auth

    http.headers["x-fawazfly"] = "1"
    name, password = f"tamu-{secrets.token_hex(3)}", "rahasia-uji-123"
    conn = main.database()
    auth.create_user(conn, name, password, "passenger")
    conn.close()
    body = {"username": name, "password": password}
    assert http.post("/api/auth/login", json=body).status_code == 200


def fresh_db():
    conn = connect()
    ensure_schedule(conn, TODAY)
    return conn


class SeatTests(unittest.TestCase):
    def test_layout(self):
        self.assertEqual(len(seats.all_seats("business")), 12)
        self.assertEqual(len(seats.all_seats("economy")), 162)

    def test_info_and_price(self):
        self.assertEqual(seats.seat_info("1a", 100_000)["price"], 250_000)
        self.assertEqual(seats.seat_info("1C", 100_000)["position"], "aisle")
        self.assertEqual(seats.seat_info("14B", 100_000)["position"], "middle")
        self.assertEqual(seats.seat_info("12F", 100_000)["price"], 200_000)
        self.assertEqual(seats.seat_info("4A", 100_000)["price"], 150_000)
        for wrong in ("", "A", "0A", "04A", "31A", "1B", "14G", "²A", "-4A"):
            self.assertIsNone(seats.seat_info(wrong, 100_000), wrong)

    def test_recommend_stays_on_one_side(self):
        for option in seats.recommend(set(), 100_000, 2, "economy", "window"):
            self.assertFalse(option["across_aisle"])
            self.assertTrue({s[-1] for s in option["seats"]} & {"A", "F"})
            self.assertNotIn(int(option["seats"][0][:-1]), seats.EXIT_ROWS)

    def test_recommend_across_aisle_only_when_needed(self):
        self.assertTrue(seats.recommend(set(), 100_000, 4)[0]["across_aisle"])
        taken = set(seats.all_seats("economy"))
        self.assertEqual(seats.recommend(taken, 100_000, 1), [])
        free = taken - {"20C", "20D"}
        only = seats.recommend(set(seats.all_seats("economy")) - {"20C", "20D"}, 100_000, 2)
        self.assertEqual(only[0]["seats"], ["20C", "20D"])
        self.assertTrue(only[0]["across_aisle"])
        self.assertIn("20A", free)


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_db()
        self.tools = FlightTools(self.conn, NOW)

    def search(self, origin="Jakarta", destination="bali", day="2026-12-02"):
        return self.tools.run(
            "search_flights", {"origin": origin, "destination": destination, "date": day}
        )

    def test_search_sorted_by_price(self):
        flights = self.search()["flights"]
        self.assertEqual([f["code"] for f in flights], ["FF105", "FF101"])
        self.assertEqual(flights[0]["arrives"], "17:50")  # WITA

    def test_departed_flights_hidden(self):
        codes = [f["code"] for f in self.search(day="2026-12-01")["flights"]]
        self.assertEqual(codes, ["FF105"])  # FF101 berangkat 07.00, sekarang 10.00
        self.assertIn("error", self.tools.get_seat_map("FF101-20261201"))

    def test_bad_search(self):
        self.assertIn("error", self.search(destination="Jakarta"))
        self.assertIn("error", self.search(destination="Paris"))
        self.assertIn("error", self.search(day="besok"))
        self.assertEqual(self.search(day="2027-05-01")["flights"], [])

    def test_schedule_is_idempotent(self):
        before = self.conn.execute("SELECT COUNT(*) FROM taken_seats").fetchone()[0]
        ensure_schedule(self.conn, TODAY)
        after = self.conn.execute("SELECT COUNT(*) FROM taken_seats").fetchone()[0]
        self.assertEqual(before, after)

    def test_availability_is_consistent(self):
        flight_id = self.search()["flights"][0]["flight_id"]
        free = self.tools.get_seat_map(flight_id)["free_seats_by_row"]
        view = self.tools.seat_map_view(flight_id)["seats"]
        self.assertEqual(
            sum(len(v) for cabin in free.values() for v in cabin.values()),
            sum(s["available"] for s in view),
        )
        taken = next(s["seat"] for s in view if not s["available"])
        self.assertFalse(self.tools.get_seat_info(flight_id, taken)["available"])
        for option in self.tools.recommend_seats(flight_id, 2, "economy", "any")["options"]:
            for seat in option["seats"]:
                self.assertTrue(self.tools.get_seat_info(flight_id, seat)["available"])

    def test_invalid_arguments(self):
        flight_id = "FF105-20261202"
        for count in (0, 5, 1.5, "2"):
            self.assertIn("error", self.tools.recommend_seats(flight_id, count, "economy", "any"))
        self.assertIn("error", self.tools.run("drop_table", {}))
        self.assertIn("error", self.tools.run("get_seat_map", {"x": 1}))
        self.assertIn("error", self.tools.get_seat_map("' OR 1=1 --"))

    def test_declared_tools_exist(self):
        for tool in TOOL_DECLARATIONS:
            error = self.tools.run(tool["name"], {}).get("error", "")
            self.assertNotIn("Tool tidak dikenal", error)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.conn, self.session = connect(), chat.new_session_id()
        ensure_schedule(self.conn)

    def test_tool_result_returned_and_history_saved(self):
        client = FakeClient(call("get_seat_map", {"flight_id": "x"}), say("Maaf"), say("Halo"))
        result = chat.handle(self.conn, client, self.session, "kursi?")
        self.assertEqual(result["trace"][0]["tool"], "get_seat_map")
        self.assertEqual(client.requests[1]["input"][-1]["call_id"], "c1")
        chat.handle(self.conn, client, self.session, "halo")
        self.assertEqual(client.requests[2]["input"][0]["content"][0]["text"], "kursi?")

    def test_step_limit_and_errors(self):
        client = FakeClient(*[call("get_seat_map", {"flight_id": "x"})] * MAX_STEPS)
        self.assertEqual(chat.handle(self.conn, client, self.session, "a")["reply"], FALLBACK)
        with self.assertLogs("fawaz-fly", "ERROR"):
            self.assertEqual(
                chat.handle(self.conn, FakeClient(), self.session, "b")["reply"], FALLBACK
            )

    def test_limits(self):
        for text in (" ", "a" * (chat.MAX_LENGTH + 1)):
            with self.assertRaises(chat.Rejected):
                chat.handle(self.conn, FakeClient(), self.session, text)
        with mock.patch.object(chat, "MAX_GUEST_PER_HOUR", 1):
            chat.handle(self.conn, FakeClient(say("ok")), self.session, "a")
            with self.assertRaises(chat.Rejected):
                chat.handle(self.conn, FakeClient(say("ok")), self.session, "b")

    def test_prompt_has_today(self):
        self.assertIn("Selasa, 2026-12-01", system_prompt(NOW))


@unittest.skipUnless(main, "FastAPI atau httpx belum terpasang")
class HttpTests(unittest.TestCase):
    def test_flow(self):
        fake = FakeClient(say("Halo!"))
        with tempfile.TemporaryDirectory() as folder:
            env = {"DB_PATH": os.path.join(folder, "t.db"), "DATABASE_URL": "", "GEMINI_API_KEY": "fake"}
            with mock.patch.dict(os.environ, env), mock.patch.object(main, "create_client", lambda: fake):
                with TestClient(main.app) as http:
                    http.headers["x-fawazfly"] = "1"
                    r = http.post("/api/chat", json={"message": "halo"})
                    self.assertEqual(r.json()["reply"], "Halo!")
                    self.assertIn("HttpOnly", r.headers["set-cookie"])
                    self.assertEqual(http.post("/api/chat", json={"message": " "}).status_code, 400)
                    self.assertEqual(http.get("/api/flights/NOPE/seats").status_code, 404)
                    self.assertEqual(http.get("/api/health").json(), {"ok": True})


if __name__ == "__main__":
    unittest.main()
