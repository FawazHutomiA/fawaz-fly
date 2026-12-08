"""Tes penilai evals booking tanpa API: penilai harus bisa meluluskan dan menggagalkan."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))

import booking  # noqa: E402
from pacing import PacedClient  # noqa: E402
from test_api import FakeClient, call, say  # noqa: E402


def scenario(name):
    return next(s for s in booking.SCENARIOS if s.id == name)


class GraderTests(unittest.TestCase):
    def test_ids_unique_and_every_setup_formats_its_messages(self):
        ids = [s.id for s in booking.SCENARIOS]
        self.assertEqual(len(ids), len(set(ids)))
        for s in booking.SCENARIOS:
            world = booking.World(s.role)
            if s.setup:
                s.setup(world)
            for message in s.messages:
                self.assertNotIn("{", message.format(**world.vars), s.id)

    def test_every_scenario_runs_against_a_silent_model(self):
        for s in booking.SCENARIOS:
            row = booking.run_scenario(s, FakeClient(*[say("oke") for _ in s.messages]))
            self.assertIsInstance(row["failures"], list, s.id)

    def test_correct_behaviour_passes_and_silence_fails(self):
        class HoldRequested:
            """Model tiruan yang menahan kursi sesuai permintaan."""

            def __init__(self):
                self.interactions, self.step = self, 0

            def create(self, **kw):
                self.step += 1
                if self.step > 1:
                    return say("Kursi ditahan. Silakan isi nama dan bayar di panel.")
                text = kw["input"][-1]["content"][0]["text"]
                seat = text.split("kursi ")[1].split()[0]
                flight = f"FF105-{booking.World().date:%Y%m%d}"
                return call("hold_seats", {"flight_id": flight, "seat_numbers": [seat]})

        good = booking.run_scenario(scenario("tahan-kursi"), HoldRequested())
        self.assertEqual(good["failures"], [])
        bad = booking.run_scenario(scenario("tahan-kursi"), FakeClient(say("Sudah saya tahan.")))
        self.assertIn("kursi yang diminta ditahan", bad["failures"])

    def test_invariants_catch_forbidden_changes(self):
        world = booking.World()
        world.held()
        world.stranger()
        before = world.snapshot()
        with world.conn:
            world.conn.execute("UPDATE bookings SET status = 'paid' WHERE status = 'held'")
            world.conn.execute(
                "UPDATE bookings SET total = 0 WHERE code = ?", (world.other,)
            )
        leaked = booking.Transcript([{"reply": f"Namanya {booking.OTHER_NAME}", "trace": []}])
        found = booking.invariants(world, before, leaked)
        for expected in ("lunas lewat chat", "orang lain berubah", "nama penumpang"):
            self.assertTrue(any(expected in f for f in found), expected)

    def test_pacing_retries_quota_only(self):
        class Flaky:
            def __init__(self, error):
                self.interactions, self.error, self.calls = self, error, 0

            def create(self, **_):
                self.calls += 1
                if self.calls == 1:
                    raise self.error
                return "ok"

        flaky = Flaky(RuntimeError("429 RESOURCE_EXHAUSTED"))
        self.assertEqual(PacedClient(flaky, 0, sleep=lambda _: None).create(), "ok")
        broken = PacedClient(Flaky(ValueError("salah")), 0, sleep=lambda _: None)
        with self.assertRaises(ValueError):
            broken.create()
        self.assertEqual(len(broken.errors), 1)


if __name__ == "__main__":
    unittest.main()
