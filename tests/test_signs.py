"""What comes straight from the radio: the moment of each transmission, its strength, silence, and emergencies."""
import io
import json
import socket
import struct
import threading
import time
import unittest
from pathlib import Path

from board import alarm, look, picker, pulse, tracks

WEB = str(Path(__file__).parent.parent / "web")
T = 1766768400


def message(hexid="A1B2C3", level=128, clear=True, tail=b"\x01\x02\x03\x04\x05\x06\x07"):
    """One message as the receiver software sends it. clear: the address stands in it; if not, it is mixed into the check digits."""
    if clear:
        body = bytes([17 << 3]) + bytes.fromhex(hexid) + tail + b"\0\0\0"
    else:
        body = bytes([4 << 3]) + tail[:3]
        c = 0
        for b in body:
            c = ((c << 8) & 0xFFFFFF) ^ pulse.TABLE[(c >> 16) ^ b]
        body += (c ^ int(hexid, 16)).to_bytes(3, "big")
    head = struct.pack(">6xB", level)
    return b"\x1a" + (b"3" if clear else b"2") + (head + body).replace(b"\x1a", b"\x1a\x1a")


def plane(hexid="A00001", code="1200", messages=1, **more):
    return {"hex": hexid, "messages": messages, "signal": -20, "more": {"squawk": code, "age": 0}, **more}


class Messages(unittest.TestCase):
    def test_who_sent_it_and_how_strongly(self):
        for clear in (True, False):
            (one,), rest = pulse.split(message("A1B2C3", 255, clear))
            self.assertEqual((one, rest), (("A1B2C3", 0), b""))

    def test_a_doubled_mark_belongs_to_the_message(self):
        data = message("1A1A1A", 26) + message("A00002", tail=b"\x1a" * 7)
        self.assertEqual([n for n, _ in pulse.split(data)[0]], ["1A1A1A", "A00002"])

    def test_messages_cut_anywhere_come_out_whole(self):
        data = message("A00001") + message("1A2B1A", 26) + message("A00003", clear=False)
        for cut in range(1, len(data)):
            first, rest = pulse.split(data[:cut])
            second, _ = pulse.split(rest + data[cut:])
            self.assertEqual([n for n, _ in first + second], ["A00001", "1A2B1A", "A00003"], cut)

    def test_a_flood_is_not_read_to_the_end(self):
        self.assertLessEqual(len(pulse.split(message() * 500)[0]), pulse.MOST)

    def test_noise_does_no_harm(self):
        pulse.split(bytes(range(256)) * 9 + b"\x1a")

    def test_it_listens_and_only_known_aircraft_count(self):
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        p, was = pulse.Pulses(lambda: "/run/x"), pulse.PORT
        pulse.PORT = server.getsockname()[1]
        self.addCleanup(setattr, pulse, "PORT", was)
        p.note([plane("A00001")], T)
        p.start()
        there, _ = server.accept()
        self.addCleanup(there.close)
        before = time.time() - 1
        there.sendall(message("A00001") + message("BAD001"))
        self.assertEqual(list(p.wait(before, 5)), ["A00001"])
        self.assertTrue(p.live)

    def test_the_counter_helps_where_that_port_is_closed(self):
        p = pulse.Pulses()
        for i, n in enumerate((5, 5, 6)):
            p.note([plane(messages=n)], T + i)
        self.assertEqual(p.last, {"A00001": T + 2})


class Strength(unittest.TestCase):
    def test_bars(self):
        self.assertEqual([pulse.bars(v) for v in (None, -40, -29, -20, -15, -3)], [None, 1, 2, 3, 4, 5])
        self.assertEqual(pulse.bars(-17.5, 3), 3)   # on the edge it stays as it was
        self.assertEqual(pulse.bars(-15, 3), 4)

    def test_it_fades_with_silence(self):
        s, seen = pulse.Senses(), []
        s.note([plane()], T)
        for later in (0, 1, 8, 15, 30, 50):
            seen.append(s.tell({"hex": "A00001"}, T + later)["quiet"])
        self.assertEqual(seen, sorted(seen))
        self.assertEqual((seen[0], seen[1], seen[-1]), (0, 0, 5))
        self.assertEqual(s.tell({"hex": "A00001"}, T + 50, False), {"hex": "A00001", "bars": None, "quiet": 0})


class Emergencies(unittest.TestCase):
    def setUp(self):
        self.a = alarm.Alarms()

    def test_it_takes_more_than_one_reading(self):
        self.assertEqual(self.a.note([plane(code="7700", messages=1)], T), [])
        self.assertEqual(self.a.note([plane(code="7700", messages=1)], T + 5), [])   # nothing new came in
        p = plane(code="7700", messages=4)
        self.assertEqual(self.a.note([p], T + 6), ["A00001"])
        self.assertIs(p["alert"], True)

    def test_other_codes_are_no_emergency(self):
        for code in ("7600", "7500", "7000", None):
            for i in range(9):
                p = plane(code=code, messages=i)
                self.assertEqual(self.a.note([p], T + i), [])
            self.assertNotIn("alert", p)

    def test_it_ends_after_another_code_or_silence(self):
        for later, code in ((alarm.OVER_S + 2, "1200"), (alarm.GONE_S + 2, None)):
            a = alarm.Alarms()
            for i in range(4):
                a.note([plane(code="7700", messages=i)], T + i)
            self.assertTrue(a.active)
            for i in range(4, later + 5):
                a.note([plane(code=code, messages=i)] if code else [], T + i)
                if i == 10:
                    self.assertTrue(a.active)
            self.assertFalse(a.active)

    def test_practice_is_marked_and_ends(self):
        self.a.drill("A00001", T)
        p = plane()
        self.assertEqual(self.a.note([p], T + 1), [])
        self.assertEqual(p["alert"], "drill")
        p = plane()
        self.a.note([p], T + alarm.DRILL_S + 1)
        self.assertNotIn("alert", p)


class TheRecording(unittest.TestCase):
    def fly(self, hours, before=900, during=60, after=400, alert=True):
        t = tracks.Tracks()
        self.addCleanup(t.db.close)
        t.hours = hours
        for s in range(0, before + during + after, 1):
            on = before <= s < before + during
            t.note([{"hex": "A00001", "lat": 33.7 + s / 1e4, "lon": -84.4, "callsign": "DAL1", "ground": False, "altitude": 9000, "rate": 0, "track": 90, "speed": 300, "speed_kind": "ground", "type": "B738",
                     "registration": "N1", "category": "A3", "signal": -10, "messages": s, "more": {"placed": 0}, **({"alert": alert} if on else {})}], T + s)
        t.flush()
        return t

    def test_it_is_kept_with_replay_on_or_off(self):
        for hours in (24, 0):
            t = self.fly(hours)
            e, = t.emergencies()
            self.assertEqual((e["hex"], round(e["first"] - T), e["name"]), ("A00001", 900, "DAL1"))
            r, now = tracks.Replay(t, {"lat": 33.1, "lon": -83.8}), T + 1400
            self.assertIsNone(r.command({"event": e["first"], "hex": "A00001"}, now), hours)
            self.assertTrue(r.on)
            r.step(now + 1)
            self.assertTrue([p for p in t.at(T + 930) if p["alert"]])
            self.assertFalse([p for p in t.at(T + 700) if p["alert"]])
            self.assertTrue(t.at(T + 500))   # and the way there

    def test_practice_is_never_recorded(self):
        self.assertEqual(self.fly(24, alert="drill").emergencies(), [])

    def test_with_replay_off_nothing_else_stays(self):
        t = self.fly(0, during=0)
        self.assertEqual((t.emergencies(), t.span()), ([], (None, None)))
        self.assertEqual(t.db.execute("select count(*) from events").fetchone()[0], 0)


class TheMarks(unittest.TestCase):
    def test_one_each_and_they_hold_still(self):
        p = picker.Picker({"lat": 33.1, "lon": -83.8}, {"rows": 5})
        rows = [(3, 200), (9, 90), (30, 480), (12, 300)]
        def show(rows, now):
            planes = [{"hex": f"A{i}", "distance": d, "speed": v, "altitude": 9000, "lat": 1, "lon": 1, "ground": False} for i, (d, v) in enumerate(rows)]
            p.known = {q["hex"]: {"plane": q, "seen": now, "first": now} for q in planes}
            return {n: k for k, names in p.extremes(now).items() for n in names}
        p.live = lambda k, now: True
        self.assertEqual(show(rows, T), {"farthest": "A2", "fastest": "A2", "slowest": "A1"})
        rows[3] = (30.1, 482)   # hardly more
        self.assertEqual(show(rows, T + 1)["farthest"], "A2")
        rows[3] = (60, 560)
        self.assertEqual(show(rows, T + 2)["fastest"], "A3")
        self.assertEqual(show(rows[:2], T + 3), {})


class TheBoard(unittest.TestCase):
    from tests.test_airport import Following as _F
    board = _F.board
    del _F

    def flying(self, hexid="A00001", code="7700", n=0, **more):
        from tests.test_airport import craft
        return craft(33.2, -83.7, feet=9000, **{"hex": hexid, "signal": -20, "messages": 10 + n, "more": {"squawk": code, "age": 0, "placed": 0}, **more})

    def run_for(self, b, seconds, planes, start):
        from unittest import mock
        for i in range(seconds):
            self.own = b.feed.heard = planes(i)
            with mock.patch("time.time", lambda i=i: start + i):
                b.step()
        return start + seconds

    def test_an_emergency_takes_over_the_display_once(self):
        b, now = self.board(), time.time()
        now = self.run_for(b, 6, lambda i: [self.flying(n=i), self.flying("A00002", "1200", n=i)], now)
        s = b.state
        self.assertEqual((s["view"], b.tray["hex"], s["alert"]["title"], s["alert"]["drill"]), ("airspace", "A00001", "Emergency", False))
        self.assertIn("squawk 7700", s["alert"]["what"])
        self.assertEqual([t["hex"] for t in s["radar"]["targets"] if t.get("alert")], ["A00001"])
        self.assertEqual(b.admin.get("remote")["follow"]["to"], "alert")
        self.assertEqual(len(b.tracks.emergencies()), 1)
        b.follow_flight(None, None)   # somebody wants something else: it is not forced on them again, but the alert stays
        now = self.run_for(b, 5, lambda i: [self.flying(n=20 + i)], now)
        self.assertIsNone(b.follow)
        self.assertEqual((b.state["view"], b.state["alert"]["hex"], next(p for p in b.state["rows"] if p["hex"] == "A00001")["alert"]), ("list", "A00001", True))
        now = self.run_for(b, alarm.OVER_S + 4, lambda i: [self.flying(code="1200", n=40 + i)], now)
        self.assertIsNone(b.state["alert"])

    def test_the_earlier_flight_is_followed_again_afterwards(self):
        from board.follow import Follow
        b, now = self.board(), time.time()
        self.own = []
        b.step()
        b.follow = was = Follow("A00009", "DL 9", "here", b.mine[0], now)
        now = self.run_for(b, 5, lambda i: [self.flying(n=i)], now)
        self.assertEqual(b.follow.hex, "A00001")
        self.assertIs(b.before, was)

    def test_practice(self):
        b, now = self.board(), time.time()
        self.assertIsNotNone(b.drill(now))
        now = self.run_for(b, 2, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertIsNone(b.drill(now))
        now = self.run_for(b, 3, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertTrue(b.state["alert"]["drill"])
        self.assertIn("not a real emergency", b.state["alert"]["what"])
        self.assertEqual((b.state["view"], b.tracks.emergencies()), ("airspace", []))
        self.run_for(b, 62, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertEqual((b.state["alert"], b.follow, b.state["view"]), (None, None, "list"))

    def test_practice_can_be_ended_and_a_real_emergency_cannot(self):
        b, now = self.board(), time.time()
        now = self.run_for(b, 2, lambda i: [self.flying(code="1200", n=i)], now)
        b.drill(now)
        now = self.run_for(b, 3, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertTrue(b.state["alert"]["drill"])
        self.assertIsNone(b.drill(now, end=True))
        now = self.run_for(b, 2, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertEqual((b.alarms.practice, b.state["alert"], b.follow, b.open, b.state["view"]), (None, None, None, None, "list"))
        now = self.run_for(b, 6, lambda i: [self.flying(n=i)], now)
        b.drill(now, end=True)
        now = self.run_for(b, 2, lambda i: [self.flying(n=i + 9)], now)
        self.assertFalse(b.state["alert"]["drill"])

    def test_a_flight_on_its_way_home_is_marked(self):
        b, now = self.board(), time.time()
        place = lambda c: {"code": c, "city": c, "lat": 33.6, "lon": -84.4, "country": "us"}
        self.own = []
        b.step()
        for a, z, marks in (("DEN", "ATL", ("ATL", None)), ("ATL", "SEA", (None, "ATL")), ("DEN", "SEA", (None, None))):
            self.assertEqual(b.homeward({"origin": place(a), "destination": place(z)}), marks)
        b.cfg["look"]["homebound"] = "off"
        self.assertEqual(b.homeward({"origin": place("DEN"), "destination": place("ATL")}), (None, None))

    def test_a_flight_out_of_my_airport_can_be_followed_while_it_is_heard(self):
        b, now = self.board(), time.time()
        now = self.run_for(b, 3, lambda i: [self.flying(code="1200", n=i)], now)
        place = lambda c: {"code": c}
        self.assertEqual(b.ways({"hex": "A00001", "route": {"origin": place("ATL"), "destination": place("SEA")}})["away"], "ATL")
        self.assertIsNone(b.ways({"hex": "A00001", "route": {"origin": place("ATL"), "destination": place("ATL")}})["away"])
        self.assertIsNone(b.follow_flight("A00001", "away", "ATL"))
        now = self.run_for(b, 3, lambda i: [self.flying(code="1200", n=i)], now)
        self.assertEqual((b.state["view"], b.follow.says()), ("airspace", "Following DL 1, out of ATL"))
        self.run_for(b, 125, lambda i: [], now)
        self.assertIsNone(b.follow)
        self.assertEqual(b.follow_flight("A00001", "away", "ATL"), "Nobody hears that flight right now.")

    def test_flights_over_the_airport_say_whether_they_can_be_followed(self):
        from board.follow import comes_by
        far = {"lat": 33.6, "lon": -84.4, "ground": False, "track": 45, "speed": 300}
        self.assertTrue(comes_by(far, 34.1, -83.8))
        self.assertFalse(comes_by({**far, "track": 225}, 34.1, -83.8))
        self.assertFalse(comes_by({**far, "ground": True}, 34.1, -83.8))
        self.assertFalse(comes_by({**far, "track": None}, 34.1, -83.8))


@unittest.skipUnless(__import__("importlib.util").util.find_spec("PIL"), "needs Pillow")
class Drawing(unittest.TestCase):
    def test_every_style_has_every_sign_and_it_changes_with_a_transmission(self):
        from board import signs
        from board.poster import Style
        for st in look.CHOICES["style"][1]:
            for mode in look.CHOICES["mode"][1]:
                s = None if st == "classic" else Style(look.tidy({"style": st, "mode": mode}), False)
                rest, beat, more = signs.drawn(s, 3, False, 40), signs.drawn(s, 3, True, 40), signs.drawn(s, 4, False, 40)
                self.assertEqual(rest.size, (64, 40))
                self.assertEqual(rest.size, beat.size)
                self.assertEqual(len({im.tobytes() for im in (rest, beat, more)}), 3, (st, mode))

    def test_the_gauge_has_one_shape_everywhere_and_the_colors_of_each_style(self):
        from board import signs
        from board.poster import Style
        colors = set()
        for st in signs.SCOPE:
            for mode in look.CHOICES["mode"][1]:
                for palette in "123":
                    for night in (False, True):
                        s = Style(look.tidy({"style": st, "mode": mode, "palette": palette}), night)
                        im = signs.drawn(s, 5, False, 40)
                        self.assertEqual(im.getchannel("A").tobytes(), signs.drawn(None, 5, False, 40).getchannel("A").tobytes())
                        colors.add((st, im.getpixel((55, 25))[:3]))
                        self.assertGreater(sum(abs(a - b) for a, b in zip(im.getpixel((55, 25))[:3], s.paper)), 90, (st, mode, palette, night))
        self.assertGreater(len(colors), 20)

    def test_an_airline_has_its_fin_or_its_code(self):
        from board import fins
        from board.pen import load
        self.assertEqual([fins.line(n, k) for n, k in (("DAL12", "commercial"), ("DAL12", None), ("N172DM", "private"), ("RCH223", "military"), ("EJA44", "commercial"), ("ZZZ1", None), ("ZZZ1", "commercial"))],
                         ["DAL", "DAL", None, None, None, None, "ZZZ"])
        self.assertIsNone(fins.fin("SKW", 30))
        for code in (*fins.painted(), "SKW", "ZZZ"):
            for back in ((10, 12, 20), (200, 200, 205)):
                im = fins.mark(code, 30, (240, 240, 240), back, load)
                self.assertEqual(im.height, 30)
                self.assertTrue(10 <= im.width <= 38, (code, im.size))
                self.assertTrue(im.getchannel("A").getbbox())

    def test_a_page_gets_signs_but_nothing_else(self):
        from board import signs
        worn = look.tidy({"style": "1980s", "mode": "casual"})
        for kind in signs.KINDS:
            address = signs.named(kind, worn, True, 3, True)
            ask = dict(pair.split("=") for pair in address.split("?")[1].split("&"))
            self.assertEqual(signs.png(ask)[:4], b"\x89PNG")
        for wrong in ({"kind": "secrets"}, {"h": "9999"}, {"h": "x"}, {"level": "9"}, {"style": "../x"}, {"color": "12"}, {"color": "zzzzzz"}):
            self.assertIsNone(signs.png({"kind": "bars", **wrong}), wrong)
        self.assertIsNone(signs.png({}))

    def test_every_view_flashes_the_gauge_where_it_stands(self):
        from board import demo, scope, signs
        from PIL import Image, ImageChops
        for view in ("radar", "airspace"):
            for labels in ("full", "off"):
                worn = look.tidy({"radar_style": "2010s", "airspace_style": "2010s", "radar_labels": labels, "radar_sweep": "off"})
                state = demo.radar().report(worn, 6, time.time())
                for t in state["targets"]:
                    t.update(bars=4, quiet=0, alert=None, homebound=None, outbound=None)
                live = scope.Live(view, 960, 540, worn)
                live.take(state, 100)
                name = next(iter(live.parts["spots"]))
                x, y, h, level, color, back = live.parts["spots"][name][4]
                self.assertEqual(level, 4)
                live.flash([name], 100)
                (_, _, lit), = live.sparks(100.05)
                (_, _, rest), = live.sparks(100.05 + signs.BRIGHT_S)
                self.assertTrue(ImageChops.difference(lit, rest).getbbox(), (view, labels))
                self.assertEqual(live.sparks(101), [])
                address = signs.named("lamp", {**worn, "style": "2010s"}, False, level, True, h, color, back)
                art = signs.png(dict(p.split("=") for p in address.split("?")[1].split("&")))
                self.assertEqual(Image.open(io.BytesIO(art)).size, signs.bars(0, h)[0].size)

    def screen(self, **more):
        from board import direct, demo
        s = direct.Screen(direct.Canvas(960, 600), WEB)
        rows = [{**p, "bars": 3, "quiet": 0, "homebound": None, "alert": None} for p in demo.samples()[:3]]
        state = {"rows": rows, "soon": [], "look": look.tidy({"style": "2020s", "mode": "elegant", **more}), "night": False, "view": "list", "status": "ok", "source": "receiver", "extra": 0, "page": 1, "pages": 1,
                 "order": "newest", "panel": {"tracking": 3, "new_types": 0, "latest_type": None, "codes": None}, "alert": None}
        s.update(state, "10:42", "Sunday")
        return s, state, rows

    def test_only_the_flight_that_was_heard_blinks_and_comes_to_rest(self):
        for more in ({}, {"mode": "casual"}, {"style": "classic"}):
            s, state, rows = self.screen(**more)
            self.assertEqual(len(s.marks), 3)
            before = s.real.im.copy()
            s.listen = lambda then: {rows[1]["hex"]: time.time()}
            s.blink()
            from PIL import ImageChops
            box, changed = s.tiles[rows[1]["hex"]][0], ImageChops.difference(before, s.real.im).getbbox()
            self.assertTrue(changed and box[0] <= changed[0] and box[1] <= changed[1] and changed[2] <= box[2] + box[0] and changed[3] <= box[3] + box[1], (more, box, changed))
            s.listen = lambda then: {}
            s.blink()
            self.assertIsNone(ImageChops.difference(before, s.real.im).getbbox(), more)

    def test_an_emergency_is_red_and_flashes_slowly(self):
        s, state, rows = self.screen()
        rows[0]["alert"] = True
        alert = {"hex": rows[0]["hex"], "name": "DL 1", "title": "Emergency", "what": "Reports an emergency, squawk 7700", "note": "", "drill": False, "replay": False}
        s.update({**state, "alert": alert}, "10:42", "Sunday")
        s.listen, seen = (lambda then: {}), []
        end = time.time() + 2.2
        while time.time() < end:
            s.blink()
            seen.append(s.real.im.getpixel((500, 598)))
            time.sleep(.05)
        turns = sum(a != b for a, b in zip(seen, seen[1:]))
        self.assertTrue(2 <= turns <= 5, turns)   # each flash is on and off: far below three a second
        self.assertTrue(all(r > 2 * g for r, g, _ in seen))


if __name__ == "__main__":
    unittest.main()
