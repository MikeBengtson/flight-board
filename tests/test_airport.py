"""The airport view and following a flight. Nothing here asks the network."""
import json
import unittest
from pathlib import Path
from unittest import mock

from board import airfield, demo, look
from board.follow import GONE_S, LANDED_S, NOBODY_S, QUIET_S, Follow

ATL = {"code": "ATL", "icao": "KATL", "iata": "ATL", "name": "Hartsfield Jackson Atlanta", "city": "Atlanta", "lat": 33.6367, "lon": -84.4281, "feet": 1026, "state": "found"}
way = lambda ref, a, b, **more: {"tags": {"aeroway": "runway", "ref": ref, **more}, "geometry": [{"lat": a[0], "lon": a[1]}, {"lat": b[0], "lon": b[1]}]}
MAP = airfield.shrink({"elements": [
    way("08L/26R", (33.6496, -84.4387), (33.6496, -84.4095), width="45.72"),
    way("10/28", (33.6203, -84.4479), (33.6203, -84.4300), width="150 ft"), way("10/28", (33.6203, -84.4300), (33.6203, -84.4183)),
    way("H1", (33.63, -84.43), (33.631, -84.43)),
    {"tags": {"aeroway": "taxiway"}, "geometry": [{"lat": 33.64, "lon": -84.43}, {"lat": 33.641, "lon": -84.43}]}]})


def craft(lat, lon, feet=2000, rate=-700, track=270, speed=140, ground=False, **more):
    return {"hex": "A00001", "lat": lat, "lon": lon, "callsign": "DAL1", "registration": "N1", "type": "B738", "ground": ground, "altitude": feet, "rate": rate, "track": track, "speed": speed,
            "category": None, "speed_kind": "ground", "signal": None, "messages": None, "more": {}, **more}


class TheAirport(unittest.TestCase):
    def doing(self, *args, **more):
        return airfield.doing(craft(*args, **more), ATL, airfield.directions(MAP["runways"]))

    def test_the_map_joins_pieces_and_leaves_out_helipads(self):
        self.assertEqual([r["names"] for r in MAP["runways"]], [["08L", "26R"], ["10", "28"]])
        self.assertEqual(MAP["runways"][1]["ends"], [[33.6203, -84.4479], [33.6203, -84.4183]])
        self.assertEqual([round(r["feet"]) for r in MAP["runways"]], [150, 150])
        turned = airfield.settle({"names": ["08L", "26R"], "ends": [[33.6, -84.3], [33.6, -84.4]]})
        self.assertEqual(turned["ends"][0], [33.6, -84.4])   # drawn the other way around, the numbers still fit

    def test_what_an_aircraft_is_doing(self):
        self.assertEqual(self.doing(33.6496, -84.33), ("Final", "in", "26R"))
        self.assertEqual(self.doing(33.6203, -84.33), ("Final", "in", "28"))
        self.assertEqual(self.doing(33.6496, -84.49, track=90), ("Final", "in", "08L"))
        self.assertEqual(self.doing(33.6496, -84.46, feet=2500, rate=2000), ("Climbing out", "out", "26R"))
        self.assertEqual(self.doing(33.75, -84.43, feet=5000, track=180), ("Approaching", "in", None))
        self.assertEqual(self.doing(33.75, -84.43, feet=35000, rate=0, track=180), (None, None, None))      # passes over
        self.assertEqual(self.doing(33.64, -84.43, speed=12, ground=True)[0], "Taxiing")
        self.assertEqual(self.doing(33.6496, -84.43, speed=120, ground=True), ("On runway", "ground", "26R"))
        self.assertEqual(self.doing(33.94, -84.43, feet=1700, track=180), (None, None, None))      # so low so far out, it lands somewhere else

    def test_runways_come_from_traffic_and_else_from_the_wind(self):
        runs = airfield.directions(MAP["runways"])
        self.assertEqual(airfield.in_use(runs, [(0, "in", "26R"), (5, "in", "28"), (6, "out", "26R")], None, 100), {"landing": ["26R", "28"], "leaving": ["26R"], "by": "traffic"})
        self.assertEqual(airfield.in_use(runs, [(0, "in", "26R")], {"from": 90, "knots": 8}, 9000)["landing"], ["08L", "10"])
        self.assertEqual(airfield.in_use(runs, [], {"from": 90, "knots": 1}, 0)["by"], None)      # nothing to go by, so nothing is said

    def test_weather_and_delays(self):
        w = airfield.weather({"rawOb": "METAR KATL", "wdir": 120, "wspd": 10, "visib": "10+", "temp": 4, "fltCat": "VFR", "clouds": [{"cover": "FEW", "base": 700}, {"cover": "OVC", "base": 5500}], "wxString": "-RA"})
        said = airfield.words(w, look.tidy({}))
        self.assertEqual((said["wind"], said["ceiling"], said["visibility"], w["sky"]), ("120\u00b0 at 10 kt", "5,500 ft", "10+ mi", "rain"))
        self.assertEqual(airfield.across(90, w), (9, 5))
        self.assertIsNone(airfield.weather({}))
        self.assertIsNotNone(airfield.words(airfield.weather({"rawOb": "METAR KATL"}), look.tidy({})))      # a report may leave everything out
        text = """<A><Program><ARPT>ATL</ARPT><Reason>THUNDERSTORMS</Reason><End_Time>3:00 pm EST</End_Time></Program><Ground_Delay><ARPT>SFO</ARPT><Avg>1 hour</Avg></Ground_Delay>
            <Delay><ARPT>ATL</ARPT><Reason>WX</Reason><Arrival_Departure Type="Departure"><Min>16 minutes</Min><Max>30 minutes</Max></Arrival_Departure></Delay></A>"""
        self.assertEqual(airfield.delays(text, "ATL"), ["Ground stop until 3:00 pm EST, thunderstorms", "Departures delayed 16 minutes to 30 minutes, weather"])
        self.assertEqual((airfield.reason("TM Initiatives:MIT:VOL"), airfield.reason("WX:Wind")), ("heavy traffic", "weather, wind"))
        shut = "<A><Airport><ARPT>LAX</ARPT><Reason>!LAX 05/277 LAX AD AP CLSD{}</Reason></Airport></A>"
        self.assertEqual((airfield.delays(shut.format(" TO NON SKED TRANSIENT GA ACFT"), "LAX"), airfield.delays(shut.format(" 2612271200"), "LAX")), ([], ["Airport closed"]))   # closed to some is not closed

    def field(self, planes, own=(), route=None):
        lookup = mock.Mock()
        lookup.want.return_value = True, MAP
        f = airfield.Airfield(lookup, online=False)
        f.choose(ATL)
        f.planes, f.source, f.at = {p["hex"]: p for p in planes}, "adsb.lol", 100
        describe = lambda p: {**p, "route": route, "flight": "DL 1", "kind": "commercial", "picture": None, "airline": "Delta"}
        return f, f.report(ATL, list(own), look.tidy({}), 101, describe, 10)

    def test_the_radio_comes_first_and_old_positions_go(self):
        f, out = self.field([craft(33.6496, -84.33), craft(33.7, -84.3, hex="A00002")], [craft(33.6496, -84.34)])
        self.assertEqual({t["hex"]: t["heard"] for t in out["targets"]}, {"A00001": True, "A00002": False})
        self.assertAlmostEqual(next(t for t in out["targets"] if t["heard"])["distance"], 5.1, delta=.3)
        gone = f.report(ATL, [], look.tidy({}), 100 + airfield.OLD_S + 1, dict, 10)
        self.assertEqual((gone["targets"], gone["source"]), ([], None))

    def test_flights_between_other_airports_are_not_listed(self):
        end = lambda code: {"code": code, "city": code, "flag": None}
        inbound, other = {"origin": end("BOS"), "destination": end("ATL")}, {"origin": end("BOS"), "destination": end("MIA")}
        self.assertEqual(self.field([craft(33.6496, -84.33)], route=inbound)[1]["arrivals"][0]["place"]["code"], "BOS")
        self.assertEqual(self.field([craft(33.75, -84.43, feet=9500, track=180)], route=other)[1]["arrivals"], [])
        self.assertEqual(self.field([craft(33.9, -84.43, feet=5000, track=180)])[1]["arrivals"], [])      # far out with no route: it could be going anywhere

    def test_it_draws_in_every_look(self):
        try:
            from board import direct
        except ImportError:
            self.skipTest("Pillow is not installed")
        report = json.loads(json.dumps(self.field([craft(33.6496, -84.33), craft(33.64, -84.43, hex="A2", ground=True, track=None, speed=None, altitude=None, rate=None)])[1]))
        for mode, night, size, reach in (("elegant", False, (640, 400), 10), ("casual", True, (400, 640), 2), ("casual", False, (300, 640), 5), ("dense", True, (640, 400), 40)):
            canvas, wear = direct.Canvas(*size), look.tidy({"mode": mode, "style": "1960s", "view": "airport", "radar_map": "off"})
            direct.Screen(canvas, Path("web")).update({"rows": [], "extra": 0, "status": "no_data", "source": "receiver", "look": wear, "night": night, "view": "airport", "field": {**report, "range": reach, "night": night}}, "10:00 AM", "Sunday")
            self.assertGreater(len(canvas.im.getcolors(1 << 20)), 50)
        for airport in (None, ("ATL", "looking"), ("QQQ", "unknown")):
            direct.Screen(direct.Canvas(320, 200), Path("web")).update({"rows": [], "extra": 0, "status": "ok", "source": "receiver", "look": wear, "night": False, "view": "airport", "field": None, "airport": airport}, "10:00 AM", "Sunday")


class Following(unittest.TestCase):
    near, far = craft(33.65, -84.40), craft(33.1, -83.9, feet=9000)

    def test_from_the_airport_to_my_sky_only_once_the_radio_hears_it(self):
        f = Follow("A00001", "DAL1", "here", ATL, 0)
        self.assertFalse(f.step(None, self.near, 10, 1))
        self.assertEqual(f.view, "airport")
        self.assertIn("Waiting to hear it by radio", f.says())
        f.step(None, None, 10, 5)
        self.assertIn("out of sight", f.says())      # nobody knows where it is, and the board says so
        self.assertTrue(f.step(self.far, None, 10, 60))
        self.assertEqual((f.view, f.over), ("airspace", False))
        f.step(None, self.far, 10, 60 + GONE_S + 1)
        self.assertTrue(f.over)

    def test_from_my_sky_to_the_airport(self):
        f = Follow("A00001", "DAL1", "airport", ATL, 0)
        f.step(self.far, None, 10, 1)
        self.assertEqual(f.view, "airspace")
        self.assertTrue(f.step(None, self.far, 10, 2 + QUIET_S))      # the radio lost it
        self.assertEqual(f.view, "airport")
        self.assertTrue(f.step(self.far, None, 10, 40))      # and has it again, still far out
        self.assertTrue(f.step(self.near, None, 10, 50))
        self.assertEqual(f.view, "airport")
        f.step(None, craft(33.64, -84.43, ground=True), 10, 60)
        self.assertEqual(f.says(), "DAL1 has landed at ATL")
        f.step(None, craft(33.64, -84.43, ground=True), 10, 61 + LANDED_S)
        self.assertTrue(f.over)

    def test_it_gives_up(self):
        for to, seconds in NOBODY_S.items():
            f = Follow("A00001", "DAL1", to, ATL, 0)
            f.step(None, None, 10, seconds + 1)
            self.assertTrue(f.over)

    def board(self):
        import tempfile
        from board.__main__ import Board, load_config
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = load_config("/nonexistent", "/nonexistent", "/nonexistent")
        cfg["location"], cfg["data"]["source"], cfg["airports"] = {"lat": 33.1, "lon": -83.8}, "receiver", {"watch": "ATL"}
        b = Board(cfg, ":memory:", folder, card=folder / "none", phone=folder / "admin.json")
        b.lookup.online = b.details.online = b.field.online = False
        b.lookup.cache.put("airport:ATL", {k: v for k, v in ATL.items() if k not in ("code", "state")}, 999)
        b.lookup.cache.put("airfield:ATL", MAP, 999)
        b.feed.fetch = lambda: ("receiver", self.own)
        self.own = []
        return b

    def test_the_display_follows(self):
        import time
        b = self.board()
        b.cfg["look"]["view"] = "airport"
        b.step()
        self.assertEqual(b.follow_flight("A00001", "here"), "Nobody hears that flight right now.")
        b.field.planes, b.field.source, b.field.at = {"A00001": dict(self.near)}, "adsb.lol", time.time()
        b.step()
        self.assertEqual(len(b.state["field"]["arrivals"]), 1)
        sheet = b.show_flight("A00001")
        self.assertIn("adsb.lol", sheet["web"])
        self.assertTrue(sheet["follow"]["here"])
        self.assertIsNone(b.follow_flight("A00001", "here"))
        b.step()
        self.assertEqual((b.state["view"], b.state["rows"][0]), ("airport", None))      # its online position stays out of the other views
        self.own = b.feed.heard = [dict(self.far)]
        b.step(), b.step()
        self.assertEqual((b.state["view"], b.tray["hex"], b.tray["web"]), ("airspace", "A00001", None))
        self.assertEqual(b.admin.get("remote")["follow"]["say"], "Following DL 1")
        b.follow_flight(None, None)
        b.step()
        self.assertEqual(b.state["view"], "airport")

    def test_online_positions_never_reach_the_logbook_or_radar(self):
        import time
        b = self.board()
        b.cfg["look"]["view"] = "airport"
        b.step()
        b.field.planes, b.field.source, b.field.at = {"A00001": dict(self.near)}, "adsb.lol", time.time()
        b.step()
        b.logbook.flush()
        self.assertEqual((b.logbook.stats()["aircraft"], b.state["radar"]["targets"]), (0, []))


class Replaying(unittest.TestCase):
    board = Following.board

    def test_a_replay_on_the_display(self):
        import time
        b, now = self.board(), time.time()
        for ago in range(300, -1, -5):
            b.tracks.note([craft(33.1, -83.9 + ago / 3000, feet=9000)], now - ago)
        sheet = b.admin.post("replay", {"ago": 200, "speed": 5}, True)
        self.assertEqual((sheet[0], sheet[1]["replay"]["now"]["speed"]), (200, 5))
        b.step()
        self.assertEqual((b.state["view"], len(b.state["radar"]["targets"])), ("airspace", 1))      # from the list it switches to the 3D airspace
        self.assertIn("Replay", b.state["radar"]["replay"]["say"])
        b.admin.post("replay", {"stop": True}, True)
        b.step()
        self.assertEqual((b.state["view"], b.state["radar"]["targets"]), ("list", []))
        self.assertIsNone(b.admin.post("replay", {"hex": "A00001"}, True)[1].get("problem"))
        b.step()
        self.assertEqual((b.tray["hex"], b.tray["past"], b.tray["replay"]), ("A00001", True, True))
        self.assertIsNone(b.admin.change({"view": "stats"}))
        b.step()
        self.assertEqual((b.state["view"], b.replay.on), ("stats", False))

    def test_only_the_boards_own_radio_is_kept(self):
        b = self.board()
        b.feed.fetch = lambda: ("adsb.lol", [craft(33.1, -83.9)])
        b.step()
        b.source = "receiver"
        self.assertEqual(b.tracks.span(), (None, None))

    def test_the_setting(self):
        from board.__main__ import check_setting
        self.assertEqual(check_setting("replay_hours", "48"), (48, None))
        self.assertIn("one of", check_setting("replay_hours", "7")[1])
        b = self.board()
        self.assertIsNone(b.admin.change({"replay_hours": "0"}))
        self.assertEqual((b.tracks.hours, b.admin.settings()["replay_hours"]), (0, "0"))

    def test_the_phone_can_ask_for_everything(self):
        b = self.board()
        b.cfg["look"]["view"] = "airport"
        b.step()
        r = b.admin.get("remote")
        self.assertEqual((r["my_airports"][0]["code"], r["follow"], r["replay"]["now"], r["field"]["code"]), ("ATL", None, None, "ATL"))
        self.assertEqual(b.admin.post("follow", {"hex": "A00001", "to": "here"}, True)[0], 409)
        json.dumps(r)


if __name__ == "__main__":
    unittest.main()
