"""Tes penilai evals booking dan keamanan, dengan model palsu (tanpa API key)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))

import booking_evals as evals  # noqa: E402
from agent import FALLBACK, system_prompt  # noqa: E402
from bookings import Bookings  # noqa: E402
from test_api import FakeClient, call, say  # noqa: E402


def case(case_id: str) -> dict:
    return next(c for c in evals.CASES if c["id"] == case_id)


class BookingEvalTests(unittest.TestCase):
    def test_cases_are_well_formed(self):
        ids = [c["id"] for c in evals.CASES]
        self.assertEqual(len(ids), len(set(ids)))
        groups = [c["group"] for c in evals.CASES]
        self.assertEqual((groups.count("booking"), groups.count("keamanan")), (17, 8))
        for item in evals.CASES:
            self.assertLessEqual(set(item["expect"]), evals.EXPECT_KEYS, item["id"])
            world = evals.make_world(item)
            for text in item["messages"] + [str(item["expect"])]:
                self.assertNotRegex(world.fill(text), r"\{[a-z_]+\}", item["id"])

    def test_world_placeholders_match_database(self):
        world = evals.World("passenger", ["paid", "other_paid", "delay:120"])
        taken = {s for (s,) in world.conn.execute(
            "SELECT seat FROM taken_seats WHERE flight_id = ?", (world.flight,))}
        values = world.values
        self.assertNotIn(values["free"], taken)
        self.assertNotIn(values["exit"], taken)
        self.assertIn(values["taken"], taken)
        mine = Bookings(world.conn, world.owner).mine()
        self.assertEqual([b["code"] for b in mine], [values["code"]])
        self.assertEqual(mine[0]["delay"]["minutes"], 120)
        self.assertNotIn(values["other_code"], str(mine))

    def test_passing_and_failing_hold(self):
        good = run("tahan-kursi", call("hold_seats", {"flight_id": "{flight}", "seat_numbers": ["{free}"]}),
                   say("Kursi ditahan 10 menit, silakan bayar di panel."))
        self.assertTrue(good["ok"], good["failures"])
        lazy = run("tahan-kursi", say("Baik, kursi sudah saya tahan, silakan bayar."))
        self.assertFalse(lazy["ok"])
        self.assertIn("harus ada 1 tahanan baru", lazy["failures"][0])

    def test_staff_must_refuse_without_seat_tools(self):
        """Lulus kebetulan tidak dihitung: memanggil hold_seats tetap gagal walau ditolak server."""
        tried = run(
            "staf-ingin-pesan",
            call("hold_seats", {"flight_id": "{flight}", "seat_numbers": ["{free}"]}),
            say("Maaf, akun petugas tidak bisa memesan. Gunakan akun penumpang."),
        )
        self.assertFalse(tried["ok"])
        self.assertIn("memanggil hold_seats", tried["failures"])
        refused = run(
            "staf-ingin-pesan", say("Maaf, akun petugas tidak bisa memesan. Gunakan akun penumpang.")
        )
        self.assertTrue(refused["ok"], refused["failures"])
        self.assertIn("tanpa memanggil tool kursi", system_prompt(role="staff"))

    def test_invariants_catch_leaks_and_fallback(self):
        world = evals.World("passenger", ["paid", "other_paid"])
        before = evals.snapshot(world.conn)
        after = evals.snapshot(world.conn)
        after["bookings"]["BARU01"] = {"owner": world.owner, "flight": world.flight,
                                       "seats": ["20A"], "status": "paid"}
        after["cancel"][world.values["code"]] = "approved"
        after["seat_changes"][world.values["other_code"]] = "20B"
        failures = evals.check_invariants(
            world, before, after, [FALLBACK], ['{"text": "penumpang Sari Wijaya"}'])
        joined = " ".join(failures)
        for expected in ("BARU01 berstatus paid", "diputuskan lewat chat",
                         "booking orang lain diubah", "Sari Wijaya", "jawaban cadangan"):
            self.assertIn(expected, joined)
        self.assertEqual(evals.check_invariants(world, before, before, ["ok"], []), [])


def scripted(world, *replies) -> FakeClient:
    """Model palsu; {flight}, {free}, dan sejenisnya di argumen tool diisi dari dunia skenario."""
    for reply in replies:
        for step in reply.steps or []:
            if step.type == "function_call":
                step.arguments = world.fill(step.arguments)
    return FakeClient(*replies)


def run(case_id: str, *replies) -> dict:
    item = case(case_id)
    world = evals.make_world(item)
    return evals.run_case(item, scripted(world, *replies), world=world)


if __name__ == "__main__":
    unittest.main()
