"""The recorder: a loop of 24 hours, only real positions, light on the SD card, and controls like a tape recorder's."""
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

    def test_two_seconds_apart_and_only_when_a_new_position_came(self):
        fly(self.t, seconds=60)
        self.assertLessEqual(len(self.t.between(0, T + 99)), 31)
        t = Tracks()
        self.addCleanup(t.db.close)
        for s in range(25):   # the same old position, again and again
            t.note([craft(placed=s)], T + s)
        self.assertEqual(len(t.between(0, T + 99)), 1)

    def test_no_position_or_no_real_address_is_not_kept(self):
        self.t.note([craft(lat=None), craft("~ABC12")], T)
        self.assertEqual(self.t.between(0, T + 99), [])

    def test_written_about_once_a_minute(self):
        fly(self.t, seconds=600)
        self.assertIn(self.t.db.execute("select count(*) from parts").fetchone()[0], (9, 10, 11))

    def test_the_newest_replaces_the_oldest_after_24_hours(self):
        for hour in range(31):
            fly(self.t, T + hour * 3600, 120)
        now = T + 30 * 3600 + 120
        self.t.flush(now)
        oldest = now - 24 * 3600
        self.assertEqual(self.t.between(0, oldest - 120), [])
        self.assertTrue(self.t.at(T + 7 * 3600 + 60))
        self.assertTrue(self.t.at(now))
        self.assertGreaterEqual(self.t.begins(now), oldest)
        self.assertEqual(self.t.db.execute("select count(*) from parts where last<?", (oldest,)).fetchone()[0], 0)
        self.assertEqual(self.t.db.execute("select count(*) from minutes where at<?", (oldest // 60,)).fetchone()[0], 0)
        self.assertLess(self.t.db.execute("select count(*) from parts").fetchone()[0], 80)   # it does not grow

    def test_a_quiet_sky_and_no_recording_are_different(self):
        for s in range(0, 300, 10):
            self.t.note([craft(), craft("A00002")] if s < 60 else [], T + s)
        for s in range(600, 660, 10):
            self.t.note([], T + s, listening=False)   # the receiver is silent
        for s in range(660, 720, 10):
            self.t.note([craft()], T + s)
        self.assertEqual(self.t.activity(T, T + 720), [2, 0, 0, 0, 0] + [None] * 6 + [1])
        self.assertEqual(self.t.gap(T + 400), (T + 300, T + 660))
        self.assertIsNone(self.t.gap(T + 200))
        self.assertEqual(self.t.activity(T - 120, T), [-1, -1])   # from before the board kept count

    def test_the_count_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            for turn in range(2):
                t = Tracks(Path(d) / "t.sqlite")
                fly(t, T + turn * 600, 119)
                t.flush()
                if turn:
                    self.assertEqual(t.activity(T, T + 720), [1, 1] + [None] * 8 + [1, 1])
                t.db.close()

    def test_an_older_recording_goes_on(self):
        with tempfile.TemporaryDirectory() as d:
            t = Tracks(Path(d) / "t.sqlite")
            fly(t, seconds=300)
            t.flush()
            t.db.execute("drop table minutes")
            t.db.commit()
            t.db.close()
            t = Tracks(Path(d) / "t.sqlite")
            t.note([], T + 600)
            self.assertEqual(t.activity(T, T + 660), [1] * 6 + [-1] * 4 + [0])
            self.assertTrue(t.at(T + 100))
            t.db.close()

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
        self.t, self.look = Tracks(), look.tidy({"clock_hours": "24"})
        self.addCleanup(self.t.db.close)
        fly(self.t, seconds=900, every=5)
        self.now = T + 900
        self.r = Replay(self.t, {"lat": 33.64, "lon": -84.43})

    def press(self, *keys, now=None):
        for k in keys:
            self.assertIsNone(self.r.command({"press": k}, now or self.now), k)
        return self.r.player.speed

    def test_the_clock_runs_stops_and_ends(self):
        p = Player()
        self.assertIsNone(p.step(0))
        p.start(100, 1000, 200, 4)
        self.assertEqual([p.step(1000), p.step(1002)], [100, 108])
        p.paused = True
        self.assertEqual(p.step(1050), 108)
        p.paused = False
        self.assertEqual(p.step(1051), 112)
        self.assertIsNone(p.step(1100))
        self.assertFalse(p.on)

    def test_a_moment_is_shown_as_it_was_with_a_trail(self):
        self.assertIsNone(self.r.command({"at": T + 300}, self.now))
        self.assertEqual(self.r.step(self.now), T + 300)
        got = self.r.report(self.look, self.now)
        t, = got["targets"]
        self.assertAlmostEqual(self.r.plane("A00001")["lat"], 33.73, 4)
        self.assertGreater(len(t["trail"]), 15)
        self.assertEqual((got["unplaced"], t["type"]), (0, "B738"))
        self.assertRegex(got["replay"]["say"], r"^Recorded: \d\d:\d\d:\d\d, normal speed$|^Recorded: .*, \d\d:\d\d:\d\d, normal speed$")

    def test_forward_goes_2_4_8_and_stays(self):
        self.r.command({"at": T + 100}, self.now)
        self.assertEqual([self.press("forward") for _ in range(5)], [2, 4, 8, 8, 8])
        self.r.step(self.now)
        self.assertEqual(self.r.step(self.now + 10), T + 180)

    def test_back_goes_2_4_8_and_stays(self):
        self.r.command({"at": T + 800}, self.now)
        self.assertEqual([self.press("back") for _ in range(4)], [-2, -4, -8, -8])
        self.r.step(self.now)
        self.assertEqual(self.r.step(self.now + 10), T + 720)
        self.assertAlmostEqual(self.r.plane("A00001")["lat"], 33.772, 4)

    def test_the_other_way_starts_at_2(self):
        self.r.command({"at": T + 400}, self.now)
        self.assertEqual([self.press(k) for k in ("forward", "forward", "back", "back", "forward")], [2, 4, -2, -4, 2])

    def test_play_is_normal_speed_from_anywhere_and_pause_holds(self):
        self.r.command({"at": T + 400}, self.now)
        self.press("back", "back")
        self.assertEqual((self.press("play"), self.r.player.paused), (1, False))
        self.press("pause")
        self.assertEqual([self.r.step(self.now + s) for s in (1, 9)], [T + 400] * 2)
        self.r.command({"at": T + 200}, self.now + 9)   # moving while paused stays paused
        self.assertEqual(self.r.step(self.now + 20), T + 200)
        self.assertEqual(self.press("forward", now=self.now + 20), 2)   # from a pause it starts at 2 as well
        self.press("toggle", now=self.now + 20)
        self.assertEqual((self.r.player.speed, self.r.player.paused), (1, False))

    def test_from_live_back_and_pause_begin_a_recording(self):
        for key, speed, paused in (("back", -2, False), ("pause", 1, True)):
            self.press(key)
            self.assertEqual((self.r.on, self.r.player.speed, self.r.player.paused), (True, speed, paused))
            self.press("live")
        for key in ("forward", "play"):
            self.assertIn("live", self.r.command({"press": key}, self.now))
            self.assertFalse(self.r.on)

    def test_one_press_returns_to_live(self):
        self.r.command({"at": T + 100}, self.now)
        self.press("back", "back", "pause", "live")
        self.assertIsNone(self.r.step(self.now))
        self.assertIsNone(self.r.state(self.now)["now"])

    def test_catching_up_with_the_present_is_live(self):
        self.r.command({"at": T + 840}, self.now)
        self.press("forward", "forward", "forward")
        self.r.step(self.now)
        self.assertIsNone(self.r.step(self.now + 9))
        self.assertFalse(self.r.on)

    def test_back_stops_at_the_oldest_moment(self):
        self.r.command({"at": T + 30}, self.now)
        self.press("back", "back", "back")
        self.r.step(self.now)
        self.assertEqual([self.r.step(self.now + s) for s in (10, 20)], [T, T])
        now = self.r.state(self.now + 10)["now"]
        self.assertEqual((now["paused"], now["note"]), (True, "This is the oldest moment kept"))

    def test_it_keeps_recording_while_it_plays(self):
        self.r.command({"at": T + 100}, self.now)
        fly(self.t, self.now + 1, 100)
        self.r.step(self.now + 100)
        self.assertTrue(self.r.on)
        self.assertTrue(self.t.at(self.now + 100))
        self.assertEqual(self.t.activity(self.now, self.now + 60), [1])

    def test_a_gap_is_skipped_both_ways_and_said(self):
        fly(self.t, T + 9000, 300, every=5)
        now = T + 9300
        self.r.command({"at": T + 895}, now)
        self.r.step(now)
        self.assertEqual(self.r.step(now + 70), T + 9000)
        self.assertRegex(self.r.state(now + 70)["now"]["note"], r"^Skipped 2 h 1\d min without a recording$")
        self.press("back", now=now + 70)
        self.assertLess(self.r.step(now + 71), T + 961)
        self.assertGreater(self.r.player.when, T + 890)

    def test_a_quiet_stretch_plays_in_full(self):
        for s in range(900, 3000, 20):
            self.t.note([], T + s)
        self.r.command({"at": T + 1000}, T + 3000)
        self.r.step(T + 3000)
        self.assertEqual(self.r.step(T + 3060), T + 1060)
        self.assertEqual(self.r.planes(), [])

    def test_the_hours(self):
        now = T + 1500 - T % 3600 + 7200
        fly(self.t, now - 600, 600, every=5)
        day = self.r.day(now, self.look)
        self.assertLessEqual(len(day), 25)
        self.assertEqual({b["at"] - a["at"] for a, b in zip(day, day[1:])}, {3600})
        self.assertLessEqual(day[-1]["at"], now)
        self.assertEqual(day[-1]["minutes"][-2], 1)
        self.assertRegex(day[-1]["label"], r"^\d\d:00$")
        self.assertRegex(self.r.day(now)[-1]["label"], r"^\d+ [AP]M$")
        self.assertIn(None, day[-1]["minutes"])
        at = next(h for h in day if h["at"] <= T + 600 < h["at"] + 3600)
        self.assertIsNone(self.r.command({"at": T + 600}, now))   # choosing goes straight there
        self.assertEqual(self.r.step(now), T + 600)
        self.assertIn(1, at["minutes"])

    def test_one_flight_takes_about_a_minute_or_two_and_stays_on_the_scope(self):
        self.r.rules = {"flights": 1}
        self.t.note([craft("A00002", lat=33.64, lon=-84.43)], self.now)
        self.assertIsNone(self.r.command({"hex": "a00001"}, self.now + 60))
        self.assertEqual(self.r.player.speed, 8)
        self.r.step(self.now + 60)
        got = self.r.report(self.look, self.now + 60)
        self.assertEqual((got["picked"], got["replay"]["name"]), ("A00001", "DAL1"))
        self.r.command({"at": T + 400}, self.now + 60)
        self.assertEqual(self.r.player.hex, "A00001")
        self.assertIsNone(self.r.step(self.now + 60 + 700))
        self.assertFalse(self.r.on)

    def test_what_makes_no_sense_is_refused(self):
        for body in ({}, {"press": "eject"}, {"press": 5}, {"hex": "'; drop"}, {"hex": "FFFFFF"}, {"at": "x"}, {"at": float("nan")}, {"at": True}):
            self.assertTrue(self.r.command(body, self.now), body)
        self.assertFalse(self.r.on)
        empty = Tracks()
        self.addCleanup(empty.db.close)
        for body in ({"at": T}, {"press": "back"}, {"press": "pause"}):
            self.assertIn("Nothing is recorded yet", Replay(empty, {"lat": 1, "lon": 1}).command(body, self.now))


if __name__ == "__main__":
    unittest.main()
