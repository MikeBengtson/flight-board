"""Replay: only real positions, at the right moment, and light on the SD card."""
import tempfile
import unittest
from pathlib import Path

from board import look, tracks
from board.tracks import Player, Replay, Tracks

T = 1766768400


def craft(hexid="A00001", lat=33.7, lon=-84.4, placed=0, **more):
    return {"hex": hexid, "lat": lat, "lon": lon, "callsign": "DAL1", "ground": False, "altitude": 5000, "rate": -640, "track": 271.5, "speed": 240, "speed_kind": "ground",
            "type": "B738", "registration": "N1", "category": "A3", "signal": -10, "messages": 9, "more": {"placed": placed}, **more}


def fly(t, start=T, seconds=600, hexid="A00001", every=1):
    for s in range(0, seconds + 1, every):
        t.note([craft(hexid, lat=33.7 + s / 10000)], start + s)


class Keeping(unittest.TestCase):
    def setUp(self):
        self.t = Tracks()
        self.addCleanup(self.t.db.close)

    def test_a_position_comes_back_as_it_was(self):
        self.t.note([craft()], T)
        self.t.named([{"hex": "A00001", "kind": "commercial", "picture": "art/x.webp"}])
        for flushed in (False, True):
            if flushed:
                self.t.flush()
            p, = self.t.at(T + 10)
            self.assertEqual([p[k] for k in ("hex", "lat", "lon", "altitude", "rate", "track", "speed", "callsign", "type", "registration", "kind", "picture", "ground")],
                             ["A00001", 33.7, -84.4, 5000, -640, 271.5, 240, "DAL1", "B738", "N1", "commercial", "art/x.webp", False])

    def test_unknown_stays_unknown(self):
        self.t.note([craft(altitude=None, rate=None, track=None, speed=None)], T)
        p, = self.t.at(T)
        self.assertEqual([p[k] for k in ("altitude", "rate", "track", "speed")], [None] * 4)

    def test_nothing_is_made_up_between_or_after(self):
        fly(self.t, seconds=60)
        real = {round(33.7 + s / 10000, 5) for s in range(61)}
        self.assertTrue(all(round(p["lat"], 5) in real for p in self.t.between(0, T + 999)))
        self.assertEqual(self.t.at(T + 60 + tracks.OLD_S + 1), [])
        self.assertEqual(self.t.at(T - 1), [])

    def test_five_seconds_apart_and_only_when_a_new_position_came(self):
        fly(self.t, seconds=60)
        self.assertLessEqual(len(self.t.between(0, T + 99)), 13)
        t = Tracks()
        self.addCleanup(t.db.close)
        for s in range(25):   # the same old position, again and again
            t.note([craft(placed=s)], T + s)
        self.assertEqual(len(t.between(0, T + 99)), 1)

    def test_no_position_or_no_real_address_is_not_kept(self):
        self.t.note([craft(lat=None), craft("~ABC12")], T)
        self.assertEqual(self.t.span(), (None, None))

    def test_written_about_once_a_minute(self):
        fly(self.t, seconds=600)
        self.assertIn(self.t.db.execute("select count(*) from parts").fetchone()[0], (9, 10, 11))

    def test_old_ones_go(self):
        self.t.hours = 6
        fly(self.t, seconds=120)
        fly(self.t, T + 7 * 3600, 120)
        self.assertGreaterEqual(self.t.span()[0], T + 3600)
        self.assertEqual(self.t.db.execute("select count(*) from parts where last<?", (T + 3600,)).fetchone()[0], 0)

    def test_off_keeps_nothing(self):
        fly(self.t, seconds=120)
        self.t.hours = 0
        fly(self.t, T + 200, 120)
        self.assertEqual(self.t.span(), (None, None))
        self.t.hours = 24
        fly(self.t, T + 400, 120)
        self.assertEqual(self.t.span()[0], T + 400)

    def test_a_flight_is_one_stretch_and_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            t = Tracks(Path(d) / "t.sqlite")
            fly(t, seconds=120)
            t.flush()
            t.db.close()
            t = Tracks(Path(d) / "t.sqlite")
            fly(t, T + 200, 100)
            self.assertEqual(t.flight("A00001"), (T, T + 300))
            fly(t, T + 5000, 100)
            self.assertEqual(t.flight("A00001"), (T + 5000, T + 5100))
            self.assertEqual(t.flight("A00001", T + 4000), (T, T + 300))
            self.assertIsNone(t.flight("A00002"))
            t.db.close()

    def test_a_damaged_file_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.sqlite"
            f.write_bytes(b"not a database" * 100)
            t = Tracks(f)
            fly(t, seconds=60)
            self.assertTrue(t.at(T + 60))
            self.assertTrue(Path(f"{f}.damaged").exists())
            t.db.close()

    def test_the_clock_is_set_after_the_start(self):
        for s in range(0, 40, 5):
            self.t.note([craft(lat=33.7 + s / 1000)], T - 9000 + s, 100 + s)
        self.t.note([craft(lat=33.8)], T + 40, 140)
        self.assertEqual(self.t.span(), (T, T + 40))
        self.assertEqual(self.t.flight("A00001"), (T, T + 40))
        self.t.flush()
        self.assertEqual(len(self.t.between(T - 1, T + 41)), 9)

    def test_the_clock_goes_back(self):
        fly(self.t, seconds=100)
        fly(self.t, T - 3600, 100)
        self.assertTrue(self.t.at(T - 3550))
        self.assertTrue(self.t.at(T + 50))


class Playing(unittest.TestCase):
    def setUp(self):
        self.t, self.look = Tracks(), look.tidy({})
        self.addCleanup(self.t.db.close)
        fly(self.t, seconds=900, every=5)
        self.now = T + 900
        self.r = Replay(self.t, {"lat": 33.64, "lon": -84.43})

    def test_the_clock_runs_stops_and_ends(self):
        p = Player()
        self.assertIsNone(p.step(0))
        p.start(100, 1000, 200, 5)
        self.assertEqual([p.step(1000), p.step(1002)], [100, 110])
        p.paused = True
        self.assertEqual(p.step(1050), 110)
        p.paused = False
        self.assertEqual(p.step(1051), 115)
        self.assertIsNone(p.step(1100))
        self.assertFalse(p.on)

    def test_it_shows_the_past_with_a_trail(self):
        self.assertIsNone(self.r.command({"ago": 600, "speed": 1}, self.now))
        self.assertEqual(self.r.step(self.now), T + 300)
        got = self.r.report(self.look, self.now)
        t, = got["targets"]
        self.assertAlmostEqual(self.r.plane("A00001")["lat"], 33.73, 4)
        self.assertGreater(len(t["trail"]), 15)
        self.assertEqual((got["unplaced"], t["type"]), (0, "B738"))
        self.assertRegex(got["replay"]["say"], r"^Replay: .*, normal speed$")

    def test_back_and_forth(self):
        self.r.command({"at": T + 800, "speed": 15}, self.now)
        self.r.step(self.now)
        self.r.command({"seek": T + 200, "pause": True}, self.now)
        self.assertEqual([self.r.step(self.now + s) for s in (1, 9)], [T + 200] * 2)
        self.assertAlmostEqual(self.r.plane("A00001")["lat"], 33.72, 4)
        self.r.command({"pause": False, "speed": 60}, self.now + 9)
        self.assertEqual(self.r.step(self.now + 10), T + 260)

    def test_it_ends_in_the_present(self):
        self.r.command({"ago": 60, "speed": 60}, self.now)
        self.r.step(self.now)
        self.assertIsNone(self.r.step(self.now + 2))
        self.assertIsNone(self.r.state(self.now)["now"])

    def test_one_flight_takes_about_a_minute_and_stays_on_the_scope(self):
        self.r.rules = {"flights": 1}
        self.t.note([craft("A00002", lat=33.64, lon=-84.43)], self.now)
        self.assertIsNone(self.r.command({"hex": "a00001"}, self.now + 60))
        self.assertEqual(self.r.player.speed, 15)
        self.r.step(self.now + 60)
        got = self.r.report(self.look, self.now + 60)
        self.assertEqual((got["picked"], got["replay"]["name"]), ("A00001", "DAL1"))
        self.r.command({"seek": T + 400}, self.now + 60)
        self.assertEqual(self.r.player.hex, "A00001")
        self.assertIsNone(self.r.step(self.now + 60 + 70))
        self.assertFalse(self.r.on)

    def test_quiet_hours_are_skipped(self):
        fly(self.t, T + 9000, 300, every=5)
        self.r.command({"at": T + 890, "speed": 30}, T + 9300)
        self.r.step(T + 9300)
        self.assertEqual(self.r.step(T + 9301), T + 9000)

    def test_what_makes_no_sense_is_refused(self):
        for body in ({}, {"speed": 7}, {"pause": True}, {"seek": 5}, {"hex": "'; drop"}, {"hex": "FFFFFF"}, {"at": "x"}, {"at": float("nan")}):
            self.assertTrue(self.r.command(body, self.now), body)
        self.assertFalse(self.r.on)
        self.t.hours = 0
        self.assertIn("off", self.r.command({"ago": 60}, self.now))
        empty = Tracks()
        self.addCleanup(empty.db.close)
        self.assertTrue(Replay(empty, {"lat": 1, "lon": 1}).command({"ago": 60}, self.now))
        self.assertIsNone(self.r.command({"stop": True}, self.now))


if __name__ == "__main__":
    unittest.main()
