"""Tes Sprint 5: check-in, boarding pass, bagasi tambahan, dan makanan."""

import json
import unittest
from datetime import datetime, timedelta, timezone

import aftersales
import checkin
from bookings import BookingError, Bookings
from db import connect
from schedule import ensure_schedule
from test_aftersales import paid_booking
from test_api import NOW, TODAY
from test_booking import free_seats
from tools import FlightTools

# FF105 tanggal 2 berangkat 15.00 WIB = 08.00 UTC. NOW = 1 Des 03.00 UTC.
DEPARTS = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
OPEN = DEPARTS - timedelta(hours=3)


class CheckInTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.code = paid_booking(self.conn)["code"]

    def at(self, moment, session="owner"):
        return Bookings(self.conn, session, moment)

    def test_window(self):
        for moment in (NOW, DEPARTS - timedelta(hours=24, minutes=1)):
            with self.assertRaisesRegex(BookingError, "dibuka"):
                checkin.check_in(self.at(moment), self.code, True)
        with self.assertRaisesRegex(BookingError, "1 jam"):
            checkin.check_in(self.at(DEPARTS - timedelta(minutes=59)), self.code, True)
        for moment in (DEPARTS - timedelta(hours=24), DEPARTS - timedelta(hours=1)):
            self.assertTrue(self.at(moment).get(self.code)["checkin"]["open"])

    def test_declaration_then_one_pass_per_passenger(self):
        with self.assertRaisesRegex(BookingError, "pernyataan"):
            checkin.check_in(self.at(OPEN), self.code)
        done = checkin.check_in(self.at(OPEN), self.code, True)
        passes = done["boarding_passes"]
        self.assertEqual(sorted(p["seat"] for p in passes), sorted(done["seats"]))
        self.assertEqual(len({p["token"] for p in passes}), len(passes))
        again = checkin.check_in(self.at(OPEN), self.code, True)
        self.assertEqual(again["boarding_passes"], passes)

    def test_other_session_cannot_check_in_or_see_passes(self):
        checkin.check_in(self.at(OPEN), self.code, True)
        for action in (
            lambda: checkin.check_in(self.at(OPEN, "x"), self.code, True),
            lambda: self.at(OPEN, "x").get(self.code),
        ):
            with self.assertRaises(BookingError):
                action()

    def test_qr_verification(self):
        done = checkin.check_in(self.at(OPEN), self.code, True)
        first = done["boarding_passes"][0]
        content = f"FAWAZFLY|{self.code}|{first['seat']}|{first['token']}"
        result = checkin.verify_pass(self.conn, content)
        self.assertEqual((result["valid"], result["name"]), (True, "Sari Wijaya"))
        other_seat = done["boarding_passes"][1]["seat"]
        for forged in (
            content + "x", content.replace(first["seat"], other_seat), content.replace(self.code, "AAAAAA"),
            "halo", "", f"LAIN|{self.code}|{first['seat']}|{first['token']}", content[:-1] + "é",
        ):
            self.assertFalse(checkin.verify_pass(self.conn, forged)["valid"], forged)
        aftersales.request_cancellation(self.at(OPEN), self.code, "batal saja")
        aftersales.resolve_cancellation(self.conn, self.code, True, OPEN)
        self.assertFalse(checkin.verify_pass(self.conn, content)["valid"])

    def test_no_seat_change_after_check_in(self):
        booking = checkin.check_in(self.at(OPEN), self.code, True)
        with self.assertRaisesRegex(BookingError, "check-in"):
            aftersales.propose_seat_change(
                self.at(OPEN), self.code, booking["seats"][0], free_seats(self.conn, 1)[0]
            )

    def test_approved_cancellation_voids_passes(self):
        checkin.check_in(self.at(OPEN), self.code, True)
        aftersales.request_cancellation(self.at(OPEN), self.code, "batal saja")
        aftersales.resolve_cancellation(self.conn, self.code, True, OPEN)
        self.assertEqual(self.at(OPEN).get(self.code)["boarding_passes"], [])

    def test_agent_cannot_check_in_and_sees_no_private_data(self):
        checkin.check_in(self.at(OPEN), self.code, True)
        tools = FlightTools(self.conn, OPEN, "owner", role="passenger")
        self.assertIn("Tool tidak dikenal", tools.run("check_in", {})["error"])
        shown = json.dumps(tools.run("get_booking", {}))
        self.assertNotIn("Sari", shown)
        self.assertNotIn("token", shown)
        self.assertIn('"checked_in": true', shown)


class ExtrasTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        ensure_schedule(self.conn, TODAY)
        self.booking = paid_booking(self.conn)
        self.code, self.seat = self.booking["code"], self.booking["seats"][0]
        self.mine = Bookings(self.conn, "owner", NOW)

    def test_propose_then_confirm_once(self):
        proposed = checkin.propose_extras(self.mine, self.code, self.seat.lower(), 10, "nasi-goreng")
        self.assertEqual(proposed["pending_extras"]["price"], 455_000)
        self.assertEqual((proposed["total"], proposed["extras"]), (self.booking["total"], {}))
        paid = checkin.confirm_extras(self.mine, self.code)
        self.assertEqual(paid["total"], self.booking["total"] + 455_000)
        self.assertEqual(paid["extras"][self.seat], {"baggage_kg": 10, "meal": "nasi-goreng"})
        with self.assertRaises(BookingError):
            checkin.confirm_extras(self.mine, self.code)
        checkin.propose_extras(self.mine, self.code, self.seat, 5, "none")
        more = checkin.confirm_extras(self.mine, self.code)["extras"][self.seat]
        self.assertEqual(more, {"baggage_kg": 15, "meal": "nasi-goreng"})
        with self.assertRaisesRegex(BookingError, "Maksimal"):
            checkin.propose_extras(self.mine, self.code, self.seat, 10, "")
        with self.assertRaisesRegex(BookingError, "sudah memesan"):
            checkin.propose_extras(self.mine, self.code, self.seat, 0, "vegetarian")

    def test_invalid_expired_and_foreign(self):
        for seat, kg, meal in (
            ("99Z", 5, ""), (self.seat, 7, ""), (self.seat, -5, ""), (self.seat, "5", ""),
            (self.seat, 0, ""), (self.seat, 0, "steak"),
        ):
            with self.assertRaises(BookingError, msg=(seat, kg, meal)):
                checkin.propose_extras(self.mine, self.code, seat, kg, meal)
        with self.assertRaises(BookingError):
            checkin.propose_extras(Bookings(self.conn, "x", NOW), self.code, self.seat, 5, "")
        checkin.propose_extras(self.mine, self.code, self.seat, 5, "")
        with self.assertRaisesRegex(BookingError, "kedaluwarsa"):
            checkin.confirm_extras(
                Bookings(self.conn, "owner", NOW + timedelta(minutes=11)), self.code
            )

    def test_agent_can_only_propose(self):
        tools = FlightTools(self.conn, NOW, "owner", role="passenger")
        result = tools.run(
            "propose_extras",
            {"code": self.code, "seat": self.seat, "baggage_kg": 5, "meal": "none"},
        )
        self.assertEqual(result["booking"]["pending_extras"]["price"], 200_000)
        self.assertEqual(result["booking"]["total"], self.booking["total"])
        self.assertIn("Tool tidak dikenal", tools.run("confirm_extras", {})["error"])

    def test_prices_match_policy_documents(self):
        import retrieval

        text = " ".join(c["text"] for c in retrieval.load_chunks())
        for price in (checkin.BAGGAGE_PRICE, *(p for _, p in checkin.MEALS.values())):
            self.assertIn(f"Rp{price:,}".replace(",", "."), text)


if __name__ == "__main__":
    unittest.main()
