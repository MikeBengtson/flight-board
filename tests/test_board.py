"""Run with: python3 -m unittest"""
import gzip
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from board import airports, chart, demo, detail, feeds, look, lookup, pages, pictures, poster, radio, receivers, scope, weather
from board import __main__ as program
from board.__main__ import ROOT, Board, at_home, card_lines
from board.aircraft import parse
from board.airframes import Airframes
from board.airlines import flight_number
from board.journey import Journeys
from board.logbook import CONTINENT, CONTINENTS, COUNTRIES, Logbook
from board.picker import Picker
from board.pictures import Pictures

LOC = {"lat": 33.85, "lon": -84.65}


def load_config(path, card="/nonexistent", phone="/nonexistent"):
    """An update runs these tests on boards in use, so the owner's own settings must never be read here."""
    return program.load_config(path, card, phone)


def placed_config():
    cfg = load_config("/nonexistent")
    cfg["location"] = dict(LOC)
    return cfg

RULES = {"rows": 2, "radius_mi": 12, "min_altitude_ft": 500, "max_altitude_ft": 60000}


def stop(code, lat, lon):
    return {"code": code, "city": code, "lat": lat, "lon": lon}


ATL, BNA, EWR = stop("ATL", 33.6367, -84.4281), stop("BNA", 36.1245, -86.6782), stop("EWR", 40.6925, -74.1687)
MCO = stop("MCO", 28.4294, -81.309)


def plane(hexid="A1", north=0.0, **kw):
    p = {"hex": hexid, "lat": LOC["lat"] + north / 69.05, "lon": LOC["lon"], "callsign": "DAL2802", "ground": False,
         "altitude": 11500, "rate": -900, "track": 142, "speed": 300, "speed_kind": "ground", "type": "B712",
         "registration": "N991AT", "category": "A3"}
    return {**p, **kw}


class Records(unittest.TestCase):
    def test_reads_a_record_and_survives_bad_ones(self):
        good = {"hex": "add66c", "flight": "DAL2802 ", "r": "N991AT", "t": "B712", "alt_baro": 11500, "gs": 358.9,
                "track": 141.79, "lat": 33.89, "lon": -84.73}
        bad = [None, {}, {"hex": "x"}, {**good, "lat": "33"}, {**good, "lat": 200}, {**good, "seen_pos": 90}]
        out = parse({"ac": [good, *bad]})
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["callsign"], out[0]["speed_kind"]), ("DAL2802", "ground"))

    def test_true_airspeed_is_preferred_and_ground_is_flagged(self):
        r = {"hex": "a", "lat": 1, "lon": 1, "gs": 300, "tas": 280, "alt_baro": "ground"}
        p = parse({"aircraft": [r]})[0]
        self.assertEqual((p["speed"], p["speed_kind"], p["ground"], p["altitude"]), (280, "airspeed", True, None))


class Rows(unittest.TestCase):
    @staticmethod
    def names(found):
        return [r and r["hex"] for r in found[0]]

    def test_every_flight_is_listed_nearest_first_however_far(self):
        k = Picker(LOC, {**RULES, "rows": 4})
        self.assertEqual(self.names(k.update([plane("A", 90), plane("B", 9), plane("C", 2)], 0)), ["C", "B", "A", None])
        self.assertEqual(self.names(k.update([plane("A", 90), plane("B", 9), plane("C", 20)], 25)), ["B", "C", "A", None])

    def test_neighbors_do_not_trade_places_over_and_over(self):
        k = Picker(LOC, RULES)
        k.update([plane("A", 5), plane("B", 5.2)], 0)
        self.assertEqual(self.names(k.update([plane("A", 5.3), plane("B", 5.1)], 21)), ["A", "B"])
        self.assertEqual(self.names(k.update([plane("A", 5.7), plane("B", 5.1)], 42)), ["B", "A"])

    def test_pages_turn_and_every_flight_gets_its_turn(self):
        k = Picker(LOC, {**RULES, "page_seconds": 10})
        air = lambda: [plane(n, i + 1) for i, n in enumerate("ABCDE")]
        first = k.update(air(), 0)
        self.assertEqual((self.names(first), [p["hex"] for p in first[1]], first[2:]), (["A", "B"], ["C", "D"], (1, 3, 3)))
        self.assertEqual(self.names(k.update(air(), 19)), ["A", "B"])    # the nearest stay twice as long
        self.assertEqual(self.names(k.update(air(), 21)), ["C", "D"])
        self.assertEqual(self.names(k.update(air(), 32)), ["D", "E"])    # a full page, even at the end
        self.assertEqual(self.names(k.update(air(), 43)), ["A", "B"])
        still = Picker(LOC, {**RULES, "page_seconds": 0})
        self.assertEqual([self.names(still.update(air(), t)) for t in (0, 999)], [["A", "B"]] * 2)

    def test_only_overhead_keeps_to_the_chosen_distance(self):
        k = Picker(LOC, {**RULES, "show": "overhead"})
        self.assertEqual(self.names(k.update([plane("A", 40), plane("B", 3)], 0)), ["B", None])

    def test_grounded_and_low_aircraft_are_left_out(self):
        found = Picker(LOC, RULES).update([plane("B", 1, altitude=200), plane("C", 1, ground=True)], 0)
        self.assertEqual((found[0], found[4]), ([None, None], 0))

    def test_a_lost_signal_clears_the_row(self):
        k = Picker(LOC, RULES)
        k.update([plane("A", 2)], 0)
        self.assertEqual(self.names(k.update([], 29)), ["A", None])     # as long as on the radar
        self.assertEqual(self.names(k.update([], 50)), [None, None])
        k = Picker(LOC, {**RULES, "keep_s": 60})
        k.update([plane("A", 2)], 0)
        self.assertEqual(self.names(k.update([], 55)), ["A", None])

    def test_a_page_holds_still_while_it_is_on_screen(self):
        k = Picker(LOC, {**RULES, "page_seconds": 10})
        k.update([plane(n, i + 2) for i, n in enumerate("ABCD")], 0)
        busy = [plane("N", 1), plane("B", 2), plane("C", 3), plane("D", 9)]   # one comes in nearest, A is lost, B is nearer
        self.assertEqual([self.names(k.update([dict(p) for p in busy], t)) for t in (1, 10, 19)], [["A", "B"]] * 3)
        self.assertEqual(k.update([dict(p) for p in busy], 19.5)[0][1]["distance"].__round__(), 2)   # but its numbers move
        self.assertEqual(self.names(k.update([dict(p) for p in busy], 21)), ["N", "C"])   # nobody has to wait for the next round
        self.assertEqual(self.names(k.update([dict(p) for p in busy], 31.5)), ["C", "D"])
        self.assertEqual(self.names(k.update([dict(p) for p in busy], 42)), ["N", "B"])   # a new round: nearest first, A is gone

    def newest(self, rows=3, **more):
        return Picker(LOC, {**RULES, "rows": rows, "order": "newest", "page_seconds": 5, **more})

    def test_newest_first_slides_in_at_the_front_and_nothing_else_moves(self):
        k = self.newest()
        air = lambda names: [plane(n, "CBADEF".index(n) + 1) for n in names]
        self.assertEqual(self.names(k.update(air("ABC"), 0)), ["C", "B", "A"])       # at the start nobody knows who came first
        self.assertEqual(self.names(k.update(air("ABCDE"), 8)), ["D", "C", "B"])     # far away, but new
        self.assertEqual([self.names(k.update(air("ABCDE"), t)) for t in (9, 15)], [["D", "C", "B"]] * 2)   # one at a time
        found = k.update(air("ABCDE"), 16)
        self.assertEqual((self.names(found), found[4]), (["E", "D", "C"], 2))
        near_far = [plane("E", 50), plane("D", 1), plane("C", 30), plane("B", 2), plane("A", 3)]
        self.assertEqual([self.names(k.update([dict(p) for p in near_far], t)) for t in (30, 300)], [["E", "D", "C"]] * 2)   # never by distance, no pages

    def test_newest_first_closes_a_gap_and_gives_an_old_place_back(self):
        k = self.newest()
        air = lambda names: [plane(n, "DCBA".index(n) + 1) for n in names]
        self.assertEqual(self.names(k.update(air("ABCD"), 0)), ["D", "C", "B"])
        self.assertEqual(self.names(k.update(air("ABD"), 29)), ["D", "C", "B"])     # kept as long as on the radar
        self.assertEqual(self.names(k.update(air("ABD"), 31)), ["D", "B", "A"])
        self.assertEqual(self.names(k.update(air("ABCD"), 60)), ["D", "C", "B"])    # back in its old place, not at the front
        for t in range(61, 500, 10):
            k.update(air("ABD"), t)
        self.assertEqual(self.names(k.update(air("ABCD"), 501)), ["C", "D", "B"])   # after a long time it is a new visit

    def test_newest_first_marks_the_nearest_flight(self):
        k = self.newest()
        near = lambda found: [p["hex"] for p in found[0] if p and p["nearest"]]
        self.assertEqual(near(k.update([plane("A", 5), plane("B", 9)], 0)), ["A"])
        self.assertEqual(near(k.update([plane("A", 5.2), plane("B", 5)], 1)), ["A"])   # not clearly nearer
        self.assertEqual(near(k.update([plane("A", 6), plane("B", 5)], 2)), ["B"])
        self.assertEqual(near(self.newest().update([plane("A", 5)], 0)), [])           # alone, there is nothing to compare

    def test_newest_first_pages_by_hand_and_comes_back(self):
        k = self.newest(rows=2)
        air = lambda names="ABCDE": [plane(n, "ABCDEF".index(n) + 1) for n in names]
        self.assertEqual(self.names(k.update(air(), 0)), ["A", "B"])
        k.turn(1, 1)
        found = k.update(air(), 1)
        self.assertEqual((self.names(found), found[2:4]), (["C", "D"], (2, 3)))
        self.assertEqual(self.names(k.update(air("ABCDEF"), 30)), ["C", "D"])         # it holds still for the reader
        k.turn(1, 31)
        self.assertEqual(self.names(k.update(air("ABCDEF"), 31)), ["D", "E"])
        self.assertEqual(self.names(k.update(air("ABCDEF"), 77)), ["A", "B"])         # back by itself
        self.assertEqual(self.names(k.update(air("ABCDEF"), 86)), ["F", "A"])         # and then the new one comes in
        k.b = {**k.b, "order": "nearest"}
        self.assertEqual(self.names(k.update(air("ABCDEF"), 87)), ["A", "B"])
        k.b = {**k.b, "order": "newest", "rows": 3}
        self.assertEqual(self.names(k.update(air("ABCDEF"), 88)), ["A", "B", "C"])

    def test_newest_first_survives_a_busy_sky(self):
        import random
        rnd, k, last, changed = random.Random(8), self.newest(rows=4), None, -99
        for t in range(3000):
            here = [n for i, n in enumerate("ABCDEFGHIJKLMNOP") if (t // (40 + 7 * i)) % 3]
            names = self.names(k.update([plane(n, rnd.uniform(1, 60)) for n in here], t, here))
            self.assertEqual(len({n for n in names if n}), len([n for n in names if n]))
            if last and names != last:
                self.assertGreaterEqual(t - changed, 8)
                stay = [n for n in names if n in last and n]
                self.assertEqual(stay, [n for n in last if n in names and n])   # those that stay keep their order
                changed = t
            last = names

    def test_one_bad_message_does_not_drop_a_flight(self):
        k = Picker(LOC, RULES)
        k.update([plane("A", 2), plane("B", 3)], 0)
        found = k.update([plane("A", 2, altitude=None)], 45, ["A", "B"])   # A without altitude, B without a position
        self.assertEqual(self.names(found), ["A", "B"])
        self.assertIsNotNone(found[0][0]["altitude"])
        k.update([plane("A", 2, ground=True), plane("B", 3)], 50)
        self.assertEqual(self.names(k.update([plane("A", 2, ground=True), plane("B", 3)], 70)), ["B", None])   # landed

    def test_every_flight_is_shown_in_every_round(self):
        import random
        rnd = random.Random(4)
        k = Picker(LOC, {**RULES, "page_seconds": 5})
        seen, page, waiting = set(), 1, {n: 0 for n in "ABCDEFG"}
        for t in range(0, 600):
            found = k.update([plane(n, rnd.uniform(1, 60)) for n in "ABCDEFG"], t)
            self.assertEqual(len(set(self.names(found))), len(found[0]))   # never twice on one page
            for n in waiting:
                waiting[n] = 0 if n in self.names(found) else waiting[n] + 1
                self.assertLess(waiting[n], 50, (n, t))


class Looks(unittest.TestCase):
    def test_what_does_not_exist_is_replaced(self):
        self.assertEqual(look.tidy({"style": "1850s", "palette": 4, "weather": False})["style"], "classic")
        self.assertEqual(look.tidy({"style": "1980s", "palette": 4})["palette"], "1")     # only the 1970s have four
        self.assertEqual(look.tidy({"weather": False})["weather"], "off")
        self.assertEqual([look.rows_for({"style": s}, n) for s, n in (("classic", 12), ("1970s", 12), ("1970s", 1))], [12, 5, 3])

    def test_each_display_wears_its_own_style(self):
        mine = look.tidy({"style": "2020s", "palette": "2", "radar_style": "1960s", "airspace_style": "1990s", "stats_style": "1970s", "stats_palette": "4"})
        self.assertEqual([(look.worn(mine, v)["style"], look.worn(mine, v)["palette"]) for v in ("list", "radar", "airspace", "stats")],
                         [("2020s", "2"), ("1960s", "1"), ("1990s", "1"), ("1970s", "4")])
        plain = look.tidy({"style": "1980s", "palette": "3"})     # one without its own follows the flight list
        self.assertEqual({(look.worn(plain, v)["style"], look.worn(plain, v)["palette"]) for v in ("list", "radar", "airspace", "stats")}, {("1980s", "3")})
        self.assertEqual(look.worn(look.worn(mine, "stats"), "stats"), look.worn(mine, "stats"))
        self.assertEqual(look.worn(mine, "list"), look.worn({**mine, "airspace_style": "1980s"}, "list"))   # so the list isn't drawn again for it
        self.assertEqual(look.tidy({"radar_style": "1960s"})["airspace_style"], "1960s")     # the radar's style was once for both
        self.assertEqual(look.tidy({"stats_style": "1960s", "stats_palette": "4"})["stats_palette"], "1")

    def test_the_sun_decides_day_and_night(self):
        noon, night = 1766768400, 1766811600     # 26 December 2025, 12:00 and midnight in Atlanta
        self.assertFalse(look.is_night(look.tidy({}), LOC, noon))
        self.assertTrue(look.is_night(look.tidy({}), LOC, night))
        self.assertTrue(look.is_night(look.tidy({"light": "night"}), LOC, noon))

    def test_qr_codes_take_turns_over_two_minutes(self):
        wear, all_day = look.tidy({}), range(0, 120)
        seen = [tuple(look.codes_now(wear, 1200 + t)) for t in all_day]
        self.assertEqual([seen.count(k) for k in ((), ("live",), ("admin",))], [60, 30, 30])
        self.assertEqual(look.codes_now(wear, 1200, pairing=True), ["admin"])
        self.assertEqual(look.codes_now(look.tidy({"qr_codes": "off"}), 1290), [])

    def test_choices_are_checked(self):
        self.assertEqual(program.check_setting("style", "1970S"), ("1970s", None))
        self.assertEqual(program.check_setting("temperature_unit", "f"), ("F", None))
        self.assertIn("1960s", program.check_setting("style", "1850s")[1])


class TheWeather(unittest.TestCase):
    HEAD = "No errors\n\nraw_text,station_id,observation_time,latitude,longitude,temp_c,dewpoint_c,wind_dir_degrees,wind_speed_kt,wx_string,sky_cover,cloud_base_ft_agl,sky_cover\n"

    def test_reports_become_skies(self):
        got = weather.read(self.HEAD + "\n".join((
            "KATL 1,KATL,2026-12-26T18:52:00Z,33.63,-84.44,12,8,90,11,-RA BR,OVC,900,",
            "EGLL 1 NCD,EGLL,2026-12-26T18:50:00Z,51.47,-0.45,6,3,40,5,,,,",
            "KXXX 1,KXXX,2026-12-26T18:50:00Z,,,,,,,,,,")))
        self.assertEqual([(r[3], r[4], r[5]) for r in got], [("rain", 12, 11), ("clear", 6, 5)])
        self.assertEqual([weather.sky(c, l) for c, l in (("VCTS", ["FEW"]), ("+TSRA", []), ("FG", ["VV"]), ("", []))], ["few", "storm", "fog", None])

    def test_old_and_distant_reports_are_not_used(self):
        w = weather.Weather()
        w.reports = [(33.63, -84.44, 1000, "rain", 12, 11)]
        self.assertEqual(w.at(ATL, 1500)["sky"], "rain")
        self.assertIsNone(w.at(ATL, 1000 + 8000))
        self.assertIsNone(w.at(BNA, 1500))


class TheJourney(unittest.TestCase):
    def test_takeoff_needs_to_be_heard_and_landing_is_estimated(self):
        j, out = Journeys(LOC), lambda p, now: j.tell({**p, "route": {"origin": ATL, "destination": BNA}}, now)["journey"]
        heard = lambda hexid, feet: {**plane(hexid, altitude=feet, rate=1800, signal=-9)}
        j.note([heard("LOW", 3000), heard("HIGH", 20000)], 1000)
        low, high = out(heard("LOW", 3000), 1010), out(heard("HIGH", 20000), 1010)
        self.assertEqual((low["way"], low["took_off"], high["took_off"]), ("departing", 1000, None))
        self.assertTrue(1010 + 1500 < low["lands"] < 1010 + 3600)
        self.assertIsNone(j.tell({**heard("LOW", 3000), "route": None}, 1010)["journey"]["lands"])


class Routes(unittest.TestCase):
    def test_picks_the_believable_one_when_sources_disagree(self):
        # Both answers are what the two services really returned for DAL2802 on 26 December 2026.
        answers = [{"stops": [ATL, EWR]}, {"stops": [BNA, ATL]}]
        r = lookup.best_route(answers, plane(lat=33.8919, lon=-84.7314))
        self.assertEqual((r["origin"]["code"], r["destination"]["code"]), ("BNA", "ATL"))

    def test_finds_the_current_leg_of_a_multi_stop_flight(self):
        r = lookup.best_route([{"stops": [MCO, ATL, BNA]}], plane(rate=1500, track=320))
        self.assertEqual((r["origin"]["code"], r["destination"]["code"]), ("ATL", "BNA"))

    def test_an_out_and_back_flight_held_level_near_atlanta_is_an_arrival(self):
        # Heard by the real antenna on 26 December 2026: DAL2999, listed as ATL-MKE-ATL.
        mke = stop("MKE", 42.947, -87.897)
        at = dict(lat=34.05, lon=-84.7, altitude=12400)
        there, back = ({"stops": [ATL, mke, ATL]}, dict(at, rate=0, track=142)), dict(at, rate=0, track=325)
        r = lookup.best_route([there[0]], plane(**there[1]))
        self.assertEqual((r["origin"]["code"], r["destination"]["code"]), ("MKE", "ATL"))
        r = lookup.best_route([there[0]], plane(**back))
        self.assertEqual((r["origin"]["code"], r["destination"]["code"]), ("ATL", "MKE"))
        r = lookup.best_route([there[0]], plane(**dict(back, rate=-1200)))   # turning, but plainly descending
        self.assertEqual((r["origin"]["code"], r["destination"]["code"]), ("MKE", "ATL"))

    def test_a_clear_descent_corrects_an_early_wrong_guess(self):
        mke = stop("MKE", 42.947, -87.897)
        look = lookup.Lookup(":memory:", routes=True, online=False)
        look.want = lambda key, *a: (True, {"stops": [ATL, mke, ATL]} if key.startswith("vrs") else None)
        at = dict(callsign="DAL2999", lat=34.05, lon=-84.7, altitude=12400)
        shown = lambda **k: look.describe(plane(**{**at, **k}))["route"]["origin"]["code"]
        self.assertEqual(shown(rate=0, track=325), "ATL")
        self.assertEqual(shown(rate=0, track=142), "ATL")      # a turn alone changes nothing
        self.assertEqual(shown(rate=-1500, track=142), "MKE")
        self.assertEqual(shown(rate=0, track=325), "MKE")

    def test_flags_appear_only_when_a_flight_crosses_a_border(self):
        us, gb = {**ATL, "country": "us"}, {**stop("LHR", 51.47, -.46), "country": "gb"}
        r = lookup.best_route([{"stops": [us, gb]}], plane(rate=1500, track=40))
        self.assertEqual((r["origin"]["flag"], r["destination"]["flag"]), ("us", "gb"))
        r = lookup.best_route([{"stops": [us, {**BNA, "country": "us"}]}], plane(rate=1500, track=320))
        self.assertEqual((r["origin"]["flag"], r["destination"]["flag"]), (None, None))
        self.assertEqual([lookup.country(c) for c in ("GB", "../x", None, "USA")], ["gb", None, None, None])
        self.assertTrue(all((ROOT / f"web/flags/{c}.png").is_file() for c in ("us", "gb", "jp", "mx", "np")))

    def test_rejects_a_route_nowhere_near_the_aircraft(self):
        lax, sfo = stop("LAX", 33.94, -118.4), stop("SFO", 37.62, -122.38)
        self.assertIsNone(lookup.best_route([{"stops": [lax, sfo]}, None], plane()))

    def test_flight_numbers(self):
        self.assertEqual(flight_number("DAL0295", "DL"), "DL 295")
        self.assertEqual(flight_number("DAL12AB", "DL"), "DAL12AB")

    def test_an_old_airline_code_from_the_online_table_is_not_used(self):
        p = {**plane(), "callsign": "RPA4714", "kind": None}
        lookup.Lookup._name(p, {"number": "RW4714", "airline": "Republic Airlines"})
        self.assertEqual(p["flight"], "YX 4714")
        p = {**plane(), "callsign": "XYZ12", "kind": None}   # an airline the board doesn't know itself
        lookup.Lookup._name(p, {"number": "X912", "airline": "Example Air"})
        self.assertEqual(p["flight"], "X9 12")

    def test_background_lookup_end_to_end_with_real_response_shapes(self):
        ap = lambda i, c, la, lo: {"iata_code": i, "icao_code": "K" + i, "municipality": c, "name": c, "latitude": la, "longitude": lo}
        db = {"response": {"flightroute": {"callsign_iata": "DL2802", "airline": {"name": "Delta Air Lines"},
              "origin": ap("ATL", "Atlanta", 33.6367, -84.4281), "destination": ap("EWR", "New York", 40.6925, -74.1687)}}}
        vrs = {"_airports": [{"iata": "BNA", "icao": "KBNA", "location": "Nashville", "lat": 36.1245, "lon": -86.6782},
                             {"iata": "ATL", "icao": "KATL", "location": "Atlanta", "lat": 33.6367, "lon": -84.4281}]}
        with mock.patch.object(lookup, "get_json", lambda url: vrs if "vrs-" in url else db):
            look = lookup.Lookup(":memory:")
            self.assertEqual(look.describe(plane())["route_state"], "waiting")
            for _ in range(40):
                p = look.describe(plane())
                if p["route"]:
                    break
                time.sleep(0.05)
        self.assertEqual((p["flight"], p["route"]["origin"]["city"]), ("DL 2802", "Nashville"))

    def test_an_outage_is_retried_later_not_remembered_as_a_miss(self):
        def down(url):
            raise OSError("offline")
        with mock.patch.object(lookup, "get_json", down):
            look = lookup.Lookup(":memory:")
            look.describe(plane())
            time.sleep(0.2)
            self.assertEqual(look.describe(plane())["route_state"], "waiting")
            self.assertFalse(look.cache.get("vrs2:DAL2802")[0])


class TheOwnersAirports(unittest.TestCase):
    PDK = {"code": "PDK", "state": "found", "icao": "KPDK", "iata": "PDK", "name": "DeKalb Peachtree", "city": "Atlanta", "lat": 33.8756, "lon": -84.302, "feet": 1003}
    HOME = {"code": "ATL", "state": "found", "icao": "KATL", "iata": "ATL", "name": "Hartsfield", "city": "Atlanta", "lat": 33.6367, "lon": -84.4281, "feet": 1026}

    def near(self, north, **kw):
        """A business jet this many miles north of PDK."""
        return {**plane(callsign="N1AB", type="C56X", **kw), "lat": self.PDK["lat"] + north / 69.05, "lon": self.PDK["lon"], "route": None, "route_state": "private"}

    def test_a_list_is_tidied_and_checked(self):
        self.assertEqual(airports.parse(" atl, pdk;fty ATL "), (["ATL", "PDK", "FTY"], None))
        self.assertEqual(airports.parse(""), ([], None))
        for bad in ("Atlanta", "A", "AT<", "AAA BBB CCC DDD EEE FFF GGG"):
            self.assertIsNone(airports.parse(bad)[0], bad)
        self.assertEqual(program.check_setting("airports", "atl pdk"), ("ATL, PDK", None))
        self.assertEqual(program.check_setting("airports", ""), ("", None))

    def test_finds_an_airport_by_either_code(self):
        head = "Code,Name,ICAO,IATA,Location,CountryISO2,Latitude,Longitude,AltitudeFeet\n"
        files = {"K/KA": head + "KATL,Hartsfield Jackson Atlanta International Airport,KATL,ATL,Atlanta,US,33.6367,-84.4281,1026\n", "E/EG": head + "EGLL,London Heathrow Airport,EGLL,LHR,London,GB,51.4706,-0.4619,83\n"}

        def get(url):
            for k, v in files.items():
                if url.endswith(k + ".csv"):
                    return v
            raise feeds.NotFound(url)
        with mock.patch("board.airports.get_text", get):
            self.assertEqual((airports.fetch("ATL")["icao"], airports.fetch("ATL")["feet"]), ("KATL", 1026))
            self.assertEqual(airports.fetch("EGLL")["name"], "London Heathrow")
            self.assertRaises(feeds.NotFound, airports.fetch, "QQQ")

    def test_landings_and_takeoffs_are_seen(self):
        for north, kw, way in ((3, {"altitude": 2100, "rate": -700, "track": 180}, "to"), (3, {"altitude": 3200, "rate": 1800, "track": 0}, "from"),
                               (3, {"altitude": 2100, "rate": -700, "track": 0}, None), (3, {"altitude": 9000, "rate": -700, "track": 180}, None),
                               (3, {"altitude": 2100, "rate": 0, "track": 180}, None), (9, {"altitude": 2100, "rate": -700, "track": 180}, None)):
            self.assertEqual(airports.sign(self.near(north, **kw), self.PDK), way, (north, kw))
        self.assertIsNone(airports.sign({**self.near(3), "lat": None, "lon": None}, self.PDK))

    def test_one_odd_reading_is_not_enough_and_a_known_route_wins(self):
        a, mine = airports.Airports(None), [self.HOME, self.PDK]
        down = self.near(3, altitude=2100, rate=-700, track=180)
        a.note([down], mine, 0)
        self.assertIsNone(a.tell(dict(down), mine)["airport"])
        for i in range(1, 5):
            a.note([down], mine, i)
        self.assertEqual(a.tell(dict(down), mine)["airport"], {"code": "PDK", "name": "DeKalb Peachtree", "way": "to"})
        self.assertIsNone(a.tell({**down, "route_state": "waiting"}, mine)["airport"])
        route = {"origin": BNA, "destination": {**ATL, "code": "KATL"}}   # some sources use the longer code
        p = a.tell({**down, "route": route}, mine)
        self.assertEqual((p["airport"], p["route"]["origin"]["home"], p["route"]["destination"]["home"]), (None, False, True))
        self.assertNotIn("home", route["destination"])
        a.note([], [self.HOME], 5)   # PDK was taken off the list
        self.assertIsNone(a.tell(dict(down), [self.HOME])["airport"])

    def test_the_words_under_a_flight_stress_the_code(self):
        p = {**demo.samples()[0], "airport": None}
        p["route"] = {k: {**v, "home": v["code"] == "ATL"} for k, v in p["route"].items()}
        left, right = poster.ends(p, look.DEFAULTS)
        self.assertEqual((left[2], left[4], right[4]), ("Atlanta ATL", "ATL", None))
        p = {**demo.samples()[2], "airport": {"code": "PDK", "name": "DeKalb Peachtree", "way": "to"}}
        self.assertEqual((poster.headline(p), poster.ends(p, look.DEFAULTS)[1]), (("Landing at", "PDK"), ("Landing at", "PDK", "DeKalb Peachtree", None, "PDK")))

    def test_labels_keep_clear_of_the_owners_airports(self):
        at = [{"code": "PDK", "distance": 9.0, "bearing": 70, "home": True}, {"code": "FAR", "distance": 60.0, "bearing": 10, "home": True}]
        chosen = look.tidy({"radar_range": "15"})
        state = {**demo.radar().report(chosen, 6, 0), "places": at}
        for kind, spot, flat in ((scope.Scope, "spot", 1), (scope.Airspace, "at", .5)):
            v = kind(1920, 1100, chosen)
            v.state = state
            v.ground(15)
            where = getattr(v, spot)
            own = v.airports(mock.Mock(textbbox=lambda at, *a, **k: (*at, at[0] + 40, at[1] + 16)), lambda d, b: where(*((d, b) if flat == 1 else (d, b, 0))), flat, lambda c: c)
            self.assertEqual(len(own), 2)   # a ring and a code; the one out of range is not drawn
            x, y = (own[0][0] + own[0][2]) / 2, (own[0][1] + own[0][3]) / 2
            for _, _, box, *_ in v.labels([({**state["targets"][0], "distance": 9}, x + 20, y)], 17, (v.w, v.h), keep=own):
                self.assertFalse(any(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in own))

    def test_the_board_uses_the_list(self):
        cfg = placed_config()
        cfg["data"]["source"], cfg["airports"] = "demo", {"watch": "ATL, PDK, QQQ"}
        with tempfile.TemporaryDirectory() as d:
            b = Board(cfg, ":memory:", card=Path(d) / "none", phone=Path(d) / "admin.json")
            b.step()
            self.assertEqual([a["state"] for a in b.mine], ["found", "found", "looking"])
            ends_ = [e for r in b.state["rows"] if r and r["route"] for e in r["route"].values()]
            self.assertTrue(ends_ and all(e["home"] == (e["code"] == "ATL") for e in ends_))
            self.assertEqual({x["code"] for x in b.state["radar"]["places"] if x.get("home")}, {"ATL", "PDK"})
            json.dumps(b.shown())


class PicturesAndFeeds(unittest.TestCase):
    pics = Pictures(ROOT / "web" / "art")

    def test_livery_then_plain_never_another_airline(self):
        d = lambda **kw: self.pics.describe(plane(**kw))["picture"]
        self.assertEqual(d(), "art/B712-DAL.webp")
        self.assertEqual(d(type="CRJ9", callsign="EDV5071"), "art/CRJ9.webp")
        self.assertIsNone(d(type="ZZZZ"))

    def test_every_family_has_a_base_picture(self):
        d = lambda t: self.pics.describe(plane(type=t, callsign="IBE306"))["picture"]
        for types, base in (("B741 B742 B744 B748 B74S BLCF", "B744"), ("A332 A333 A310", "A332"), ("A342 A346", "A343"), ("B752 B753", "B752"), ("A321", "A21N"),
                            ("A319 A320 A318", "A20N"), ("B733 B737 B739", "B738"), ("GLF3", "GLF4"), ("C303 C421", "BE58")):
            for t in types.split():
                self.assertEqual(d(t), f"art/{base}.webp", t)
        self.assertIsNone(d("DH82"))   # a biplane is no Dash 8
        for base in {*pictures.SIMILAR.values(), *(b for _, b in pictures.FAMILIES)}:
            self.assertIn(base, self.pics.index["type"])

    def test_an_aircraft_without_a_picture_is_drawn(self):
        for shape in ("jet", "light", "helicopter"):
            im = poster.plane({**demo.samples()[0], "picture": None, "shape": shape}, ROOT / "web", 300, 120)
            self.assertGreater(im.getchannel("A").getextrema()[1], 200)

    def test_grays_stay_gray_on_a_screen_with_few_colors(self):
        from PIL import Image
        for v in (60, 128, 231, 246):
            data = scope.blended(Image.new("RGB", (64, 64), (v, v, v))).tobytes()
            mean = [sum((x >> cut) * 255 / (255 >> cut) for x in data[c::3]) / 4096 for c, cut in ((0, 3), (1, 2), (2, 3))]
            self.assertLess(max(mean) - min(mean), 2.5, (v, mean))

    def test_every_indexed_picture_exists(self):
        i = self.pics.index
        files = {*i["airline"].values(), *i["type"].values(), *(v["file"] for v in i["registration"].values())}
        self.assertGreater(len(files), 250)
        self.assertEqual([f for f in files if not (ROOT / "web" / "art" / f).exists()], [])

    def test_by_default_positions_come_only_from_the_receiver(self):
        cfg = placed_config()
        cfg["data"]["receiver"] = "/nonexistent/aircraft.json"
        with mock.patch.object(feeds, "read_online") as online, self.assertRaises(Exception):
            feeds.Feed(cfg).fetch()
        online.assert_not_called()

    def test_auto_falls_back_online_when_the_receiver_goes_stale(self):
        cfg = placed_config()
        cfg["data"]["source"] = "auto"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "aircraft.json"
            cfg["data"]["receiver"] = str(f)
            rec = {"hex": "a", "lat": 34, "lon": -84, "alt_baro": 9000}
            with mock.patch.object(feeds, "get_json", lambda *a: {"ac": [rec, {**rec, "hex": "b"}]}):
                f.write_text(json.dumps({"now": time.time(), "aircraft": [rec]}))
                self.assertEqual(feeds.Feed(cfg).fetch()[0], "receiver")
                f.write_text(json.dumps({"now": time.time() - 300, "aircraft": [rec]}))
                name, planes = feeds.Feed(cfg).fetch()
        self.assertEqual((name, len(planes)), ("adsb.lol", 2))

    def test_demo_board_and_a_broken_plugin(self):
        cfg = placed_config()
        cfg["data"]["source"] = "demo"
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a_broken.py").write_text("def on_flights(f, c): 1/0")
            (Path(d) / "b_good.py").write_text("def on_flights(f, c):\n for p in f: p['airline'] = 'Changed'")
            b = Board(cfg, ":memory:", d)
            with self.assertLogs("board.plugins", "ERROR"):
                b.step()
        self.assertEqual(b.state["status"], "ok")
        self.assertTrue(any(b.state["rows"]))
        self.assertTrue(all(r["airline"] == "Changed" for r in b.state["rows"] if r))
        json.dumps(b.state)


class CardSettings(unittest.TestCase):
    def read(self, text, encoding="utf-8"):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "flight-board.txt"
            f.write_bytes(text.encode(encoding))
            return load_config("/nonexistent", f)

    def test_the_blank_file_asks_for_a_location(self):
        cfg = self.read((ROOT / "card" / "flight-board.txt").read_text())
        self.assertEqual((cfg["location"]["lat"], cfg["problem"], cfg["board"]["rows"]), (None, None, 4))
        b = Board(cfg, ":memory:", "/nonexistent")
        b.step()
        self.assertEqual(b.state["status"], "settings")

    def test_a_file_saved_by_windows_notepad(self):
        cfg = self.read("latitude = 40.5\r\nLongitude=-74.25 # home\r\nrows = 3\r\ntimezone = America/Chicago\r\n", "utf-8-sig")
        self.assertEqual(cfg["clock"]["timezone"], "America/Chicago")
        self.assertEqual((cfg["location"], cfg["board"]["rows"]), ({"lat": 40.5, "lon": -74.25}, 3))

    def test_mistakes_are_explained_and_never_crash(self):
        for text, hint in (("latitude = home", "latitude"), ("rows = 40", "rows"), ("latitude = 40", "Both"), ("timezone = ../../etc/passwd", "timezone"),
                           ("latitude = 33.6, -84.4\nlongitude = -84", "latitude")):
            self.assertIn(hint, self.read(text)["problem"])


    def test_a_card_opens_the_web_page_to_the_home_network_unless_told_not_to(self):
        self.assertEqual(self.read((ROOT / "card" / "flight-board.txt").read_text())["server"]["host"], "0.0.0.0")
        self.assertEqual(self.read("latitude = 1\nlongitude = 1")["server"]["host"], "0.0.0.0")
        self.assertEqual(self.read("web_page = Off")["server"]["host"], "127.0.0.1")
        self.assertIn("web_page", self.read("web_page = maybe")["problem"])
        self.assertEqual(load_config("/nonexistent", "/nonexistent")["server"]["host"], "127.0.0.1")


class WebPage(unittest.TestCase):
    def test_only_home_addresses_and_names_are_answered(self):
        for ip, host in (("127.0.0.1", "127.0.0.1:8090"), ("192.168.1.20", "flightpi.local:8090"), ("10.0.0.5", "192.168.1.9:8090"),
                         ("172.16.0.4", "flightpi"), ("192.168.1.20", "localhost:8090")):
            self.assertTrue(at_home(ip, host), (ip, host))
        for ip, host in (("8.8.8.8", "flightpi.local"), ("100.64.0.1", "flightpi.local"), ("192.168.1.20", "evil.example.com"),
                         ("192.168.1.20", ""), ("192.168.1.20", None)):
            self.assertFalse(at_home(ip, host), (ip, host))

    def test_the_owners_tailscale_devices_are_answered_and_nobody_else_from_outside(self):
        with mock.patch.object(program, "tailscale_number", lambda: "100.101.1.2"):
            for host in ("100.101.1.2:8090", "flightpi:8090", "flightpi.tail1234.ts.net:8090"):
                self.assertTrue(at_home("100.101.1.9", host, "100.101.1.2"), host)
            for ip, host, here in (("100.101.1.9", "evil.example.com", "100.101.1.2"), ("100.101.1.9", "", "100.101.1.2"),
                                   ("100.101.1.9", "100.101.1.3", "100.101.1.2"),       # another number
                                   ("100.101.1.9", "flightpi", "100.70.0.1"),           # came in from the provider, not Tailscale
                                   ("100.101.1.9", "flightpi", None),
                                   ("8.8.8.8", "flightpi.tail1234.ts.net", "100.101.1.2"),
                                   ("192.168.1.20", "flightpi.tail1234.ts.net", "192.168.1.9")):
                self.assertFalse(at_home(ip, host, here), (ip, host, here))
            self.assertTrue(at_home("192.168.1.20", "flightpi.local", "192.168.1.9"))   # at home as before
        with mock.patch.object(program, "tailscale_number", lambda: None):
            self.assertFalse(at_home("100.101.1.9", "flightpi", "100.101.1.2"))

    def test_a_pi_without_tailscale_has_no_number(self):
        self.assertIsNone(program.tailscale_number("nosuchcard0"))

    def test_the_page_and_its_data_are_served_and_others_refused(self):
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        from board.__main__ import handler
        cfg = placed_config()
        cfg["data"]["source"] = "demo"
        board = Board(cfg, ":memory:", "/nonexistent")
        board.step()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(board))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        for path in ("/", "/api/board"):
            with urllib.request.urlopen(url + path, timeout=5) as r:
                self.assertEqual(r.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url + "/api/board", headers={"Host": "evil.example.com"}), timeout=5)
        self.assertEqual(e.exception.code, 403)
        e.exception.close()


class ExistingReceiver(unittest.TestCase):
    """People who already have a receiver need no second radio. Nothing here uses the network."""

    def answer(self, url, timeout=8):
        if not url.startswith("http://192.168.7.5:8080/data/"):
            raise feeds.NotFound(url)
        name = url.rsplit("/", 1)[1]
        self.asked.append(name)
        return {"aircraft.json": {"now": time.time(), "messages": 100, "aircraft": [{"hex": "a1", "lat": 33.9, "lon": -84.4, "alt_baro": 9000, "rssi": -9}]},
                "receiver.json": {"version": "3.1", "lat": 33.64, "lon": -84.43}, "stats.json": {"last1min": {}}}[name]

    def setUp(self):
        self.asked = []
        for one in (mock.patch.object(receivers, "at_home", lambda host: host if host.startswith("192.168.") else None),
                    mock.patch.object(feeds, "get_json", self.answer), mock.patch.object(receivers, "get_json", self.answer)):
            one.start()
            self.addCleanup(one.stop)

    def test_addresses_are_tidied_and_only_home_ones_are_asked(self):
        good = {"": "", " Here ": "here", "http://192.168.7.5:8080/": "192.168.7.5:8080/", "piaware.local": "piaware.local"}
        self.assertEqual({k: receivers.tidy(k)[0] for k in good}, good)
        for bad in ("https://192.168.7.5", "a b", "x:99999", "file:///etc/passwd", "192.168.7.5/../x", "me@192.168.7.5", "$(reboot)"):
            self.assertIsNotNone(receivers.tidy(bad)[1], bad)
        self.assertEqual(receivers.places("example.com"), [])
        self.assertEqual(receivers.places("192.168.7.5:8080/map/")[0], "http://192.168.7.5:8080/map/")

    def test_the_real_check_for_home_refuses_the_internet(self):
        mock.patch.stopall()
        with mock.patch.object(receivers.socket, "getaddrinfo", lambda host, *a: [(0, 0, 0, "", (host, 0))]):
            self.assertEqual([receivers.at_home(n) for n in ("192.168.7.5", "10.1.1.1", "8.8.8.8", "169.254.1.1")], ["192.168.7.5", "10.1.1.1", None, None])

    def test_a_receiver_is_found_and_described(self):
        found = receivers.describe("192.168.7.5:8080", self.answer)
        self.assertEqual((found["aircraft"], found["fresh"], found["latitude"], found["software"]), (1, True, 33.64, "3.1"))
        self.assertIsNone(receivers.describe("192.168.7.9", self.answer))

    def test_the_board_changes_over_while_it_runs_and_reports_on_the_feeder(self):
        cfg = placed_config()
        cfg["data"].update(source="receiver", receiver="/nonexistent/aircraft.json")
        with tempfile.TemporaryDirectory() as d:
            b = Board(cfg, ":memory:", d, config_path=Path(d) / "none", card=Path(d) / "none", phone=Path(d) / "admin.json")
            with self.assertRaises(Exception):
                b.feed.fetch()
            self.assertIsNone(b.admin.change({"receiver": "192.168.7.5:8080", "latitude": "33.64", "longitude": "-84.43"}))
            self.assertEqual(b.feed.fetch()[0], "receiver")
            self.asked.clear()
            b.radio.sample()
            self.assertEqual(self.asked, [])   # what the board has just read is not asked for again
            with mock.patch.object(radio, "power", lambda: None):
                r = b.radio.report()
            self.assertEqual((r["feeder"], r["live"], r["aircraft"], r["dongle"], r["advice"]), ("192.168.7.5:8080", True, 1, None, []))
            self.assertIsNone(b.admin.change({"receiver": ""}))
            with self.assertRaises(Exception):
                b.feed.fetch()

    def test_a_silent_feeder_is_named_in_the_advice(self):
        r = {"feeder": "piaware.local", "live": False, "dongle": None, "periods": {"5 min": {}}}
        self.assertIn("piaware.local", radio.advice(r, None)[0])

    def test_the_installer_writes_one_line_and_keeps_an_answer(self):
        with tempfile.TemporaryDirectory() as d:
            text = Path(d) / "flight-board.txt"
            run = lambda feeder: subprocess.run(["bash", "card/receiver.sh"], cwd=ROOT, capture_output=True, text=True,
                                                env={**os.environ, "FLIGHT_BOARD_TEXT": str(text), "FLIGHT_BOARD_FEEDER": feeder, "PATH": f"{d}:{os.environ['PATH']}"})
            (Path(d) / "python3").write_text("#!/bin/sh\nexit 1\n")   # nothing answers
            (Path(d) / "python3").chmod(0o755)
            before = (ROOT / "card/flight-board.txt").read_text()
            text.write_text(before)
            run("none")
            self.assertEqual(text.read_text(), before)
            run("$(reboot)|x")
            self.assertEqual(text.read_text(), before)
            run("192.168.7.5:8080")
            self.assertEqual(text.read_text(), before.replace("\nreceiver =\n", "\nreceiver = 192.168.7.5:8080\n"))
            run("192.168.7.6")
            self.assertIn("receiver = 192.168.7.5:8080", text.read_text())
            text.write_text("rows = 4\n")   # a file from an older version
            run("192.168.7.6")
            self.assertEqual(dict(card_lines(text)), {"rows": "4", "receiver": "192.168.7.6"})


class AdminPage(unittest.TestCase):
    def setUp(self):
        import threading
        from http.server import ThreadingHTTPServer
        from board.__main__ import handler
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.card, self.store = self.dir / "flight-board.txt", self.dir / "admin.json"
        self.card.write_text("latitude =\nlongitude =\nrows = 4\n")
        self.board = Board(self.load(), ":memory:", "/nonexistent", config_path="/nonexistent", card=self.card, phone=self.store)
        self.admin = self.board.admin
        self.admin.runtime = self.dir
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.board))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.cookie = None

    def load(self):
        cfg = load_config("/nonexistent", self.card, self.store)
        cfg["data"]["receiver"] = str(self.dir / "aircraft.json")
        return cfg

    def ask(self, path, body=None, **headers):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        head = {"Content-Type": "application/json", **({"Cookie": self.cookie} if self.cookie else {}), **headers}
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), head)
        r = c.getresponse()
        text = r.read()
        self.set_cookie = r.getheader("Set-Cookie")
        c.close()
        return r.status, json.loads(text) if r.getheader("Content-Type") == "application/json" else text.decode()

    def pair(self):
        self.board.tell()
        status, _ = self.ask("/api/admin/pair", {"code": self.admin.code})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", self.set_cookie)
        self.cookie = self.set_cookie.split(";")[0]

    def test_a_tapped_flight_opens_for_everyone_and_closes(self):
        self.assertEqual(self.ask("/api/admin/flight")[0], 401)
        self.assertEqual(self.ask("/api/admin/flight", {"hex": "A1B2C3"})[0], 401)
        self.assertNotEqual(self.ask("/api/admin/photo.jpg?hex=A1B2C3")[0], 200)
        self.pair()
        self.board.cfg["location"] = dict(LOC)
        self.board.details.online = False
        self.board.planes = [plane("A1B2C3", north=5)]
        status, found = self.ask("/api/admin/flight", {"hex": "A1B2C3"})
        self.assertEqual((status, found["tray"]["hex"]), (200, "A1B2C3"))
        self.assertNotIn("photo_bytes", found["tray"])
        self.assertEqual(self.ask("/api/admin/flight")[1]["tray"]["title"], found["tray"]["title"])
        self.assertEqual(self.ask("/api/admin/remote")[1]["open"], "A1B2C3")
        self.assertNotIn("tray", self.ask("/api/board")[1])   # that page is open to everyone at home
        self.board.planes = []   # it flew out of reach: what is known stays, and says so
        self.assertTrue(self.board.look_closely([], time.time() + 90)["lost"])
        self.assertIsNone(self.board.look_closely([], time.time() + detail.OPEN_S + 60))
        for bad in ("A1B2C4", "../../x", "A1", 7, ["A1B2C3"]):
            self.assertGreaterEqual(self.ask("/api/admin/flight", {"hex": bad})[0], 400, bad)
        self.assertEqual(self.ask("/api/admin/flight", {"hex": None})[0], 200)
        self.assertIsNone(self.ask("/api/admin/flight")[1]["tray"])

    def test_the_flightaware_key_is_kept_and_never_shown(self):
        self.pair()
        key = "abcdefghij0123456789"
        for bad in ({"key": "no"}, {"limit": 0}, {"limit": 5000}, {"limit": "x"}):
            self.assertEqual(self.ask("/api/admin/plans", bad)[0], 400, bad)
        status, found = self.ask("/api/admin/plans", {"key": key, "limit": 2})
        self.assertEqual((status, found["plans"]["key"], found["plans"]["limit"]), (200, True, 2))
        for path in ("settings", "system", "remote", "radio"):
            self.assertNotIn(key, json.dumps(self.ask("/api/admin/" + path)[1]), path)
        self.assertNotIn(key, json.dumps(self.ask("/api/board")[1]))
        self.assertEqual(self.store.stat().st_mode & 0o077, 0)
        self.assertEqual([self.admin.take_lookup() for _ in range(3)], [True, True, False])
        self.admin.saved["aeroapi_used"]["month"] = "2020-01"   # a new month starts again
        self.assertTrue(self.admin.take_lookup())
        self.assertFalse(self.ask("/api/admin/plans", {"key": ""})[1]["plans"]["key"])
        self.assertNotIn(key, self.store.read_text())

    def test_nothing_is_shown_or_changed_without_pairing(self):
        self.board.tell()
        self.assertEqual(self.ask("/admin")[0], 200)
        for what in ("now", "radio", "settings", "system"):
            self.assertEqual(self.ask("/api/admin/" + what)[0], 401)
        for what, body in (("settings", {"rows": 2}), ("action", {"do": "restart-pi"}), ("forget", {})):
            self.assertEqual(self.ask("/api/admin/" + what, body)[0], 401)
        self.assertFalse((self.dir / "action").exists())
        for path in ("/admin", "/api/board"):   # the code is on the display only
            self.assertNotIn(self.admin.code, str(self.ask(path)[1]))

    def test_without_a_tv_only_this_computers_own_browser_shows_the_code(self):
        self.board.no_tv = True
        self.board.tell()
        self.assertIn(self.admin.code[:3], self.ask("/api/board")[1]["notice"])
        with mock.patch.object(program.ipaddress, "ip_address", lambda a: mock.Mock(is_loopback=False)), mock.patch.object(program, "at_home", lambda *a: True):
            self.assertNotIn("notice", self.ask("/api/board")[1])   # a phone asking

    def test_the_code_is_on_the_tv_until_a_location_is_set(self):
        self.board.tell()
        self.assertIn(self.admin.code[:3] + " " + self.admin.code[3:], self.board.notice)
        self.assertIn("/admin", (self.dir / "phone").read_text())
        self.pair()
        self.assertEqual(self.ask("/api/admin/settings", {"latitude": "40.6", "longitude": "-73.8"})[0], 200)
        self.admin.until = 0
        self.board.tell()
        self.assertIsNone(self.board.notice)
        self.assertFalse((self.dir / "phone").exists())

    def test_the_tv_shows_no_address_when_the_page_is_off(self):
        self.card.write_text("web_page = off\n")
        self.board.cfg["server"] = self.load()["server"]
        self.board.tell()
        self.assertIsNone(self.board.notice)

    def test_guessing_is_stopped(self):
        self.board.tell()
        wrong = f"{(int(self.admin.code) + 1) % 10**6:06d}"
        for _ in range(5):
            self.assertEqual(self.ask("/api/admin/pair", {"code": wrong})[0], 403)
        self.board.tell()
        status, found = self.ask("/api/admin/pair", {"code": self.admin.code})
        self.assertEqual(status, 403)
        self.assertIn("Too many", found["problem"])

    def test_other_websites_cannot_make_changes(self):
        self.pair()
        for headers in ({"Origin": "http://evil.example.com"}, {"Content-Type": "text/plain"}, {"Host": "evil.example.com"}):
            self.assertEqual(self.ask("/api/admin/settings", {"rows": 2}, **headers)[0], 403)
        here = f"127.0.0.1:{self.server.server_port}"
        self.assertEqual(self.ask("/api/admin/settings", {"rows": 2}, Origin="http://" + here)[0], 200)

    def test_settings_apply_at_once_and_the_newest_change_wins(self):
        self.pair()
        for bad in ({"rows": 99}, {"latitude": "33"}, {"nonsense": 1}, {"rows": 3, "timezone": "Mars/Base"}):
            self.assertEqual(self.ask("/api/admin/settings", bad)[0], 400)
        self.assertEqual(self.ask("/api/admin/settings", {"rows": 3, "latitude": "40.6", "longitude": "-73.8"})[0], 200)
        self.assertEqual(len(self.board.state["rows"]), 3)
        self.assertEqual((self.load()["board"]["rows"], self.load()["location"]), (3, {"lat": 40.6, "lon": -73.8}))
        self.card.write_text("latitude =\nlongitude =\nrows = 5\n")
        self.assertEqual((self.load()["board"]["rows"], self.load()["location"]["lat"]), (5, 40.6))
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o600)

    def test_finding_a_place_by_address(self):
        found = [{"display_name": "Springfield, Georgia", "lat": "32.37240", "lon": "-81.31149"}, {"nonsense": 1}]
        self.assertEqual(self.ask("/api/admin/place", {"address": "31329"})[0], 401)
        self.pair()
        with mock.patch("board.admin.get_json", return_value=found) as web:
            self.assertEqual(self.ask("/api/admin/place", {"address": "31329 & x=1"})[1]["places"], [{"name": "Springfield, Georgia", "latitude": 32.3724, "longitude": -81.3115}])
            self.assertIn("q=31329+%26+x%3D1&", web.call_args[0][0])
            self.assertEqual(self.ask("/api/admin/place", {"address": " "})[0], 400)
        with mock.patch("board.admin.get_json", side_effect=OSError):
            self.assertEqual(self.ask("/api/admin/place", {"address": "x"})[0], 502)

    def test_the_phone_puts_the_logbook_on_the_main_screen_and_takes_it_off(self):
        self.board.logbook.see([], 1)
        self.assertEqual(self.ask("/api/admin/screen", {"view": "types"})[0], 401)
        self.assertEqual(self.ask("/api/admin/logbook")[0], 401)
        self.pair()
        self.assertIsNone(self.ask("/api/board")[1]["logbook"])
        self.assertEqual(self.ask("/api/admin/screen", {"view": "types"})[0], 200)
        self.assertEqual(self.ask("/api/board")[1]["logbook"]["title"], "Logbook")
        self.assertEqual(self.ask("/api/admin/logbook?view=types&offset=x")[1]["screen"]["view"], "types")
        self.assertEqual(self.ask("/api/admin/screen", {"offset": "x"})[0], 400)
        self.assertEqual(self.ask("/api/admin/screen", {"live": True})[0], 200)
        self.assertIsNone(self.ask("/api/board")[1]["logbook"])
        self.board.show_logbook({"view": "types"})
        self.board.view["until"] = 0                       # forgotten: it goes back to live by itself
        self.assertIsNone(self.ask("/api/board")[1]["logbook"])

    def test_choosing_a_view_takes_the_tv_back_from_the_logbook(self):
        self.pair()
        self.ask("/api/admin/screen", {"view": "types"})
        self.assertTrue(self.ask("/api/admin/remote")[1]["logbook"])
        self.assertEqual(self.ask("/api/admin/settings", {"distance_unit": "km"})[0], 200)
        self.assertTrue(self.ask("/api/admin/remote")[1]["logbook"])    # other settings leave it there
        for view in ("radar", "list"):
            self.ask("/api/admin/screen", {"view": "types"})
            self.assertEqual(self.ask("/api/admin/settings", {"view": view})[1]["view"], view)
            self.assertFalse(self.ask("/api/admin/remote")[1]["logbook"])
            self.assertEqual(self.ask("/api/admin/remote")[1]["view"], view)    # at once, before the display has changed

    def test_forgetting_phones_and_restarting_the_pi(self):
        self.pair()
        self.assertEqual(self.ask("/api/admin/action", {"do": "rm -rf"})[0], 404)
        self.assertEqual(self.ask("/api/admin/action", {"do": "restart-pi"})[0], 200)
        self.assertEqual((self.dir / "action").read_text(), "restart-pi")
        self.assertEqual(self.ask("/api/admin/forget", {})[0], 200)
        self.assertEqual(self.ask("/api/admin/now")[0], 401)

    def test_radio_report_with_full_partial_and_no_data(self):
        self.pair()
        status, r = self.ask("/api/admin/radio")
        self.assertEqual((status, r["live"], r["rate_now"]), (200, False, None))
        self.assertTrue(r["advice"])
        self.board.cfg["location"].update(lat=34.0, lon=-84.0)
        now = time.time()
        plane = {"hex": "a1", "flight": "DAL1 ", "lat": 34.5, "lon": -84.0, "rssi": -9.5, "messages": 50, "seen": 1, "alt_baro": 9000}
        write = lambda name, data: (self.dir / name).write_text(json.dumps(data))
        write("aircraft.json", {"now": now - 10, "messages": 1000, "aircraft": [plane]})
        self.board.radio.sample(now - 10)
        write("aircraft.json", {"now": now, "messages": 6000, "aircraft": [plane, {"hex": "b2"}, "junk"]})
        self.board.radio.sample(now + 1)
        write("stats.json", {"last5min": {"start": now - 300, "end": now, "messages": 3000, "local": {
            "accepted": [90, 10], "strong_signals": 8, "signal": -12.3, "noise": -30, "modes": 1000, "bad": 900, "samples_dropped": 4}}})
        r = self.ask("/api/admin/radio")[1]
        five = r["periods"]["5 min"]
        self.assertEqual((r["live"], r["rate_now"], r["aircraft"], r["with_position"]), (True, 500, 2, 1))
        self.assertEqual((five["messages_per_second"], five["strong_percent"], five["repaired_percent"], five["bad_percent"]), (10, 8, 10, 90))
        self.assertEqual([d["sector"] for d in r["reach"] if d["miles"]], ["N"])
        self.assertAlmostEqual(r["farthest"], 34.5, delta=.3)
        self.assertTrue(any("gain is too high" in a for a in r["advice"]) and any("lost" in a for a in r["advice"]))
        write("stats.json", ["not", "expected"])
        self.assertEqual(self.ask("/api/admin/radio")[0], 200)


class Memories(unittest.TestCase):
    """Three combinations of styles, kept with the other choices of the admin page."""

    load = AdminPage.load

    def setUp(self):
        AdminPage.setUp(self)

    def test_a_combination_is_kept_and_used(self):
        mix = {"style": "2020s", "palette": "2", "mode": "dense", "radar_style": "1960s", "airspace_style": "1990s", "stats_style": "1970s", "stats_palette": "4"}
        self.assertEqual(self.admin.looks(), [None] * 3)
        code, found, _ = self.admin.post("look", {"slot": 2, "look": mix}, True)
        self.assertEqual((code, found["looks"]), (200, [None, mix, None]))
        self.assertEqual(self.board.cfg["look"]["style"], "classic")     # saving changes nothing on the display
        self.assertIsNone(self.admin.change(mix))
        self.assertEqual({k: self.board.cfg["look"][k] for k in mix}, mix)
        self.assertEqual(json.loads(self.store.read_text())["looks"][1], mix)
        self.assertEqual(self.admin.post("look", {"slot": 2, "look": None}, True)[1]["looks"], [None] * 3)
        for bad in ({"slot": 4, "look": mix}, {"slot": True, "look": mix}, {"slot": 1, "look": {**mix, "style": "1850s"}}, {"slot": 1, "look": "x"}, {"look": mix}):
            self.assertEqual(self.admin.post("look", bad, True)[0], 400, bad)
        self.assertEqual(self.admin.post("look", {"slot": 1, "look": mix}, False)[0], 401)

    def test_a_new_radar_style_leaves_the_airspace_alone(self):
        self.admin.change({"radar_style": "1960s"})
        self.assertEqual(self.board.cfg["look"]["airspace_style"], "match")
        self.admin.change({"airspace_style": "1990s"})
        self.admin.change({"radar_style": "2000s"})
        self.assertEqual(self.board.cfg["look"]["airspace_style"], "1990s")

    def test_the_page_offers_every_choice_once_and_shows_what_is_on_the_display(self):
        page = (ROOT / "web/admin/index.html").read_text()
        for name in look.CHOICES:
            self.assertRegex(page, rf"\b{name}\b", f"no control for {name}")
        self.assertEqual(re.findall(r"TABS = (\[.*?\]);", page), ['["Display", "DVR", "Logbook", "Radio", "Settings", "System"]'])
        found = self.admin.get("remote")
        self.assertEqual((found["palettes"], found["few"], found["most"]), (look.PALETTES, look.FEW, look.MOST))
        self.assertFalse(self.admin.get("system")["practice"])
        self.assertIsNone(self.admin.get("display"))


class Updates(unittest.TestCase):
    """A whole update against a small web server, with the system's own commands left out."""
    def setUp(self):
        import functools
        import http.server
        import shutil
        import threading
        from board import update
        self.update, self.dir = update, Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.here, self.web = self.dir / "here", self.dir / "web"
        self.web.mkdir()
        self.make(self.here, "1.0.1", "old")
        (self.here / "web/custom.css").write_text("mine")
        (self.here / "plugins").mkdir()
        (self.here / "plugins/mine.py").write_text("# mine")
        (self.here / "config.toml").write_text("mine")
        quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=str(self.web)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.up = update.Updater(self.here, f"http://127.0.0.1:{self.server.server_port}", patience=.2)
        self.up.restart = mock.Mock()
        self.works = True
        self.up.look = lambda: {"version": update.version(self.here), "status": "ok" if self.works else "starting", "screen": True}

    def make(self, folder, version, words, test="import unittest\n"):
        for name in self.update.NEEDED:
            f = folder / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(words)
        (folder / "VERSION").write_text(version + "\n")
        (folder / "web/custom.css").write_text("")
        (folder / "tests/__init__.py").write_text("")
        (folder / "tests/test_board.py").write_text(test)
        (folder / "card/undo.sh").write_text((ROOT / "card/undo.sh").read_text())

    def publish(self, version, test="import unittest\nclass T(unittest.TestCase):\n    def test(self): pass\n", damage=False, words="new"):
        import tarfile
        self.make(self.dir / version, version, words, test)
        pack = self.web / f"flight-board-{version}.tar.gz"
        with tarfile.open(pack, "w:gz") as t:
            for part in sorted((self.dir / version).iterdir()):
                t.add(part, part.name)
        sum_ = hashlib.sha256(pack.read_bytes()).hexdigest()
        (self.web / "latest.json").write_text(json.dumps({"version": version, "sha256": "0" * 64 if damage else sum_}))

    def is_old(self):
        self.assertEqual(self.update.version(self.here), "1.0.1")
        self.assertEqual((self.here / "board/__main__.py").read_text(), "old")
        for left in (".new", ".previous", ".updating", ".trial"):
            self.assertFalse((self.here / left).exists(), left)

    def test_a_new_version_takes_over_and_the_owners_files_stay(self):
        self.publish("1.0.10")   # higher than 1.0.9, though it sorts lower as text
        self.assertEqual(self.up.run()["state"], "installed")
        self.assertEqual((self.update.version(self.here), (self.here / "board/__main__.py").read_text()), ("1.0.10", "new"))
        for name in ("web/custom.css", "config.toml"):
            self.assertEqual((self.here / name).read_text(), "mine")
        self.assertTrue((self.here / "plugins/mine.py").exists())
        self.assertFalse((self.here / ".previous").exists())
        self.assertEqual(self.up.run()["state"], "current")

    def test_nothing_changes_when_a_download_is_damaged_or_fails_its_tests(self):
        self.publish("1.0.2", damage=True)
        self.assertIn("damaged", self.up.run()["message"])
        self.is_old()
        self.publish("1.0.3", test="import unittest\nclass T(unittest.TestCase):\n    def test(self): self.fail()\n")
        with self.assertLogs("board.update", "WARNING"):
            self.assertIn("did not pass", self.up.run()["message"])
        self.is_old()
        self.up.restart.assert_not_called()

    def test_a_failed_download_is_not_repeated_at_every_check(self):
        self.publish("1.0.2", damage=True)
        self.up.run()
        with mock.patch.object(self.up, "prepare", side_effect=self.update.Problem("again")) as tries:
            self.up.run()
            tries.assert_not_called()
            self.up.run(now=True)   # the button always tries
            tries.assert_called_once()
            with mock.patch.object(self.update.time, "time", return_value=time.time() + self.update.AGAIN_S + 60):
                self.up.run()
            self.assertEqual(tries.call_count, 2)

    def test_a_version_that_does_not_start_is_taken_back_and_not_tried_again(self):
        self.publish("1.0.4")
        self.up.look = lambda: {"version": self.update.version(self.here), "status": "starting" if self.update.version(self.here) == "1.0.4" else "ok"}
        self.assertEqual(self.up.run()["state"], "failed")
        self.is_old()
        before = self.up.restart.call_count
        self.assertIn("later one", self.up.run()["message"])
        self.assertEqual(self.up.restart.call_count, before)
        self.publish("1.0.5")
        self.assertEqual(self.up.run()["state"], "installed")

    def test_a_power_cut_in_the_middle_brings_the_old_version_back(self):
        import subprocess
        self.publish("1.0.6")
        self.up.prepare(self.up.latest())
        moves, real = [], Path.rename

        def cut(path, to):
            moves.append(to)
            if len(moves) == 4:
                raise KeyboardInterrupt
            return real(path, to)
        with mock.patch.object(Path, "rename", cut), self.assertRaises(KeyboardInterrupt):
            self.up.swap()
        self.assertTrue((self.here / ".updating").exists())
        subprocess.run(["sh", self.here / ".undo.sh", self.here], check=True)   # what the service does at the next start
        self.up.run(auto=False)
        self.is_old()

    def test_updates_can_wait_for_the_owner(self):
        self.publish("1.0.7")
        self.assertEqual(self.up.run(auto=False)["state"], "ready")
        self.is_old()
        self.assertEqual(self.up.run(auto=False, now=True)["state"], "installed")

    def test_only_safe_addresses_are_used(self):
        self.up.source = "http://example.com"
        self.assertIn("https", self.up.run()["message"])


class Dongles(unittest.TestCase):
    def test_every_dongle_the_library_knows_is_recognized(self):
        from board.radio import dongle
        def library(*names):
            return mock.Mock(rtlsdr_get_device_count=lambda: len(names), rtlsdr_get_device_name=lambda i: names[i])
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(dongle(d, library()))
            self.assertEqual(dongle(d, library(b"Terratec Cinergy T Stick Black (rev 1)")), "Terratec Cinergy T Stick Black (rev 1)")
            self.assertEqual(dongle(d, library(b"Generic RTL2832U OEM")), "Generic RTL2832U OEM")
            usb = Path(d, "1-1.2")
            usb.mkdir()
            for name, text in (("idVendor", "0bda"), ("idProduct", "2838"), ("manufacturer", "RTLSDRBlog"), ("product", "Blog V4")):
                (usb / name).write_text(text + "\n")
            self.assertEqual(dongle(d, library(b"Generic RTL2832U OEM")), "RTLSDRBlog Blog V4")
            with mock.patch("board.radio.librtlsdr", lambda: None):   # before the antenna software is installed
                self.assertEqual(dongle(d), "RTLSDRBlog Blog V4")


class SignIn(unittest.TestCase):
    def test_the_ssh_code_names_the_persons_account_and_hides_when_ssh_is_off(self):
        import socket
        from board import radio
        with tempfile.NamedTemporaryFile("w") as f, socket.create_server(("127.0.0.1", 0)) as door:
            f.write("root:x:0:0:root:/root:/bin/bash\nflightboard:x:995:995::/opt:/usr/sbin/nologin\nnobody:x:65534:65534::/:/usr/sbin/nologin\npat:x:1000:1000::/home/pat:/bin/bash\n")
            f.flush()
            port = door.getsockname()[1]
            self.assertEqual(radio.sign_in(f.name, port), "pat")
            door.close()
            self.assertIsNone(radio.sign_in(f.name, port))


class ReadableNames(unittest.TestCase):
    def test_an_airliner_without_a_flight_number_is_not_called_private(self):
        from board.airframes import company, unnamed
        for kind, owner, callsign, want in (("B738", "Delta Air Lines Inc", None, "commercial"), ("B738", None, None, None), ("B738", None, "N737AB", "private"),
                                            ("C172", None, None, "private"), ("C172", "Acme Airlines LLC", None, "private")):
            self.assertEqual(unnamed({"type": kind, "owner": owner, "callsign": callsign}), want)
        self.assertEqual(company("DELTA AIR LINES INC", False), "Delta Air Lines")

    def test_long_and_shouted_names_are_tidied(self):
        from board.pictures import tidy
        for before, after in (("BOMBARDIER CRJ900", "Bombardier CRJ900"), ("Raytheon Aircraft Company Premier IA", "Raytheon Premier IA"),
                              ("Hawker Beechcraft Corp Hawker 400XP", "Hawker 400XP"), ("EMBRAER EMB-550 Praetor 600", "Embraer Praetor 600"),
                              ("Gulfstream Aerospace GVIII-G700", "Gulfstream G700"), ("DAHER-SOCATA TBM 850", "Daher-Socata TBM 850"),
                              ("PIPER PA-46-500TP", "Piper PA-46-500TP"), ("Boeing 737 MAX 8", "Boeing 737 MAX 8"), ("ATR 72", "ATR 72"), ("KING AIR 350", "King Air 350"), (None, None)):
            self.assertEqual(tidy(before), after)


class TheStatusPanel(unittest.TestCase):
    def setUp(self):
        cfg = placed_config()
        cfg["data"]["source"] = "demo"
        self.board = Board(cfg, ":memory:", "/nonexistent")

    def test_it_counts_what_is_heard_and_what_is_new(self):
        self.assertEqual((self.board.panel()["tracking"], self.board.panel()["latest_type"]), (0, None))
        self.board.step()
        self.assertEqual(self.board.panel()["tracking"], len(self.board.feed.heard))
        now = time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1))   # midday, so that all three are on one day
        for hexid, kind, name, at in (("A1", "B712", "Boeing 717", now - 9000), ("A2", "A20N", "Airbus A320neo", now - 1800), ("A3", "B712", "Boeing 717", now - 60)):
            self.board.logbook.db.execute("INSERT INTO aircraft (hex, type, type_name, first_seen) VALUES (?,?,?,?)", (hexid, kind, name, at))
        found = self.board.logbook.recent(now)
        self.assertEqual((found["new_types"], found["latest_type"]["name"]), (2, "Airbus A320neo"))   # another 717 is not a new type

    def test_it_counts_flights_of_the_home_airport_now_and_in_a_day(self):
        book, now = self.board.logbook, time.time()
        def end(code, city, country="us"):
            return {"code": code, "city": city, "country": country}
        def craft(hexid, kind, a=None, z=None):
            return {"hex": hexid, "registration": "N" + hexid, "type": "B738", "kind": kind, "flight": "X " + hexid, "route": a and {"origin": a, "destination": z}}
        atl, pdk, sea, mex = end("ATL", "Atlanta"), end("PDK", "Atlanta"), end("SEA", "Seattle"), end("MEX", "Mexico City", "mx")
        gone = [craft("A00001", "commercial", sea, atl), craft("A00002", "commercial", atl, mex), craft("A00003", "private", sea, pdk)]
        here = [craft("A00004", "commercial", mex, atl), craft("A00005", "private")]
        for ago, some in ((90000, [craft("A00009", "commercial", sea, atl)]), (4000, gone), (0, here)):
            for i in range(6):
                book.see(some, now - ago - 6 + i)
        home = ("ATL", "KATL")   # nothing is saved for these counts: flights heard now are added from memory
        self.assertEqual(book.tally(home, "Atlanta", now=now), {"arrivals": 2, "departures": 1, "international": 2, "commercial": 3, "private": 2})
        self.assertEqual(book.tally(home, "Atlanta", {"A00004", "A00005"}), {"arrivals": 1, "departures": 0, "international": 1, "commercial": 1, "private": 1})
        book.flush(0)
        self.assertEqual(book.tally(home, "Atlanta", now=now)["commercial"], 3)   # saved and in memory, but counted once
        book.db.execute("UPDATE visits SET origin_code=NULL, destination_code=NULL WHERE hex='A00001'")   # from before codes were kept
        self.assertEqual(book.tally(home, "Atlanta", now=now)["arrivals"], 2)

    def test_a_day_never_counts_less_than_this_moment(self):
        self.assertEqual(self.board.panel()["counts"][-1][1:], ["0 / 0", "0 / 0"])
        for _ in range(5):
            self.board.step()
        _, now, day = self.board.panel()["counts"][-1]
        self.assertNotEqual(now, "0 / 0")
        self.assertEqual(now, day)

    def test_the_counts_name_the_home_airport_only_if_there_is_one(self):
        names = lambda: [name for name, _, _ in self.board.panel()["counts"]]
        self.board.mine = []
        self.assertEqual(names(), ["International", "Commercial / private"])
        self.board.mine = [{"code": "ATL", "state": "looking"}, {"code": "PDK", "state": "looking"}]
        self.assertEqual(names(), ["ATL arrivals", "ATL departures", "International", "Commercial / private"])

    def test_codes_appear_only_when_phones_can_reach_the_board(self):
        self.board.admin.where = (time.time() + 999, ("flightpi.local", "192.168.1.20"))
        self.board.cfg["server"]["host"] = "127.0.0.1"
        self.assertIsNone(self.board.panel()["codes"])
        self.board.cfg["server"].update(host="0.0.0.0", port=8090)
        self.assertEqual(self.board.panel()["codes"], {"admin": "http://192.168.1.20:8090/admin", "live": "http://192.168.1.20:8090/"})
        self.board.admin.where = (time.time() + 999, ("flightpi.local", None))   # no network yet
        self.assertIsNone(self.board.panel()["codes"])

    def test_qr_codes_match_one_that_a_phone_scanner_read(self):
        from board import qr
        m = qr.matrix("http://192.168.1.20:8090/admin")
        dots = "".join(str(int(v)) for line in m for v in line)
        self.assertEqual((len(m), hashlib.sha256(dots.encode()).hexdigest()[:16]), (25, "107051068991b47c"))
        self.assertIsNone(qr.matrix("x" * 79))


class WhoFliesIt(unittest.TestCase):
    ROWS = """A9809E;N711JT;E55P;00;EMBRAER EMB-505 Phenom 300;2022;GUARDIAN AIR LLC;
A814A2;N62HQ;BE30;00;BEECH 300 Super King Air;1997;GREEN AND WHITE AIR LLC;
AE1460;06-6162;C17;10;Boeing C-17A Globemaster III;;;
AE0001;84-0151;BE20;10;BEECH 200 Super King Air;;;
A00001;N142SP;AS50;00;AIRBUS H125;2010;GEORGIA STATE PATROL;
A00002;N367PD;H500;00;MD 500;2001;CITY OF ATLANTA;
A00003;N1CP;C172;00;CESSNA 172;2001;CIVIL AIR PATROL INC;
A00004;N1AB;C172;00;CESSNA 172;1979;DOE JANE A;
A00005;N2AB;E55P;0001;EMBRAER EMB-505 Phenom 300;2019;QUIET AIR LLC;
"""
    TYPES = {"E55P": ["EMBRAER Phenom 300", "L2J", "M"], "YK11": ["YAKOVLEV Yak-11", "L1P", "L"], "BE30": ["BEECH 300", "L2T", "L"], "B350": ["BEECH 350", "L2T", "L"],
             "C17": ["BOEING C-17", "L4J", "H"], "BE20": ["BEECH 200", "L2T", "L"], "C172": ["CESSNA 172", "L1P", "L"], "AS50": ["AIRBUS H125", "H1T", "L"],
             "H500": ["MD 500", "H1T", "L"]}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.frames = Airframes(Path(temp.name) / "airframes.sqlite", online=False)
        self.assertIsNone(self.frames.get("A9809E"))        # nothing downloaded yet
        self.frames.load(gzip.compress(self.ROWS.encode()), json.dumps(self.TYPES).encode())
        self.look = lookup.Lookup(":memory:", online=False, frames=self.frames)
        self.pictures = Pictures(ROOT / "web" / "art")

    def see(self, hexid, callsign=None, **kw):
        p = plane(hexid, 3, **{"altitude": 9000, "speed": 200, "type": None, "registration": None, "category": None, **kw})
        p["callsign"] = callsign
        return self.pictures.describe(self.look.describe(p))

    def test_a_jet_is_not_called_a_propeller_trainer(self):
        self.look.cache.put("type:A9809E", {"type": "YK11", "registration": "N711JT", "model": "LET Yak-11 C-11"}, 99)
        p = self.see("A9809E", altitude=41000)
        self.assertEqual((p["type"], p["year"], p["kind"], p["airline"]), ("E55P", 2022, "private", "Guardian Air LLC"))
        self.look.cache.put("type:A814A2", {"type": "B350", "registration": "N62HQ", "model": "King Air 350"}, 99)
        self.assertEqual(self.see("A814A2")["type"], "B350")   # the same kind of airplane: the closer answer stays

    def test_military_aircraft_have_their_own_names(self):
        p = self.see("AE1460", "RCH871")
        self.assertEqual((p["kind"], p["type_name"], p["airline"], p["flight"], p["route"]), ("military", "C-17 Globemaster III", "US Air Force", "RCH871", None))
        self.assertEqual(self.see("AE0001", "PAT12")["type_name"], "C-12 Huron")
        self.assertEqual(self.see("AE0001", "PAT12")["airline"], "US Army")
        self.assertEqual(self.see("AE9999")["kind"], "military")   # unlisted, but the ID is from the military block

    def test_police_private_and_commercial(self):
        self.assertEqual([self.see(h)["kind"] for h in ("A00001", "A00002", "A00003")], ["police", "police", "private"])
        self.assertEqual(self.see("A00001")["shape"], "helicopter")
        self.assertEqual(self.see("ABCDEF", "DAL12")["kind"], "commercial")
        self.assertEqual(self.see("ABCDEF", "EJA453")["flight"], "EJA453")
        self.assertEqual(self.see("ABCDEF", "EJA453")["kind"], "private")

    def test_private_people_and_privacy_requests_are_not_named(self):
        self.assertIsNone(self.see("A00004", "N1AB")["airline"])
        self.assertIsNone(self.see("A00005", "N2AB")["airline"])

    def test_a_bad_download_keeps_the_old_database(self):
        with self.assertRaises(Exception):
            self.frames.load(b"<html>not found</html>", b"{}")
        self.assertEqual(self.frames.get("A9809E")["type"], "E55P")


class TheLogbook(unittest.TestCase):
    def test_stats_fill_the_screen_in_every_style_and_need_no_radio(self):
        from board.direct import Canvas, Screen, contrast
        book, now = Logbook(":memory:"), time.time()
        empty = book.day(now)
        for i in range(12):
            book.db.execute("INSERT INTO visits (hex, start, end, closest, farthest) VALUES (?,?,?,1,2)", (f"A{i}", now - 7200, now))
            book.db.execute("INSERT INTO aircraft (hex, kind, type, type_name, airline, first_seen) VALUES (?,'commercial',?,'Bombardier Challenger 350','Sun Country Airlines',?)", (f"A{i}", f"T{i}", now))
        from PIL import Image, ImageDraw
        from board.direct import block
        d = ImageDraw.Draw(Image.new("RGB", (80, 80)))
        for wide in range(40):
            for tall in range(40):
                block(d, (5.4, 5.4, 5.4 + wide / 2, 5.4 + tall / 2), 8, (255, 0, 0), (False, True, True, False))   # one next to hundreds is a very short bar
        for w, h in ((1280, 720), (720, 1280)):
            for style in look.CHOICES["style"][1]:
                screen = Screen(Canvas(w, h), ROOT / "web")
                for day in (book.day(now), empty):
                    screen.update({"rows": [], "extra": 0, "status": "no_data", "source": "demo", "radius_mi": 12, "look": look.tidy({"style": style, "view": "stats"}), "night": False,
                                   "view": "stats", "day": day}, "10:00 AM", "Saturday")
                    self.assertEqual(screen.shown["all"], repr(day))
                self.assertGreaterEqual(contrast(screen.painter.mark, screen.painter.bg), 3, style)

    def test_every_shape_a_browser_asks_for_is_drawn_to_fit(self):
        from board.direct import Pictured
        for shape in ("tall", "tablet", "phone"):
            self.assertIn(f'"{shape}"', (ROOT / "web" / "board.js").read_text())
            w, h = Pictured.SIZES[shape]
            self.assertGreater(h, w)

    def test_an_upright_logbook_shows_every_word_and_no_columns_overlap(self):
        from board.direct import Canvas, Screen
        cells = ["Bombardier Challenger 350", "Sep 30, 2015", "Dec 26, 2026", "Today, 10:42 AM", "1,045", "2,108"]
        listing = {"title": "Logbook", "note": "1 to 8 of 96 types", "heads": ["Aircraft type", "First flew", "First intercept", "Latest intercept", "Aircraft", "Intercepts"],
                   "rows": [pages.row({}, cells)] * 8}
        one = {**listing, "picture": "art/C172.webp", "shape": "prop", "facts": [("Type first flew", "September 30, 2015")] * 12, "heads": ["Intercept", "Flight", "Route", "Closest"],
               "rows": [pages.row({}, ["Today, 10:42 AM", "DL 2802", "Nashville to Atlanta", "1.2 mi"])] * 4}
        for w, h in ((1200, 1920), (720, 1280)):
            for page in (listing, one):
                painter, said = Screen(Canvas(w, h), ROOT / "web"), []
                painter.update({"rows": [], "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "look": look.tidy({}), "night": False}, "10:00 AM", "Saturday")
                painter = painter.painter
                write = painter.text
                def text(d, x, y, words, px, *more, **how):
                    box = d.textbbox((x, y), str(words), font=painter.font(px, how.get("bold", len(more) > 1 and more[1])), anchor=how.get("anchor", "ls"))
                    said.append((str(words), box, how.get("width", more[2] if len(more) > 2 else None)))
                    return write(d, x, y, words, px, *more, **how)
                painter.text = text
                im = painter.logbook(page)
                painter.text = write
                for i, (words, box, room) in enumerate(said):
                    self.assertTrue(0 <= box[0] and box[2] <= im.width and box[3] <= im.height, (words, box))
                    self.assertTrue(room is None or box[2] - box[0] <= room + 1, words)
                    for other, b, _ in said[:i]:
                        self.assertFalse(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3], (words, other))

    def test_the_last_24_hours_for_the_graphs(self):
        book, now = Logbook(":memory:"), datetime(2026, 7, 4, 15, 20).timestamp()
        def seen(hexid, start, end, kind="commercial", type="B738", name="Boeing 737-800"):   # hours ago
            book.db.execute("INSERT INTO visits (hex, start, end) VALUES (?,?,?)", (hexid, now - start * 3600, now - end * 3600))
            book.db.execute("INSERT OR IGNORE INTO aircraft (hex, kind, type, type_name) VALUES (?,?,?,?)", (hexid, kind, type, name))
        self.assertEqual(([h["aircraft"] for h in book.day(now)["hours"]], book.day(now)["top"]), ([None] * 24, []))
        seen("OLD", 26, 25)                       # before the 24 hours: in nothing but the start of history
        seen("A", 1.1, .1); seen("A", 5, 4.9)     # over the change of the hour, and once more earlier
        seen("B", .2, .1)
        seen("C", 2.1, 2.05, "police", "EC35", "Airbus H135")
        seen("D", 2.1, 2.05, None, None, None)
        d = book.day(now)
        self.assertEqual([h["hour"] for h in d["hours"]], [*range(16, 24), *range(0, 16)])
        self.assertEqual([h["aircraft"] for h in d["hours"]][-6:], [1, 0, 0, 2, 1, 2])
        self.assertEqual((d["aircraft"], d["kinds"], d["no_kind"], d["no_model"]), (4, {"commercial": 2, "private": 0, "military": 0, "police": 1}, 1, 1))
        self.assertEqual(d["top"], [{"name": "Boeing 737-800", "aircraft": 2}, {"name": "Airbus H135", "aircraft": 1}])
        self.assertEqual((d["total"], d["new"], d["closest"], d["countries"], d["top_airlines"]), (5, 0, None, 0, []))
        book.db.execute("UPDATE visits SET closest = 2.5, farthest = 40, flight = 'DL 1', origin_country = 'us', destination_country = 'jp' WHERE hex = 'B'")
        book.db.execute("UPDATE visits SET closest = .1, farthest = 90 WHERE hex = 'OLD'")
        book.db.execute("UPDATE aircraft SET airline = 'Delta Air Lines', first_seen = ? WHERE hex = 'B'", (now - 60,))
        d = book.day(now)
        self.assertEqual((d["closest"], d["farthest"]["miles"], d["countries"], d["new"]), ({"miles": 2.5, "name": "DL 1"}, 40, 2, 1))
        self.assertEqual((d["continents"]["Asia"], sum(d["continents"].values()), d["no_destination"]), (1, 1, 3))
        self.assertEqual(set(COUNTRIES) - set(CONTINENT), {"aq", "bv"})
        self.assertEqual(len(CONTINENT), sum(len(c.split()) for c in CONTINENTS.values()))   # none is on two continents
        self.assertEqual((d["airlines"], d["top_airlines"]), (1, [{"name": "Delta Air Lines", "aircraft": 1}]))
        for i in range(12):
            seen(f"M{i}", 1, .9, "private", f"T{i:02}", None)
        self.assertEqual((len(book.day(now)["top"]), book.day(now)["models"], book.day(now)["top"][2]["name"]), (10, 14, "T00"))
        young = Logbook(":memory:")
        young.db.execute("INSERT INTO visits (hex, start, end) VALUES ('A', ?, ?)", (now - 7200, now - 7100))
        self.assertEqual([h["aircraft"] for h in young.day(now)["hours"]][-4:], [None, 1, 0, 0])

    T0 = 1_798_300_000

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "log" / "aircraft.sqlite"
        self.book = Logbook(self.path)

    def hear(self, at, hexid="A1", seconds=20, book=None, **kw):
        p = {"hex": hexid, "registration": "N991AT", "type": "B712", "type_name": "Boeing 717-200", "airline": "Delta Air Lines",
             "flight": "DL 2999", "distance": 9.0, "altitude": 12000, "signal": -20.0, "ground": False, **kw}
        for t in range(seconds):
            (book or self.book).see([p], self.T0 + at + t)

    def test_nothing_is_new_until_there_is_a_day_of_history(self):
        self.hear(0)
        self.assertFalse(self.book.is_new("A1"))       # on the first day everything would be
        self.hear(90000)
        self.hear(90000, hexid="A2")
        self.assertEqual((self.book.is_new("A1"), self.book.is_new("A2")), (False, True))

    def test_the_pill_is_for_new_types_not_for_every_new_aircraft(self):
        self.book.settled = True
        self.hear(0)
        self.assertTrue(self.book.is_new_type("A1"))
        self.hear(60)                                  # still new while the visit that brought it goes on
        self.hear(60, hexid="A2")
        self.hear(60, hexid="A3", type="B2", type_name="Northrop B-2")
        self.hear(60, hexid="A4", type=None, type_name=None)
        self.assertEqual([self.book.is_new_type(h) for h in ("A1", "A2", "A3", "A4")], [True, False, True, False])
        self.assertTrue(self.book.is_new("A2"))        # the logbook itself still knows

    def test_visits_are_counted_and_only_the_first_is_new(self):
        self.book.settled = True
        self.hear(0, distance=11)
        self.hear(600, distance=4, altitude=5000)          # the same visit: under 30 minutes of silence
        self.assertTrue(self.book.is_new("A1"))
        self.hear(9000, distance=30, flight="DL 12")
        self.assertFalse(self.book.is_new("A1"))
        a = self.book.one("A1")
        self.assertEqual((a["visits"], a["closest"], a["farthest"], a["lowest"], a["flight"]), (2, 4, 30, 5000, "DL 12"))
        self.assertEqual((a["first_seen"], a["last_seen"]), (self.T0, self.T0 + 9015))
        self.assertEqual([v["flight"] for v in a["log"]], ["DL 12", "DL 2999"])

    def test_a_restart_neither_loses_nor_doubles_a_visit(self):
        self.hear(0)
        again = Logbook(self.path)
        again.settled = True
        self.hear(100, book=again)
        self.assertTrue(again.is_new("A1"))
        self.assertEqual(again.one("A1")["visits"], 1)
        self.hear(90000, book=Logbook(self.path))
        self.assertEqual(again.one("A1")["visits"], 2)

    def test_stray_messages_and_nameless_signals_are_not_logged(self):
        self.hear(0, hexid="BAD", seconds=1)
        self.hear(0, hexid="NONAME", registration=None, type=None, type_name=None, flight=None, airline=None)
        self.assertEqual(self.book.aircraft()["total"], 0)

    def test_countries_gather_the_flights_that_go_there(self):
        us, gb = {"code": "ATL", "city": "Atlanta", "country": "us"}, {"code": "LHR", "city": "London", "country": "gb"}
        fly = lambda hexid, a, b, at: [self.book.see([plane(hex=hexid, callsign=hexid, type="B763", type_name="Boeing 767-300", airline="Delta Air Lines",
                                                            flight=hexid, distance=9, route={"origin": a, "destination": b})], at + i) for i in range(4)]
        now = time.time()
        fly("C1", us, gb, now - 90000); fly("C1", gb, us, now - 80000); fly("C2", us, {**us, "city": "Nashville"}, now - 100)
        self.book.saved = 0; self.book.flush()
        found = {c["name"]: c for c in self.book.countries()["rows"]}
        self.assertEqual({n: (c["visits"], c["aircraft"], c["cities"]) for n, c in found.items()}, {"United Kingdom": (2, 1, 1), "United States": (3, 2, 1)})
        self.assertEqual([c["id"] for c in self.book.countries("king")["rows"]], ["gb"])
        self.assertEqual(self.book.stats()["countries"], 2)
        one = self.book.one_country("gb")
        self.assertEqual((one["towns"][0]["city"], len(one["log"]), one["days"] >= 1), ("London", 2, True))
        self.assertIsNone(self.book.one_country("fr"))
        drawn = [pages.page(self.book, {"view": "countries", "words": "", "sort": "name", "only_new": False, "offset": 0, "id": v}, 8) for v in (None, "gb", "fr")]
        self.assertEqual((drawn[0]["note"], drawn[1]["title"], drawn[2]["title"]), ("1 to 2 of 2 countries", "United Kingdom", "Logbook"))
        try:
            from board.direct import Painter
        except ImportError:
            self.skipTest("Pillow is not installed")
        painter = Painter((1280, 720), ROOT / "web")
        for page in drawn:
            self.assertEqual(painter.logbook(page).size[0], 1280)

    def test_an_older_logbook_gains_countries(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, hex TEXT, flight TEXT, origin TEXT, destination TEXT, start REAL, end REAL, closest REAL, farthest REAL, lowest INTEGER)")
            db.execute("INSERT INTO visits (hex, flight, origin, destination, start, end) VALUES ('A1','DL 1','Atlanta','London',1,2)")
            db.commit(); db.close()
            book = Logbook(path)
            self.assertEqual((book.countries()["total"], len(book.one("A1") or [])), (0, 0))
            self.assertEqual(book.db.execute("SELECT origin, origin_country FROM visits").fetchone()[:], ("Atlanta", None))

    def test_types_gather_their_aircraft(self):
        self.hear(0)
        self.hear(100, hexid="A2", registration="N2", distance=2)
        self.hear(9000)
        self.hear(9100, hexid="C1", registration="N3", type="ZZZZ", type_name="Mystery", airline=None, flight="N3")
        t = self.book.one_type("B712")
        self.assertEqual((t["aircraft"], t["visits"], t["closest"], t["first_flew"]), (2, 3, 2, "1998-09-02"))
        self.assertEqual((t["first"]["flight"], t["most"]["visits"], t["by_airline"][0]["visits"]), ("DL 2999", 2, 3))
        self.assertIn(("Type first flew", "September 2, 1998"), pages.kind_facts(t))
        self.assertIsNone(self.book.one_type("ZZZZ")["first_flew"])
        self.assertEqual([r["type"] for r in self.book.types(sort="visits")["rows"]], ["B712", "ZZZZ"])
        s = self.book.stats()
        self.assertEqual((s["aircraft"], s["types"], s["visits"], s["top_type"]["name"]), (3, 2, 4, "Boeing 717-200"))

    def test_search_takes_any_text_safely(self):
        self.hear(0)
        self.assertEqual(self.book.aircraft("delta 717")["total"], 1)
        for words in ("%", "_", "'; DROP TABLE aircraft; --", "\\"):
            self.assertEqual(self.book.aircraft(words)["total"], 0)
        self.assertEqual(self.book.aircraft(sort="nonsense; --")["total"], 1)

    def test_every_page_can_be_drawn(self):
        try:
            from board.direct import Painter
        except ImportError:
            self.skipTest("Pillow is not installed")
        self.hear(0, registration="N" + "W" * 60)
        painter = Painter((1280, 720), ROOT / "web")
        for v in ({"id": None}, {"id": None, "view": "types"}, {"id": "A1"}, {"id": "B712", "view": "types"}, {"id": "gone"}, {"words": "zzz", "id": None}):
            v = {"view": "aircraft", "words": "", "sort": "recent", "only_new": False, "offset": 0, **v}
            self.assertEqual(painter.logbook(pages.page(self.book, v, 8)).size, (1280, 619))


class TheRadar(unittest.TestCase):
    HOME = {"lat": 33.6407, "lon": -84.4277}

    def setUp(self):
        from board.radar import Radar
        self.radar, self.look = Radar(self.HOME), look.tidy({})

    def craft(self, north=10, **more):
        return plane(**{"hex": "A1", "callsign": "DAL1", "ground": False, "lat": self.HOME["lat"] + north / 69.05, "lon": self.HOME["lon"], "altitude": 9000, "rate": 0, "speed": 300, "track": 90, "type": "B712", **more})

    def test_everything_with_a_position_is_placed_and_the_rest_is_counted(self):
        self.radar.note([self.craft(), self.craft(hex="A2", lat=None, lon=None), self.craft(hex="A3", ground=True)], 100)
        r = self.radar.report(self.look, 5, 100)
        self.assertEqual((len(r["targets"]), r["unplaced"]), (1, 4))
        self.assertAlmostEqual(r["targets"][0]["distance"], 10, delta=.1)
        self.assertAlmostEqual(r["targets"][0]["bearing"] % 360, 0, delta=.1)
        self.radar.note([], 100 + 31)
        self.assertEqual(self.radar.report(self.look, 0, 131)["targets"], [])

    def test_a_long_note_under_the_list_stays_inside_the_panel(self):
        from unittest import mock
        from board import demo, scope
        said, real = [], scope.wide
        r = {**demo.radar().report(self.look, 0, time.time()), "unplaced": 12, "more": 30, "replay": {"say": "Replay of DAL2802: Dec 26, 10:15:30 PM, 15 times speed"}}
        for size in ((1600, 760), (900, 1400)):
            view = scope.Scope(*size, self.look)
            view.state = r
            with mock.patch.object(scope.ImageDraw.ImageDraw, "text", autospec=True, side_effect=lambda d, xy, words, **k: said.append((xy[0] + k["font"].getlength(words), d.im.size[0], words))):
                view.list()
        notes = [n for n in said if n[2].startswith("Replay of")]
        self.assertEqual(len(notes), 2)
        for end, room, words in notes:
            self.assertLessEqual(end, room, words)

    def test_aircraft_linger_and_the_nearest_are_drawn(self):
        from board.radar import Radar
        crowd = lambda n: [self.craft(i + 1, hex=f"A{i}") for i in range(n)]
        self.radar.note(crowd(30), 0)
        r = self.radar.report(self.look, 30, 0)
        self.assertEqual((len(r["targets"]), r["more"], r["unplaced"], r["targets"][0]["hex"]), (25, 5, 0, "A0"))
        self.radar.note([], 29)
        self.assertEqual(len(self.radar.report(self.look, 0, 29)["targets"]), 25)
        few = Radar(self.HOME, {"keep_s": 10, "flights": 3})
        few.note(crowd(5), 0)
        self.assertEqual(len(few.report(self.look, 5, 0)["targets"]), 3)
        few.note([self.craft(1, hex="A0", lat=None, lon=None)], 9)   # still heard, without a position
        few.note([], 15)
        self.assertEqual([t["hex"] for t in few.report(self.look, 0, 15)["targets"]], ["A0"])

    def test_the_radar_settings_reach_a_running_board(self):
        from board.__main__ import check_setting
        self.assertEqual(check_setting("radar_seconds", "60"), (60, None))
        self.assertIsNotNone(check_setting("radar_flights", "0")[1])
        board = Board(placed_config(), ":memory:")
        cfg = placed_config()
        cfg["radar"] = {"keep_s": 60, "flights": 40}
        board.configure(cfg)
        self.assertEqual(board.scope.rules, {"keep_s": 60, "flights": 40})

    def test_the_range_grows_at_once_and_shrinks_slowly(self):
        at = lambda miles, now: (self.radar.note([self.craft(miles)], now), self.radar.report(self.look, 1, now)["range"])[1]
        self.assertEqual([at(20, 0), at(80, 1), at(20, 2), at(20, 40), at(20, 60)], [25, 100, 100, 100, 25])
        self.assertEqual(self.radar.report({**self.look, "radar_range": "150"}, 1, 61)["range"], 150)

    def test_north_is_up_and_east_is_right(self):
        from board.radar import where
        self.assertEqual([round(v) for v in where(10, 0, 1) + where(10, 90, 1)], [0, -10, 10, 0])

    def test_views_take_turns(self):
        turns = {**self.look, "view": "turns"}
        self.assertEqual([look.view_now(turns, t) for t in (0, 60, 120, 180)], ["list", "radar", "airspace", "list"])
        self.assertEqual(look.view_now({**self.look, "view": "radar"}, 5), "radar")

    def scope(self):
        try:
            from board import scope
        except ImportError:
            self.skipTest("Pillow is not installed")
        return scope

    def test_every_choice_has_a_sample_picture(self):
        have = {f.stem for f in (Path(__file__).parent.parent / "web/admin/styles").glob("*.webp")}
        want = {f"{kind}{s}-{i + 1}" for s, names in look.PALETTES.items() for i in range(len(names)) for kind in ("", "stats-")}
        want |= {f"{kind}-{e}" for e in look.ERAS for kind in ("radar", "airspace")} | {f"{e}-{m}" for e in look.ERAS for m in ("elegant", "dense")}
        self.assertEqual(want - have, set())

    def test_stats_draw_in_every_color(self):
        self.scope()
        from board import direct
        for style, names in look.PALETTES.items():
            for i in range(len(names)):
                painter = direct.Painter((480, 300), Path("web"), look.tidy({"style": style, "palette": str(i + 1)}), view="stats")
                self.assertEqual(painter.stats(demo.day(1766768400)).width, 480)

    def test_every_skin_draws_both_views(self):
        scope = self.scope()
        for era in scope.SKINS:
            for kind in ("radar", "airspace"):
                for size in ((640, 340), (340, 560)):
                    wear = look.tidy({"radar_style": era, "screen": "landscape"})
                    live = scope.Live(kind, *size, wear)
                    self.radar.note([self.craft(), self.craft(-9, hex="A2", track=None, altitude=None, speed=None, rate=None, type=None)], 100)
                    live.take(self.radar.report(wear, 2, 100), 100)
                    self.assertEqual(live.whole(100).size, size)

    def test_altitude_lifts_an_aircraft_in_the_airspace(self):
        scope = self.scope()
        air = scope.Airspace(1000, 600, self.look)
        air.state = {"range": 50}
        low, high = air.at(10, 45, 0), air.at(10, 45, 40000)
        self.assertEqual(low[0], high[0])
        self.assertGreater(low[1] - high[1], 100)
        self.assertGreater(air.at(50, 90, 0)[0], air.at(0, 0, 0)[0])   # east is right when looking north
        self.assertGreater(air.at(0, 0, 0)[1], air.at(50, 0, 0)[1])    # and north is at the back

    def test_every_map_is_north_up(self):
        """The owner wants no map that turns, also for a board that once had the 3D airspace looking another way."""
        scope = self.scope()
        from board import fieldview, surprise
        chance, looks = surprise.Surprise(), [self.look, look.tidy({"airspace_facing": "135"})]
        for i in range(30):
            chance.next(i, (1, 2))
            looks.append(chance.wear(look.tidy({"view": "surprise"})))
        self.assertFalse([k for k in look.CHOICES if "facing" in k])
        for wear in looks:
            for size in ((1000, 600), (600, 1000)):
                air, dish, field = scope.Airspace(*size, wear), scope.Scope(*size, wear), fieldview.Field(*size, wear)
                air.state = dish.state = {"range": 50, "middle": (33.64, -84.43)}
                field.state = {"range": 10, "middle": (33.64, -84.43)}
                for way in (lambda b: air.at(30, b, 0), lambda b: dish.spot(30, b), lambda b: field.spot(5, b)):
                    north, east = way(0), way(90)
                    south, west = way(180), way(270)
                    self.assertAlmostEqual(north[0], south[0], delta=1)
                    self.assertLess(north[1], south[1])
                    self.assertLess(west[0], east[0])
                    self.assertAlmostEqual(west[1], east[1], delta=1)

    def test_planes_fly_level_and_face_the_way_they_go(self):
        scope = self.scope()
        from unittest.mock import patch
        air = scope.Airspace(1000, 600, self.look)
        with patch.object(scope, "aircraft", lambda picture, length, right: right):
            for track in range(0, 360, 5):
                if abs((track + 90) % 180 - 90) <= scope.STRAIGHT:
                    continue   # straight away or toward us: either side is right
                points = []
                air.lying(type("Pen", (), {"polygon": lambda self, p, fill: points.extend(p)})(), 0, 0, track, 0, 1, scope.ARROW)
                right = air.art({"hex": "A", "track": track, "rate": 2000, "picture": "x"})
                self.assertEqual(right, points[0][0] > points[2][0], track)   # the same side as the arrow on the ground
            for start, side in ((90, True), (270, False)):   # flying straight away, it doesn't flip back and forth
                air.art({"hex": "B", "track": start, "picture": "x"})
                self.assertEqual({air.art({"hex": "B", "track": n % 360, "picture": "x"}) for n in (-3, 2, 0, 5, -6)}, {side})
        from board.livery import nose_low
        self.assertGreater(nose_low("B738-SWA"), .05)    # each picture is brought level by its own angle
        self.assertLess(nose_low("B738-UAL"), 0)
        left, right = (scope.aircraft("art/C172.webp", 160, way) for way in (False, True))
        self.assertEqual(left.size, right.size)

    def test_a_far_aircraft_waits_on_the_edge(self):
        self.scope()
        self.radar.note([self.craft(n, hex=f"A{n}") for n in (5, 10, 15, 20, 90)], 0)
        r = self.radar.report(self.look, 5, 0)
        self.assertEqual((r["range"], [t["edge"] for t in r["targets"]]), (25, [False] * 4 + [True]))
        fixed = self.radar.report({**self.look, "radar_range": "25"}, 5, 0)
        self.assertFalse(any(t["edge"] for t in fixed["targets"]))
        from board import scope
        air = scope.Airspace(1000, 600, self.look)
        air.state = r
        self.assertEqual(round(air.away(r["targets"][-1])), 25)
        self.assertEqual(air.lines(r["targets"][-1])[1], "90 mi")

    def test_labels_stay_where_they_are(self):
        scope = self.scope()
        air = scope.Airspace(1900, 1030, self.look)
        for step in range(8):   # a tight group flying north together, taking turns at being the nearest
            self.radar.note([self.craft(10 + n * .4 + step * .3 + (n + step) % 3 * .3, hex=f"A{n}", callsign=f"DAL{n}", altitude=30000 + n * 900) for n in range(8)], step)
            air.state, was = self.radar.report({**self.look, "radar_range": "25"}, 8, step), dict(air.sides)
            air.scene()
            moved = sum(air.sides[k] != v for k, v in was.items())
            self.assertLessEqual(moved, 1, step)

    def test_soft_colors_have_no_bands_on_a_16_bit_screen(self):
        scope = self.scope()
        from PIL import Image
        few = scope.blended(Image.new("RGB", (40, 24), (12, 12, 12))).getdata()   # a shade between two that the screen has
        for channel, step in ((0, 8), (1, 4), (2, 8)):
            seen = [p[channel] // step * step for p in few]
            self.assertAlmostEqual(sum(seen) / len(seen), 12, delta=.6)
        self.assertEqual({tuple(v >> n for v, n in zip(p, (3, 2, 3))) for p in scope.blended(Image.new("RGB", (16, 16))).getdata()}, {(0, 0, 0)})
        self.radar.note([self.craft(20)], 0)
        state = self.radar.report(self.look, 1, 0)
        for kind in ("airspace", "radar"):
            plain, few = (scope.make(kind, 640, 400, self.look, state, state["targets"], n) for n in (False, True))
            name = "whole" if kind == "airspace" else "lit"
            self.assertNotEqual(plain[name].tobytes(), few[name].tobytes())

    def test_aircraft_in_the_airspace_are_all_large(self):
        scope = self.scope()
        air = scope.Airspace(1920, 1032, self.look)
        air.state = {"range": 50}
        sizes = []
        for distance in (2, 49):
            for bearing in (0, 180):
                for track in range(0, 360, 15):
                    art = air.art({"hex": "A", "track": track, "bearing": bearing, "distance": distance, "rate": 0, "picture": "art/B738-SWA.webp"})
                    sizes.append(max(art.size) / air.u)
        self.assertEqual(len(set(sizes)), 1)
        self.assertGreater(sizes[0], 120)

    def test_airport_codes_keep_clear_of_other_words(self):
        scope = self.scope()
        from unittest.mock import patch
        self.radar.note([self.craft(20)], 0)
        look = {**self.look, "radar_range": "50"}
        for kind in (scope.Airspace, scope.Scope):
            view = kind(1920, 1032, look)
            view.state = self.radar.report(look, 1, 0)
            view.state["places"] = [{"code": "ATL", "distance": 25.2, "bearing": 180}, {"code": "PDK", "distance": 25, "bearing": 0}]
            boxes, real = [], view.code
            with patch.object(view, "code", lambda *a: boxes.append(real(*a)) or boxes[-1]):
                view.scene() if kind is scope.Airspace else view.scenes(view.state["targets"])
            self.assertTrue(boxes)
            for box in boxes:
                for o in view.marks[50]:
                    self.assertFalse(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3], (kind.__name__, box, o))

    def test_every_tilt_leaves_room_for_altitudes(self):
        scope = self.scope()
        for tilt in scope.Airspace.TILTS:
            for size in ((1920, 1032), (1080, 1740)):
                air = scope.Airspace(*size, {**self.look, "airspace_tilt": tilt})
                self.assertGreater(air.tall, size[1] * .3, (tilt, size))

    def test_words_on_aircraft_can_be_read_facing_right(self):
        self.scope()
        from PIL import Image, ImageChops, ImageOps, ImageStat
        from board.livery import LETTERED, turned
        art = ROOT / "web" / "art"
        painted = {f.stem for f in art.glob("*-*.webp") if "unbranded" not in f.stem}
        self.assertEqual(painted - set(LETTERED), set())
        self.assertEqual({n for n in LETTERED if not (art / f"{n}.webp").is_file()}, set())
        for name in LETTERED:
            with Image.open(art / f"{name}.webp") as im:
                im = im.convert("RGBA")
            right, (cx, cy, ex, ey, fx, fy) = turned(im, name), LETTERED[name][0]
            self.assertTrue((art / "right" / f"{name}.webp").is_file(), f"run tools/turn-pictures.py {name}")
            self.assertEqual(right.size, im.size)
            outline = ImageChops.difference(right.getchannel("A"), ImageOps.mirror(im).getchannel("A"))
            self.assertLess(ImageStat.Stat(outline).mean[0], 2, name)   # nothing painted past the aircraft
        for name in ("A388-BAW", "H60", "B763-UPS"):   # nearly level words: they look just as they did facing left, not mirrored
            with Image.open(art / f"{name}.webp") as im:
                im = im.convert("RGBA")
            right, (cx, cy, ex, ey, fx, fy) = turned(im, name), LETTERED[name][0]
            box = lambda x: (round(x - ex), round(cy - fy), round(x - ex) + round(2 * ex), round(cy + fy))
            before = im.crop(box(cx)).convert("L")
            off = lambda a: min(ImageStat.Stat(ImageChops.difference(a, right.crop(tuple(v + d for v, d in zip(box(im.width - cx), (i, j, i, j)))).convert("L"))).mean[0] for i in range(-4, 5) for j in range(-4, 5))
            self.assertLess(off(before), off(ImageOps.mirror(before)), name)

    def test_the_beam_slice_is_the_same_as_the_whole_picture(self):
        from PIL import ImageChops
        scope = self.scope()
        live = scope.Live("radar", 640, 340, self.look)
        self.radar.note([self.craft()], 100)
        live.take(self.radar.report(self.look, 1, 100), 100)
        for start in (100, 101.3, 103.9, 106.6):
            shown = live.whole(start)
            for step in range(1, 6):
                x, y, part = live.turn(start + step * .12, start + (step - 1) * .12)
                shown.paste(part, (x, y))
            self.assertIsNone(ImageChops.difference(shown, live.whole(start + .6)).getbbox())

    def test_an_aircraft_moves_when_the_beam_passes_it(self):
        scope = self.scope()
        live, one = scope.Live("radar", 640, 340, self.look), lambda now: self.radar.report(self.look, 1, now)
        self.radar.note([self.craft(10)], 801)
        live.take(one(801), 801)
        self.radar.note([self.craft(12)], 802)
        live.take(one(802), 802)
        self.assertAlmostEqual(live.painted["A1"]["distance"], 10, delta=.1)   # the beam points east, and the aircraft is north
        live.take(one(808.2), 808.2)
        self.assertAlmostEqual(live.painted["A1"]["distance"], 12, delta=.1)

    def test_the_tv_switches_between_the_list_and_the_radar(self):
        scope = self.scope()
        from board import direct
        cfg = placed_config()
        cfg["data"]["source"] = "demo"
        board = Board(cfg, ":memory:")
        board.step()
        out = direct.Canvas(640, 400)
        screen = direct.Screen(out, ROOT / "web")
        seen = []
        for view in ("list", "radar", "airspace", "list"):
            board.cfg["look"]["view"] = view
            board.step()
            screen.update(board.shown(), "1:00 PM", "Today")
            seen.append(out.im.tobytes())
        self.assertEqual(len(set(seen[:3])), 3)
        screen.update({**board.shown(), "view": "radar", "status": "no_data"}, "1:00 PM", "Today")   # a message still wins

    def test_pages_can_be_turned_by_hand(self):
        picker = Picker(self.HOME, {**placed_config()["board"], "rows": 1, "page_seconds": 0, "show": "all"})
        planes = lambda: [self.craft(3), self.craft(6, hex="A2")]
        self.assertEqual(picker.update(planes(), 0)[0][0]["hex"], "A1")
        picker.turn(1, 1)
        self.assertEqual(picker.update(planes(), 2)[0][0]["hex"], "A2")
        picker.turn(1, 3)
        self.assertEqual(picker.update(planes(), 4)[0][0]["hex"], "A1")


class TheAntenna(unittest.TestCase):
    """A faint antenna marks what came in by radio, in place of words."""

    def test_it_marks_only_what_came_in_by_radio(self):
        try:
            from board import direct
        except ImportError:
            self.skipTest("Pillow is not installed")
        painter = direct.Painter((640, 400), Path("web"), look.tidy({}))
        page = {"title": "Aircraft", "note": "", "heads": [], "rows": []}
        for more, marked in (({"source": "receiver"}, True), ({"source": "demo"}, False), ({"source": "adsb.lol"}, False), ({"source": "receiver", "status": "no_data"}, False),
                             ({"source": "receiver", "status": "no_data", "day": demo.day(1766768400)}, True), ({"source": "demo", "day": demo.day(1766768400)}, False),
                             ({"source": None, "logbook": page}, True), ({"source": "demo", "logbook": page}, False)):
            state = {"rows": [demo.samples()[0]], "extra": 0, "status": "ok", "radius_mi": 12, "look": look.tidy({}), "night": False, **more}
            foot = next(a for a in painter.frame(state, "10:00 AM", "Sunday") if a[0] == "foot")
            self.assertEqual(foot[1][-1], marked, more)
            self.assertNotIn("antenna", str(foot[1]).lower())
            self.assertEqual(foot[3]().height, painter.foot)


class TheGroundMap(unittest.TestCase):
    """The map under the radar and the 3D airspace. It comes with the board, so nothing is asked of the network."""
    HERE = 33.6407, -84.4277

    def test_it_has_roads_near_home_and_less_detail_far_out(self):
        near, far = {k for k, _ in chart.around(*self.HERE, 50)}, {k for k, _ in chart.around(*self.HERE, 200)}
        self.assertTrue({"highway", "road"} <= near)
        self.assertTrue("highway" in far and "road" not in far and "state" in far)
        for kind, line in chart.around(*self.HERE, 50):
            self.assertIn(kind, chart.KINDS)
            self.assertGreater(len(line), 1)
            self.assertLessEqual(max(a for a, _ in line), 50 * 1.6 + 8)

    def test_anywhere_works_even_with_no_map(self):
        for lat, lon in ((0, 180), (-17, 179.9), (89.9, 0), (-89.9, 10), (0, -30)):
            self.assertIsInstance(chart.around(lat, lon, 250), list)
        self.assertEqual(chart.around(1, 2, 10, "/nonexistent"), [])

    def test_the_switch_takes_it_off_in_every_style_and_shape(self):
        try:
            from PIL import ImageChops
            from board import direct
        except ImportError:
            self.skipTest("Pillow is not installed")
        r = demo.radar({"lat": self.HERE[0], "lon": self.HERE[1]})
        for view, make in (("radar", scope.Scope), ("airspace", scope.Airspace)):
            for style in look.ERAS:
                for size in ((960, 540), (540, 960)):
                    seen = []
                    for switch in ("on", "off"):
                        lk = look.worn(look.tidy({"style": style, "radar_map": switch}), view)
                        canvas = direct.Canvas(*size)
                        direct.Pictured  # the same way a browser gets it
                        s = direct.Screen(canvas, ROOT / "web")
                        s.update({"rows": [], "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "look": lk, "night": False, "view": view,
                                  "radar": r.report(lk, 0, 1000)}, "10:00 AM", "Sunday")
                        live = s.painter.live
                        for _ in range(100):
                            if not live or live.fresh() or live.parts:
                                break
                            time.sleep(.05)
                        if live and live.parts:
                            s.glass.put(0, 0, live.whole(1000, False))
                        seen.append(canvas.im.copy())
                    self.assertIsNotNone(ImageChops.difference(*seen).getbbox(), (view, style, size))


class OneFlight(unittest.TestCase):
    """All about one flight: photo, route or filed plan, aircraft and history. Nothing here uses the network."""
    AT = 1_798_300_000

    def flown(self, **more):
        stamp = lambda s: datetime.utcfromtimestamp(self.AT + s).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"ident": "DAL9", "origin": {"code_iata": "ATL", "city": "Atlanta"}, "destination": {"code_iata": "LHR", "city": "London"}, "route": "PLMMR2 SPA J14",
                "status": "En Route", "filed_altitude": 370, "filed_airspeed": 470, "route_distance": 4211, "filed_ete": 27300, "actual_off": stamp(-900),
                "estimated_on": stamp(26000), "gate_origin": "F8", "gate_destination": None, **more}

    def test_the_flight_in_the_air_is_chosen_and_read(self):
        import io
        asked = []
        later = {**self.flown(actual_off=None), "scheduled_off": "2030-01-01T00:00:00Z", "route": "LATER"}
        def opened(req, timeout):
            asked.append((req.full_url, req.headers))
            return io.BytesIO(json.dumps({"flights": [later, self.flown()]}).encode())
        with mock.patch.object(detail.urllib.request, "urlopen", opened):
            f = detail.plan("DAL9", "k" * 20, self.AT)
        self.assertEqual((f["route"], f["altitude"], f["left"], f["lands"][0], f["from_gate"], f["to_gate"]), ("PLMMR2 SPA J14", 37000, ("actual", self.AT - 900), "estimated", "F8", None))
        self.assertTrue(asked[0][0].startswith("https://aeroapi.flightaware.com/"))
        self.assertNotIn("k" * 20, asked[0][0])
        with mock.patch.object(detail.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'{"flights": [{"origin": 5, "filed_altitude": "x"}, 7]}')):
            self.assertIsNone(detail.plan("DAL9", "k" * 20)["origin"])   # odd answers do no harm

    def test_only_photos_of_that_site_are_fetched(self):
        for image in ("http://airport-data.com/a.jpg", "https://example.com/a.jpg", "file:///etc/passwd", None):
            with mock.patch.object(detail, "get_json", lambda url: {"data": [{"image": image}]}), mock.patch.object(detail.urllib.request, "urlopen", side_effect=AssertionError):
                self.assertIsNone(detail.photo("A1B2C3"), image)

    def test_lookups_are_kept_and_not_repeated_after_a_failure(self):
        d, calls = detail.Details(), []
        def wait(ask):
            for _ in range(100):
                if ask()[0]:
                    break
                time.sleep(.01)
            return ask()
        with mock.patch.object(detail, "plan", lambda ident, key: calls.append(ident) or {"route": "X"}):
            self.assertEqual(wait(lambda: d.plan("DAL9", "k")), (True, {"route": "X"}))
            self.assertEqual(d.plan("DAL9", None), (True, None))
            self.assertEqual(calls, ["DAL9"])
            d.used = lambda: False
            self.assertEqual(wait(lambda: d.plan("DAL8", "k")), (True, None))
            self.assertEqual(calls, ["DAL9"])
            self.assertIn("used up", d.problem)

    def test_the_words_say_where_the_plan_comes_from(self):
        p, lk = {**demo.samples()[0], "kind": "commercial"}, look.tidy({})
        usual = detail.sheet(p, lk, self.AT)
        with mock.patch.object(detail.urllib.request, "urlopen", side_effect=AssertionError):
            filed = detail.sheet(p, lk, self.AT, filed={"origin": None, "destination": None, "route": "J14", "status": None, "altitude": None, "speed": None, "miles": None, "time_s": None,
                                                        "left": None, "lands": None, "from_gate": None, "to_gate": None, "progress": None}, keyed=True)
        self.assertIn("not a filed plan", json.dumps(usual))
        self.assertIn("J14", json.dumps(filed))
        self.assertEqual([s["title"] for s in usual["sections"]][:2], ["Route", "Aircraft"])


class TheTray(unittest.TestCase):
    """The tray slides over the display, leaves what is behind it alone, and gives everything back."""

    def setUp(self):
        try:
            from board import direct
        except ImportError:
            self.skipTest("Pillow is not installed")
        self.direct = direct
        clock = mock.patch("time.time", return_value=1_800_000_000.0)   # the pictures hold times, and must not change when a minute ends during the test
        clock.start()
        self.addCleanup(clock.stop)

    def state(self, how, tray, **more):
        rows = [{**p, "kind": "commercial"} for p in demo.samples()[:3]]
        return {"rows": rows, "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "look": look.tidy({"style": "2010s", "screen": how, **more}), "night": False, "view": "list", "tray": tray}

    def test_it_opens_follows_and_closes_however_the_screen_hangs(self):
        from PIL import ImageChops
        sheet = lambda speed: detail.sheet({**demo.samples()[1], "kind": "commercial", "speed": speed}, look.tidy({}), 1000) | {"photo_bytes": None}
        for how in look.CHOICES["screen"][1]:
            c = self.direct.Canvas(1200, 750)
            s = self.direct.Screen(c, ROOT / "web")
            draw = lambda tray, **more: (s.update(self.state(how, tray, **more), "10:00 AM", "Sunday"), c.im.copy())[1]
            before, open_, faster = draw(None), draw(sheet(300)), draw(sheet(311))
            box = s.glass.box
            self.assertIsNotNone(box, how)
            changed = ImageChops.difference(before, open_).getbbox()
            self.assertTrue(changed[0] >= box[0] and changed[1] >= box[1] and changed[2] <= box[2] and changed[3] <= box[3], how)
            self.assertIsNotNone(ImageChops.difference(open_, faster).getbbox(), how)
            self.assertIsNone(ImageChops.difference(before, draw(None)).getbbox(), how)
            draw(sheet(300))
            draw(sheet(300), style="1970s")   # the look changes while it is open
            after = draw(None, style="1970s")
            fresh = self.direct.Canvas(1200, 750)
            self.direct.Screen(fresh, ROOT / "web").update(self.state(how, None, style="1970s"), "10:00 AM", "Sunday")
            self.assertIsNone(ImageChops.difference(after, fresh.im).getbbox(), how)

    def test_what_changes_behind_it_shows_when_it_leaves(self):
        from PIL import Image
        c = self.direct.Canvas(100, 60)
        g = self.direct.Layered(c)
        g.cover((60, 0, 100, 50))
        g.put(0, 0, Image.new("RGB", (100, 60), "red"))
        self.assertEqual((c.im.getpixel((10, 10)), c.im.getpixel((80, 10)), c.im.getpixel((80, 55))), ((255, 0, 0), (0, 0, 0), (255, 0, 0)))
        g.cover((80, 0, 100, 50))
        self.assertEqual((c.im.getpixel((70, 10)), c.im.getpixel((90, 10))), ((255, 0, 0), (0, 0, 0)))
        self.assertTrue(g.uncover())
        self.assertEqual(c.im.getpixel((90, 10)), (255, 0, 0))


class DirectScreen(unittest.TestCase):
    def setUp(self):
        try:
            from board import direct
        except ImportError:
            self.skipTest("Pillow is not installed")
        self.direct = direct

    def test_phones_get_cards_in_every_style(self):
        from board import look, poster
        from PIL import Image
        import io
        web, cards = Path(__file__).resolve().parent.parent / "web", self.direct.Cards(Path(__file__).resolve().parent.parent / "web")
        rows, seen = [{**p} for p in demo.samples()[:2]] + [None], set()
        for style in look.ERAS:
            for mode in ("casual", "dense"):
                state = {"rows": rows, "look": look.tidy({"style": style, "mode": mode}), "night": style == "1980s"}
                shown = json.loads(json.dumps(cards.dress(state)))
                card, theme = shown["rows"][0]["card"], shown["theme"]
                self.assertEqual((len(card["ends"]), len(card["stats"]), len(card["details"])), (2, 4, 12 if mode == "dense" else 0))
                self.assertTrue((web / "fonts" / (theme["num"][0] + ".ttf")).is_file() and theme["num"][0] in (web / "board.css").read_text())
                seen.add(card["key"])
                self.assertNotIn("card", rows[0])
        self.assertEqual(len(seen), 14)
        art = Image.open(io.BytesIO(self.direct.make_card(state["look"], False, str(web), rows[0])))
        self.assertEqual("%d / %d" % art.size, theme["art"])
        self.assertIsNone(cards.get(state, "made-up"))
        moved = [{**rows[0], "altitude": 900, "distance": 50}]
        self.assertEqual(cards.key(moved[0], state["look"], True), cards.key(rows[0], state["look"], True))   # numbers never need a new picture

    def test_the_nearest_mark_shows_in_every_layout(self):
        from board import look, poster
        for size in ((400, 760), (1080, 300)):
            for style in ("1970s", "2010s"):
                for mode in ("casual", "elegant"):
                    plan = poster.layout(look.tidy({"style": style, "mode": mode}), False, size, Path(__file__).resolve().parent.parent / "web")
                    p = demo.samples()[0]
                    one, two = plan.still(p), None
                    two = one.copy()
                    plan.live(one, {**p, "nearest": True}); plan.live(two, {**p, "nearest": False})
                    self.assertNotEqual(one.tobytes(), two.tobytes())

    def test_colors_match_screen_memory(self):
        from PIL import Image
        red = Image.new("RGB", (2, 1), (255, 0, 0))
        self.assertEqual(self.direct.pack(red, 16).tobytes(), b"\x00\xf8" * 2)
        self.assertEqual(self.direct.pack(red, 32).tobytes()[:3], b"\0\0\xff")
        self.assertEqual(self.direct.pack(Image.new("RGB", (1, 1), (0, 255, 0)), 16).tobytes(), b"\xe0\x07")

    def out(self, w=1280, h=720):
        """A screen that remembers what was sent to it."""
        class Out(self.direct.Canvas):
            puts = []

            def put(self, x, y, packed):
                self.puts.append((x, y, *packed.size))
                super().put(x, y, packed)
        o = Out(w, h)
        o.puts.clear()
        return o

    def test_only_changed_areas_are_redrawn(self):
        cfg = placed_config()
        cfg["data"]["source"] = "demo"
        board, out = Board(cfg, ":memory:", "/nonexistent"), self.out()
        screen = self.direct.Screen(out, ROOT / "web")
        screen.update(board.state, "9:59 AM")
        self.assertEqual([p[1] for p in out.puts], [0, 0, 619])   # background, starting message, footer
        board.step()
        out.puts.clear()
        screen.update(board.state, "9:59 AM")
        self.assertEqual(sum(p[3] for p in out.puts[1:] if p[1] < 619), 619)   # rows cover the message
        out.puts.clear()
        screen.update(board.state, "9:59 AM")
        self.assertEqual(out.puts, [])
        next(r for r in board.state["rows"] if r)["speed"] = 7
        screen.update(board.state, "10:00 AM")
        self.assertEqual(len(out.puts), 2)   # one row, footer

    def slides(self, wear, size):
        """Flights move and end exactly where a fresh drawing puts them."""
        flights = demo.samples()
        state = {"rows": flights[:3], "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "look": look.tidy(wear), "night": False}
        moving, fresh = self.out(*size), self.direct.Canvas(*size)
        screen = self.direct.Screen(moving, ROOT / "web")
        screen.update(state, "10:00 AM")
        for rows, page in (([flights[3], flights[0], flights[1]], 1), ([flights[4], None, None], 2), (flights[:3], 1)):
            after = {**state, "rows": rows, "page": page, "pages": 2}
            before = len(moving.puts)
            with mock.patch.object(self.direct, "SLIDE_S", .1), mock.patch.object(self.direct, "Canvas", type(None)):
                screen.update(after, "10:00 AM")
            self.assertGreater(len(moving.puts), before + 2)
            self.direct.Screen(fresh, ROOT / "web").update(after, "10:00 AM")
            self.assertEqual(moving.im.tobytes(), fresh.im.tobytes(), page)

    def test_depth_is_soft_and_lit_from_the_upper_left(self):
        from PIL import Image
        from board import depth
        im = Image.new("RGB", (120, 120), (128, 128, 128))
        depth.raised(im, (30, 30, 60, 60), 8, (128, 128, 128), 1)
        gray = lambda x, y: im.getpixel((x, y))[0]
        self.assertGreater(gray(30, 60), 128)     # bright at the left, dark at the right
        self.assertLess(gray(89, 60), 128)
        self.assertLess(gray(60, 93), gray(60, 26))   # the shadow falls below
        self.assertEqual(gray(2, 2), 128)
        im = Image.new("RGB", (120, 120), (128, 128, 128))
        depth.sunk(im, (30, 30, 60, 60), 8, 1)
        self.assertLess(gray(60, 31), gray(60, 80))   # shaded under its upper edge
        depth.shadow(im, (-20, -20, 60, 60), 8, 4, 6)   # partly outside is fine

    def test_every_flight_travels(self):
        boxes = [(10 + n * 100, 5, 90, 300) for n in range(4)]
        at = lambda names: {n: boxes[k] for k, n in enumerate(names)}
        go = lambda a, b, **how: {n: (p[0], q[0]) if p[1] == q[1] else (p[1], q[1]) for n, p, q in self.direct.paths(at(a), at(b), boxes, (410, 310), **how)}
        # One new flight in front: everybody moves along by one place.
        self.assertEqual(go("ABCD", "NABC"), {"N": (-90, 10), "A": (10, 110), "B": (110, 210), "C": (210, 310), "D": (310, 410)})
        # The last page keeps two flights of the page before: the row moves on as a whole.
        self.assertEqual(go("ABCD", "CDEF"), {"A": (10, -190), "B": (110, -90), "C": (210, 10), "D": (310, 110), "E": (410, 210), "F": (510, 310)})
        self.assertEqual(go("CDEF", "ABCD", ahead=False)["A"], (-190, 10))
        # Nothing in common: the page moves on, or back.
        self.assertEqual(go("AB", "CD"), {"A": (10, -400), "B": (110, -300), "C": (420, 10), "D": (520, 110)})
        self.assertEqual(go("CD", "AB", ahead=False)["C"], (10, 420))
        # Changes in the middle: out at the top, in from below.
        self.assertEqual(go("ABC", "AXC"), {"A": (10, 10), "C": (210, 210), "B": (5, -300), "X": (310, 5)})

    def test_flights_travel_on_a_screen_on_its_side(self):
        self.slides({"style": "1990s", "screen": "portrait-left"}, (640, 360))
        self.slides({"screen": "upside-down"}, (640, 360))

    def test_classic_rows_slide(self):
        self.slides({}, (640, 360))

    def test_posters_slide(self):
        self.slides({"style": "1970s"}, (640, 360))

    def test_lanes_slide(self):
        self.slides({"style": "1960s", "mode": "elegant"}, (360, 640))

    def test_every_style_and_mode_can_be_drawn(self):
        flights = demo.samples()
        flights.append({**flights[2], "hex": "ODD", "airline": "W" * 60, "type_name": "M" * 60, "track": None, "speed": None, "picture": None, "signal": None})
        for i, (style, mode) in enumerate((s, m) for s in look.ERAS for m in ("elegant", "casual", "dense")):
            state = {"rows": [flights[i % 5], flights[5], None], "extra": 4, "page": 1, "pages": 2, "turning": True, "status": "ok", "source": "demo", "radius_mi": 12,
                     "look": look.tidy({"style": style, "mode": mode, "palette": i % 3 + 1, "clock_hours": 24, "speed_unit": "km/h"}), "night": bool(i % 2)}
            with self.subTest(style=style, mode=mode):
                self.direct.Screen(self.direct.Canvas(*((480, 270), (270, 480))[i % 2]), ROOT / "web").update(state, "10:00 AM")

    def test_numbers_alone_do_not_redraw_a_poster(self):
        flights, out = demo.samples()[:3], self.out(640, 360)
        state = {"rows": flights, "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "look": look.tidy({"style": "1970s"}), "night": False}
        screen = self.direct.Screen(out, ROOT / "web")
        screen.update(state, "10:00 AM")
        out.puts.clear()
        screen.update({**state, "rows": [{**flights[0], "altitude": 6400}, *flights[1:]]}, "10:00 AM")
        self.assertEqual(len(out.puts), 1)
        self.assertLess(out.puts[0][3], 180)     # only the lower part of one poster

    def test_the_version_stands_at_the_lower_right_and_beside_a_code(self):
        codes = {"live": "http://192.168.1.20:8090/", "admin": "http://192.168.1.20:8090/admin"}
        for size in ((1920, 1200), (1200, 1920)):
            for wear, showing in (({"qr_codes": "off"}, []), ({"qr_codes": "timed"}, []), ({"qr_codes": "timed"}, ["live"]),
                                  ({"qr_codes": "on"}, ["live", "admin"]), ({"status_panel": "off"}, [])):
                p = self.direct.Painter(size, ROOT / "web", look.tidy(wear))
                said, text = [], p.text
                p.text = lambda d, x, base, words, *a, **k: (said.append((words, x, base)), text(d, x, base, words, *a, **k))
                panel = {"tracking": 9, "new_types": 0, "latest_type": None, "codes": codes, "showing": showing, "version": "1.2.3.4"}
                p.footer("10:42", "Sunday, December 27", panel, "", "")
                (_, x, base), = [s for s in said if s[0] == "v1.2.3.4"]
                self.assertGreater(base, p.foot * .65)
                self.assertLess(base, p.foot)
                if showing:
                    self.assertLess(x, size[0] - p.code(codes["live"]).width)   # a code stays clear, so phones can read it
                else:
                    self.assertGreater(x, size[0] * .97)

    def test_a_screen_on_its_side_shows_the_same_picture_turned(self):
        from PIL import Image
        state = {"rows": demo.samples()[:3], "extra": 0, "status": "ok", "source": "demo", "radius_mi": 12, "night": False}
        plain = self.direct.Canvas(360, 640)
        self.direct.Screen(plain, ROOT / "web").update({**state, "look": look.tidy({"style": "1990s"})}, "10:00 AM")
        for how, back in (("portrait-left", Image.Transpose.ROTATE_270), ("portrait-right", Image.Transpose.ROTATE_90)):
            side = self.direct.Canvas(640, 360)
            self.direct.Screen(side, ROOT / "web").update({**state, "look": look.tidy({"style": "1990s", "screen": how})}, "10:00 AM")
            self.assertEqual(side.im.transpose(back).tobytes(), plain.im.tobytes(), how)


if __name__ == "__main__":
    unittest.main()
