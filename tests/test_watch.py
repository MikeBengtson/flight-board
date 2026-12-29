"""The board with only a remote: choosing and opening flights, the recorder's bar, the keys, and details from a recording."""
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from board import look, remote, tape, watch
from board.__main__ import Board, load_config
from board.remote import Cec, Remote

NOWHERE, WEB = "/nonexistent", Path(__file__).parent.parent / "web"


class Base:
    def board(self, minutes=30):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "b.toml"
        path.write_text('[data]\nsource="demo"\n[location]\nlat=33.6367\nlon=-84.4281\n')
        b = Board(load_config(path, NOWHERE, NOWHERE), ":memory:", config_path=path, card=NOWHERE, phone=Path(folder.name) / "admin.json")
        b.details.online = False
        b.cfg["look"].update(unit_turns="off", distance_unit="mi", altitude_unit="ft", speed_unit="kt")
        self.now = time.time()
        for ago in range(minutes * 60, 0, -10):
            b.tracks.note([self.craft(altitude=9000 + ago)], self.now - ago)
        b.step()
        return b

    @staticmethod
    def craft(**more):
        return {"hex": "ABC123", "lat": 33.8, "lon": -84.4, "callsign": "DAL7", "ground": False, "altitude": 9000, "rate": 0, "track": 90, "speed": 300, "speed_kind": "ground", "type": "B712",
                "registration": "N7", "category": "A3", "signal": -10, "messages": 5, "more": {"placed": 0}, **more}


class Keys(unittest.TestCase, Base):
    def press(self, *keys):
        for k in keys:
            self.b.watch.press(k)

    def setUp(self):
        self.b = self.board()
        self.w = self.b.watch

    def bar(self):
        return self.w.bar(time.time())

    def test_arrows_choose_and_ok_opens_and_closes(self):
        order = self.w.flights()
        self.assertGreater(len(order), 2)
        self.press("right")
        self.assertEqual(self.b.shown()["chosen"], order[0])
        self.press("right", "right", "left")
        self.assertEqual(self.b.shown()["chosen"], order[1])
        self.press("ok")
        self.assertEqual((self.b.open["hex"], self.b.tray["hex"]), (order[1], order[1]))
        self.press("right")   # the next flight, still open
        self.assertEqual(self.b.open["hex"], order[2])
        self.press("close")
        self.assertIsNone(self.b.open)
        self.assertEqual(self.b.shown()["chosen"], order[2])
        self.press("close")
        self.assertIsNone(self.b.shown()["chosen"])

    def test_a_choice_goes_away_by_itself(self):
        self.press("right")
        self.assertIsNone(self.w.chosen(time.time() + watch.PICK_S + 1))

    def test_the_bar_comes_and_goes_and_holds_the_way_back(self):
        self.assertIsNone(self.bar())
        self.press("down")
        self.assertEqual(self.bar()["focus"], ("buttons", 1))
        self.press("left", "ok", "ok")   # back, twice
        self.assertEqual((self.b.replay.player.speed, self.bar()["live"]), (-4, False))
        self.press("right", "ok")
        self.assertEqual(self.b.replay.player.speed, 1)
        self.press("close")
        self.assertFalse(self.b.watch.bar(time.time())["focus"])   # still there while a recording plays
        self.press("live")
        self.assertFalse(self.b.replay.on)
        self.assertIsNone(self.w.bar(time.time() + 60))

    def test_every_button_can_be_reached_and_live_is_one(self):
        self.press("back", "down", *["right"] * 9)
        self.assertEqual(self.bar()["focus"], ("buttons", 3))
        self.press("ok")
        self.assertFalse(self.b.replay.on)

    def test_the_minutes_and_the_hours(self):
        self.press("down", "down")
        self.assertEqual(self.bar()["focus"][0], "hours")   # they are drawn above the graph
        self.press("down")
        self.assertEqual(self.bar()["focus"][0], "minutes")
        self.press("left", "left", "left")
        self.assertAlmostEqual(time.time() - self.b.replay.player.when, 180, delta=8)
        self.press("up", "ok")   # the hour that is on show, from its start or from where the recording begins
        at = self.b.replay.player.when
        self.assertAlmostEqual(at, max(self.bar()["hour"], self.b.tracks.begins(time.time())), delta=2)

    def test_an_hour_without_a_recording_says_so(self):
        for at in list(self.b.tracks.minutes):
            if at * 60 < self.now - 900:
                del self.b.tracks.minutes[at]
        self.b.tracks.minutes[int(self.now // 60) - 600] = 0
        self.b.tracks.sure = int(self.now // 60) - 600
        self.press("down", "down", *["left"] * 5, "ok")
        self.assertFalse(self.b.replay.on)
        self.assertEqual(self.bar()["note"], "No recording in that hour")

    def test_media_keys(self):
        self.press("back", "back", "back", "back")
        self.assertEqual(self.b.replay.player.speed, -8)
        self.press("forward")
        self.assertEqual(self.b.replay.player.speed, 2)
        self.press("toggle", "toggle")
        self.assertTrue(self.b.replay.player.paused)
        self.press("play")
        self.assertFalse(self.b.replay.player.paused)
        self.press("nonsense")

    def test_a_key_is_answered_at_once(self):
        self.b.wake.clear(), self.b.redraw.clear()
        self.press("right")
        self.assertTrue(self.b.wake.is_set() and self.b.redraw.is_set())


class Menu(unittest.TestCase, Base):
    """Up from the flights: the view, its range, following, and the last emergency."""

    def setUp(self):
        self.b = self.board()
        self.w = self.b.watch

    def press(self, *keys):
        for k in keys:
            self.w.press(k)
        return self.w.bar(time.time())

    def test_the_view(self):
        self.assertEqual(self.press("up")["menu"][0], "Menu")
        shown = self.press("ok")["menu"]
        self.assertEqual((shown[0], shown[1][shown[2]][0], shown[3]), ("View", "Flight list", 0))
        self.press("right", "right", "ok")
        self.assertEqual((self.b.view_now(time.time()), self.w.menu), ("airspace", None))
        self.assertIsNone(self.w.bar(time.time()))

    def test_an_airport_is_offered_only_if_there_is_one(self):
        self.assertNotIn("airport", dict(self.w.views()))
        self.b.mine = [{"state": "found"}]
        self.assertIn("airport", dict(self.w.views()))

    def test_the_range_belongs_to_the_view(self):
        self.assertIn("no range", self.press("up", "right", "ok")["note"])
        self.b.admin.change({"view": "radar"})
        self.press("close", "up", "right", "ok")
        self.press("right", "right", "ok")
        self.assertEqual(self.b.look["radar_range"], "10")
        self.assertEqual(self.w.menu, "range")   # stays, to try another
        self.press("left", "left", "left", "ok", "close")
        self.assertEqual((self.b.look["radar_range"], self.w.menu), ("auto", "top"))
        self.press("close")
        self.assertIsNone(self.w.menu)

    def test_following(self):
        self.assertIn("Choose a flight", self.press("up", "right", "right", "ok")["note"])
        self.press("close", "right")
        with mock.patch.object(self.b, "ways", return_value=None):
            self.assertIn("Only flights", self.press("up", "right", "right", "ok")["note"])
        with mock.patch.object(self.b, "ways", return_value=("airport", "ATL")), mock.patch.object(self.b, "follow_flight", return_value=None) as follow:
            self.press("ok")
            follow.assert_called_once_with(self.w.hex, "airport", "ATL")
        self.b.follow = mock.Mock(name_="x")
        self.b.follow.name = "DL 7"
        self.assertEqual(self.press("up")["menu"][1][2], ("Stop following", "DL 7"))
        self.press("right", "right", "ok")
        self.assertIsNone(self.b.follow)

    def test_no_following_in_a_recording(self):
        self.press("back", "right", "close", "right", "up", "right", "right")
        self.assertIn("live first", self.press("ok")["note"])

    def test_the_last_emergency(self):
        self.assertIn("No emergency", self.press("up", *["right"] * 3, "ok")["note"])
        for ago in range(400, 300, -5):
            self.b.tracks.note([self.craft(alert=True)], self.now - ago)
        self.press("close", "up", *["right"] * 3, "ok")
        self.assertEqual((self.b.replay.on, self.b.replay.player.hex, self.w.menu), (True, "ABC123", None))

    def test_live_or_recorded_shows_in_the_menu_too(self):
        from board.direct import Painter
        self.press("back")
        bar = self.press("menu")
        self.assertEqual((bar["live"], bool(bar["menu"])), (False, True))
        for size in ((1920, 1080), (1200, 1920), (1024, 768)):
            paint = Painter(size, WEB, look.tidy({"style": "1980s"}), bar=True)
            for level in ("top", "view"):
                self.w.menu = level
                self.assertEqual(tape.panel(paint, self.w.bar(time.time()), "10:42 AM").size, (size[0], paint.foot))

    def test_the_live_board_gets_the_same_choices_when_it_is_paired(self):
        self.assertNotIn("wants", self.b.recorder(False, False))
        w = self.b.recorder(False, True)["wants"]
        self.assertEqual((w["view"], w["ranges"], w["follow"]), ("list", None, None))
        self.b.admin.change({"view": "airspace"})
        self.assertEqual(self.b.recorder(False, True)["wants"]["range_key"], "radar_range")


class Opening(unittest.TestCase, Base):
    def test_details_live_and_recorded(self):
        b = self.board()
        live = b.tell_of(b.state["rows"][0]["hex"], False)
        self.assertFalse(live["past"])
        self.assertIsNone(b.open)   # a page that looks changes nothing on the display
        b.rewind({"at": self.now - 600})
        b.step()
        t = b.tell_of("ABC123", False)
        self.assertEqual((t["past"], t["title"], t["air"], t["follow"], t["lost"]), (True, "DL 7", [], None, None))
        self.assertIn("9,600", " ".join(v for _, v in t["live"]))
        self.assertTrue(b.show_flight("ABC123"))
        b.step()
        self.assertTrue(b.tray["past"])
        b.rewind({"press": "live"})
        b.step()
        self.assertFalse(b.tell_of(b.state["rows"][0]["hex"], False)["past"])
        self.assertIsNone(b.tell_of("../etc", False))

    def test_details_of_an_aircraft_that_is_not_there_at_that_moment(self):
        b = self.board()
        b.rewind({"at": self.now - 600})
        b.step()
        t = b.tell_of("DDDDDD", False)
        self.assertEqual((t["past"], t["lost"]), (True, "Not heard at this moment"))

    def test_recorded_details_use_up_no_lookup(self):
        b = self.board()
        b.rewind({"at": self.now - 600})
        b.step()
        b.admin.saved["aeroapi_key"] = "test"
        with mock.patch.object(b.details, "plan", return_value=(False, None)) as plan:
            b.tell_of("ABC123", True)
        self.assertIsNone(plan.call_args[0][1])   # asked without the key

    def test_looking_needs_no_pairing_but_steering_does(self):
        b = self.board()
        self.assertEqual(b.admin.post("replay", {"press": "back"}, False)[0], 401)
        self.assertFalse(b.replay.on)
        s = b.recorder(True, False)
        self.assertEqual((s["now"], s["paired"]), (None, False))
        self.assertTrue(s["hours"])


class Drawing(unittest.TestCase, Base):
    def test_the_bar_in_every_state_and_shape(self):
        from board.direct import Painter
        b = self.board()
        b.watch.press("down")
        live = b.shown()["bar"]
        b.watch.press("back")
        past = b.shown()["bar"]
        self.assertEqual((live["live"], past["live"], past["how"]), (True, False, "2x back"))
        for style, size in (("classic", (1920, 1080)), ("1990s", (1200, 1920)), ("1970s", (1024, 768))):
            paint = Painter(size, WEB, look.tidy({"style": style}), bar=True)
            made = {tape.panel(paint, {**bar, "focus": focus}, "10:42 AM").tobytes() for bar in (live, past) for focus in (None, ("buttons", 0), ("minutes", None), ("hours", None))}
            self.assertEqual(len(made), 8)   # each of them looks different
            self.assertEqual(tape.panel(paint, live, "10:42 AM").size, (size[0], paint.foot))

    def test_an_emergency_that_is_going_on_comes_first(self):
        from board.direct import taped
        bar = {"bar": {"live": False}}
        self.assertTrue(taped(bar) and taped({**bar, "alert": {"replay": True}}))
        self.assertFalse(taped({**bar, "alert": {"replay": False}}))

    def test_the_chosen_flight_gets_a_frame_that_goes_again(self):
        from board.direct import MAKER, Canvas, Screen
        b = self.board()
        s = {**b.shown(), "status": "ok"}
        screen = Screen(Canvas(960, 540), WEB, MAKER)
        end = time.time() + 20
        while time.time() < end and sum(bool(t) for t in screen.tiles.values()) < len([r for r in s["rows"] if r]):
            screen.update(s, "10:42 AM", "Monday")
            screen.turn(time.time() + .1)
        clean = screen.real.im.copy()
        screen.update({**s, "chosen": s["rows"][0]["hex"]}, "10:42 AM", "Monday")
        self.assertNotEqual(screen.real.im.tobytes(), clean.tobytes())
        self.assertTrue(screen.framed)
        screen.update({**s, "chosen": None}, "10:42 AM", "Monday")
        self.assertIsNone(screen.framed)


class TheRemote(unittest.TestCase):
    def test_which_devices_have_useful_keys(self):
        bits = struct.calcsize("L") * 8
        words = ["0"] * 6
        words[-1 - 103 // bits] = f"{1 << 103 % bits:x}"
        self.assertEqual(remote.codes(" ".join(words)), {103})

    def test_keys_come_through_and_a_pulled_out_remote_is_fine(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "facts/event0/device/capabilities").mkdir(parents=True)
            (Path(d) / "facts/event0/device/capabilities/key").write_text(" ".join(["ffffffffffffffff"] * 12))
            (Path(d) / "dev").mkdir()
            os.mkfifo(Path(d) / "dev/event0")
            got = []
            r = Remote(got.append, Path(d) / "dev", Path(d) / "facts")
            r.find()
            self.assertEqual(len(r.open), 1)
            send = os.open(Path(d) / "dev/event0", os.O_WRONLY)
            for code, value in ((105, 1), (105, 2), (105, 0), (28, 1), (28, 2), (208, 1), (30, 1)):
                os.write(send, remote.EVENT.pack(0, 0, 1, code, value))
            r.listen(1)
            self.assertEqual(got, ["left", "left", "ok", "forward"])
            os.close(send)
            r.listen(1)
            self.assertEqual(r.open, {})

    def test_every_key_does_something(self):
        for name in set(remote.KEYS.values()):
            self.assertTrue(hasattr(watch.Watch, f"on_{name}"), name)

    def test_what_is_said_through_hdmi(self):
        self.assertEqual((Cec.ADDRESSES.size, Cec.MESSAGE.size, Cec.EVENT.size), (92, 56, 80))   # as in linux/cec.h
        self.assertEqual(Cec.ASK(3, 4, 92), 0xC05C6104)
        line = Cec.__new__(Cec)
        line.where = 0x2000
        self.assertEqual(line.reply(bytes([0x0F, 0x86, 0x20, 0x00])), (b"\x82\x20\x00", True))
        self.assertIsNone(line.reply(bytes([0x0F, 0x86, 0x10, 0x00])))   # another socket of the TV
        self.assertIsNone(line.reply(bytes([0x04])))
        self.assertEqual(line.reply(bytes([0x04, 0x8F])), (b"\x90\x00", False))


if __name__ == "__main__":
    unittest.main()
