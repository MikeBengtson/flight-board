import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from board import airfield, demo, detail, flyover, look, tracks
from board.logbook import Logbook

ATL = {"code": "ATL", "iata": "ATL", "icao": "KATL", "name": "Atlanta", "city": "Atlanta", "lat": 33.6367, "lon": -84.4281, "feet": 1026}
END = lambda code, city, country="us", **more: {"code": code, "city": city, "country": country, **more}
FROM = END("ATL", "Atlanta", lat=ATL["lat"], lon=ATL["lon"], feet=1026)


def plane(number, flight, to, north=.2, high=9000, **more):
    """An invented departure, first heard this many degrees north of the airport."""
    return {"hex": f"DE{number:04X}", "flight": flight, "registration": f"N{number}DM", "type": "A321", "lat": ATL["lat"] + north, "lon": ATL["lon"], "altitude": high, "rate": 1800, "distance": 5,
            "route": to and {"origin": FROM, "destination": to}, **more}


class Flyovers(unittest.TestCase):
    NOW = 1_800_000_000

    def setUp(self):
        self.book = Logbook(":memory:")
        self.fly = flyover.Flyovers(self.book, tracks.Tracks())

    def heard(self, *planes, ago=86400):
        for i in range(4):
            self.book.see(list(planes), self.NOW - ago + i)
        self.book.saved = 0
        self.book.flush(0)

    def expect(self, flight, to):
        self.fly.at = 0
        self.fly.count(ATL, self.NOW)
        return self.fly.expect(flight, to)

    def test_the_same_flight_comes_before_the_same_city(self):
        sea, den = END("SEA", "Seattle"), END("DEN", "Denver")
        self.heard(plane(1, "DL 931", sea), plane(2, "DL 418", den, .4))
        self.heard(plane(3, "DL 931", sea), ago=7200)
        self.assertEqual(self.expect("DL 931", sea), {"by": "flight", "times": 2, "minutes": 4})
        self.assertEqual(self.expect("UA 5", den), {"by": "city", "times": 1, "minutes": 7})
        self.assertIsNone(self.expect("UA 6", END("MIA", "Miami")))
        self.assertIsNone(self.expect("UA 7", None))

    def test_two_airports_of_a_city_are_one_and_two_cities_of_a_name_are_not(self):
        self.heard(plane(1, "WN 1", END("MDW", "Chicago")), plane(2, "BA 2", END("BHX", "Birmingham", "gb")))
        self.assertEqual(self.expect("UA 9", END("ORD", "Chicago"))["by"], "city")
        self.assertIsNone(self.expect("DL 9", END("BHM", "Birmingham")))

    def test_a_number_that_goes_elsewhere_now_is_not_the_same_flight(self):
        self.heard(plane(1, "DL 931", END("SEA", "Seattle")))
        self.assertIsNone(self.expect("DL 931", END("MIA", "Miami")))
        self.assertEqual(self.expect("DL 931", None)["by"], "flight")   # no route is known: the number is all there is

    def test_flights_from_elsewhere_and_long_ago_do_not_count(self):
        sea = END("SEA", "Seattle")
        p = plane(1, "AS 1", sea)
        p["route"] = {"origin": END("MCO", "Orlando", lat=28.43, lon=-81.31), "destination": sea}
        self.heard(p)
        self.heard(plane(2, "DL 2", sea), ago=40 * 86400)
        self.assertIsNone(self.expect("DL 2", sea))

    def test_minutes_fall_back_and_may_be_missing(self):
        sea, den = END("SEA", "Seattle"), END("DEN", "Denver")
        self.heard(plane(1, "DL 931", sea, high=None))
        self.assertEqual(self.expect("DL 931", sea)["minutes"], None)
        self.heard(plane(2, "DL 418", den))
        self.assertEqual(self.expect("DL 931", sea)["minutes"], 4)   # what is usual at this airport

    def test_the_time_since_takeoff(self):
        spot = lambda north, high, rate=1500: flyover.flown((ATL["lat"] + north, ATL["lon"], high, rate), ATL)
        self.assertAlmostEqual(spot(.3, 5000), 300, delta=3)     # 18 nautical miles away
        self.assertAlmostEqual(spot(.02, 9026), 240, delta=3)    # close, but high already
        self.assertIsNone(spot(3, 30000))
        self.assertIsNone(spot(.3, 5000, -900))                  # that one is coming down

    def test_only_the_first_position_counts_and_a_restart_keeps_it(self):
        with tempfile.TemporaryDirectory() as d:
            sea, path = END("SEA", "Seattle"), Path(d) / "a.sqlite"
            book = Logbook(path)
            for i, north in enumerate((.2, .3, .4, .5)):   # the route becomes known a little later
                book.see([plane(1, "DL 931", sea if i else None, north)], self.NOW + i)
            book.saved = 0
            book.flush(0)
            first = book.departures({"ATL"}, "Atlanta", 0)[0]["wait"]
            self.assertAlmostEqual(first, 240, delta=3)
            book.db.close()
            again = Logbook(path)
            again.see([plane(1, "DL 931", sea, 1.2)], self.NOW + 30)
            again.saved = 0
            again.flush(0)
            self.assertEqual([v["wait"] for v in again.departures({"ATL"}, "Atlanta", 0)], [first])
            again.db.close()

    def test_a_logbook_from_before_gets_the_minutes_from_the_recording(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, hex TEXT, flight TEXT, origin TEXT, destination TEXT, start REAL, end REAL, closest REAL, farthest REAL, lowest INTEGER)")
            now = time.time()
            db.execute("INSERT INTO visits (hex, flight, origin, destination, start, end) VALUES ('DE0001', 'DL 931', 'Atlanta', 'Seattle', ?, ?)", (now - 600, now - 300))
            db.commit()
            db.close()
            book, tape = Logbook(path), tracks.Tracks()
            for i in range(0, 60, 2):
                tape.note([{**plane(1, "DL 931", None), "callsign": "DAL931", "category": None, "kind": None, "picture": None, "track": 0, "speed": 250, "ground": False}], now - 600 + i)
            fly = flyover.Flyovers(book, tape)
            fly._fill(ATL, rest=0)
            self.assertAlmostEqual(book.departures({"ATL"}, "Atlanta", 0)[0]["wait"], 240, delta=3)
            book.db.close()


class OnTheAirportView(unittest.TestCase):
    def test_departures_that_are_heard_already_carry_no_guess(self):
        class Known:
            online = False
            want = staticmethod(lambda *_: (True, demo.layout()))
        f, now, asked = airfield.Airfield(Known, online=False), 1e9 + 170, []
        f.demo = demo.traffic
        ends = {"DAL931": END("SEA", "Seattle"), "DAL418": END("DEN", "Denver")}
        describe = lambda p: {**p, "flight": p["callsign"], "route": p["callsign"] in ends and {"origin": FROM, "destination": ends[p["callsign"]]} or None}
        for ago in range(40, -1, -8):
            f.keep(ATL, now - ago)
            own = [p for p in demo.traffic(now - ago) if p["callsign"] == "DAL418"]
            out = f.report(ATL, own, look.tidy({}), now - ago, describe, 10, expect=lambda flight, to: asked.append(flight) or {"by": "city", "times": 1, "minutes": 5})
        found = {t["name"]: t["expect"] for t in out["departures"]}
        self.assertEqual((found["DAL931"]["minutes"], found["DAL418"]), (5, None))
        self.assertNotIn("DAL418", asked)
        self.assertFalse(any(t["expect"] for t in out["arrivals"]))

    def test_the_details_say_why(self):
        p = demo.samples()[0]
        for by, words in (("flight", "this flight was heard here 4 times"), ("city", "flights to Denver were heard here once")):
            said = json.dumps(detail.sheet({**p, "kind": "commercial", "expect": {"by": by, "times": 4 if by == "flight" else 1, "minutes": 6}}, look.tidy({}), 1000))
            self.assertIn(words, said)
            self.assertIn("about 6 min after takeoff", said)

    def test_the_two_kinds_look_different(self):
        try:
            from board import fieldview
        except ImportError:
            self.skipTest("Pillow is not installed")
        f, seen = demo.field(), []
        for by in (None, "flight", "city"):
            v = fieldview.Field(1000, 560, look.tidy({"view": "airport"}))
            v.state = {**f, "night": False, "turned": False, "departures": [{**t, "expect": by and {"by": by, "times": 2, "minutes": 6}} for t in f["departures"]]}
            v.dress()
            seen.append(v.panel().tobytes())
        self.assertEqual(len(set(seen)), 3)


if __name__ == "__main__":
    unittest.main()
