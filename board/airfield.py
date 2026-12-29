"""One of the owner's airports up close: its runways, who is landing and leaving, the runways in use, weather and delays.

This is the one view that uses positions from the internet, because an antenna at home rarely hears aircraft on the ground
at an airport. What the board's own antenna hears comes first. Nothing is asked for until somebody chooses this view or
follows a flight, and nothing is invented: an aircraft that nobody hears is not drawn. Needs no Pillow.
"""
import json
import logging
import math
import re
import threading
import time
import xml.etree.ElementTree as xml
from collections import Counter, deque
from urllib.parse import quote

from .feeds import get_json, get_text, read_online
from .geo import NM_PER_MI, angle_between, bearing, distance_nm
from .weather import sky

MAP = "https://overpass-api.de/api/interpreter?data="
METAR = "https://aviationweather.gov/api/data/metar?format=json&ids="
DELAYS = "https://nasstatus.faa.gov/api/airport-status-information"
EVERY_S, WEATHER_S, DELAYS_S, KEEP_MAP_S = 6, 600, 300, 60 * 86400
REACH_MI = 45         # how far around the airport to ask for aircraft
OLD_S = 45            # positions from the internet are dropped after this
USED_S = 1800         # runways count as in use for this long after somebody used them
WIDE_FT, SPAN = 100, .06   # a runway's width when the map does not say, and how far around the airport the map goes, in degrees
WHY = {"vol": "heavy traffic", "airport volume": "heavy traffic", "airspace volume": "heavy traffic", "wx": "weather", "rwy": "runway", "eq": "equipment", "tstms": "thunderstorms"}
MOST = 10             # rows in each list
EMPTY = '{"runways": [], "taxiway": [], "apron": [], "terminal": []}'
LOCAL_NM, SLOPE_FT = 11, 130   # farther out than this, only a known route or a likely height ties a flight to the airport
log = logging.getLogger("board.airfield")


# ---- the map of the airport
def fetch_map(at):
    """Runways, taxiways, aprons and terminals from OpenStreetMap, as short lists of places."""
    lat, lon = at
    box = f"({lat - SPAN:.4f},{lon - SPAN / math.cos(math.radians(lat)):.4f},{lat + SPAN:.4f},{lon + SPAN / math.cos(math.radians(lat)):.4f})"
    ask = f'[out:json][timeout:40];(way["aeroway"~"^(runway|taxiway|apron|terminal)$"]{box};);out geom;'
    return shrink(get_json(MAP + quote(ask), 60))


def feet(words):
    """A width such as "45.72" (meters), "150 ft" or "150'" in feet, or None."""
    try:
        number = float(str(words).strip().rstrip("'").removesuffix("ft").removesuffix("m").strip())
    except ValueError:
        return None
    return number if str(words).strip().endswith(("ft", "'")) else number * 3.28084


def shrink(answer):
    out = {"runways": [], "taxiway": [], "apron": [], "terminal": []}
    for e in answer.get("elements") or []:
        tags, line = e.get("tags") or {}, [[round(p["lat"], 5), round(p["lon"], 5)] for p in e.get("geometry") or [] if p]
        kind = tags.get("aeroway")
        if len(line) < 2:
            continue
        if kind != "runway":
            if kind in out:
                out[kind].append(line)
            continue
        names = [n.strip().upper() for n in str(tags.get("ref") or "").split("/")]
        if len(names) != 2 or tags.get("area") == "yes" or line[0] == line[-1]:   # helicopters' and unnamed ones
            continue
        out["runways"].append({"names": names, "ends": [line[0], line[-1]], "feet": feet(tags.get("width"))})
    joined = {}
    for r in out["runways"]:   # a runway may be mapped in pieces: the two places farthest apart are its ends
        key = "/".join(r["names"])
        ends = joined[key]["ends"] + r["ends"] if key in joined else r["ends"]
        far = max(((a, b) for a in ends for b in ends), key=lambda two: distance_nm(*two[0], *two[1]))
        joined[key] = {**r, "ends": list(far), "feet": r["feet"] or joined.get(key, r)["feet"]}
    out["runways"] = [settle({**r, "feet": r["feet"] or WIDE_FT}) for r in joined.values()]
    return out


def settle(r):
    """Puts the ends in the order of the names: a runway's number is its direction in tens of degrees."""
    try:
        number = int("".join(c for c in r["names"][0] if c.isdigit())) * 10
    except ValueError:
        return r
    a, b = r["ends"]
    return r if angle_between(bearing(*a, *b), number) < 90 else {**r, "ends": [b, a]}


def directions(runways):
    """[(name, where a landing touches down, the far end, direction)], two for each runway."""
    return [(name, *ends, bearing(*ends[0], *ends[1])) for r in runways for name, ends in ((r["names"][0], r["ends"]), (r["names"][1], r["ends"][::-1]))]


# ---- what each aircraft is doing
def beside(p, start, way):
    """(how far along from start, how far to the side) in nautical miles, for a line in this direction."""
    away, turn = distance_nm(*start, p["lat"], p["lon"]), math.radians(bearing(*start, p["lat"], p["lon"]) - way)
    return away * math.cos(turn), away * math.sin(turn)


def doing(p, a, runs):
    """(what it is doing in words, "in", "out", "ground" or None, the runway). runs: from directions()."""
    speed, track = p["speed"], p["track"]
    if p["ground"]:
        for name, start, end, way in runs if speed and speed > 45 else ():
            along, side = beside(p, start, way)
            if track is not None and angle_between(track, way) < 12 and abs(side) < .05 and -.1 < along < distance_nm(*start, *end) + .1:
                return "On runway", "ground", name
        return ("Taxiing" if speed and speed >= 3 else "Parked" if speed is not None else "On the ground"), "ground", None
    if None in (p["altitude"], track):
        return None, None, None
    high, rate, away = p["altitude"] - (a.get("feet") or 0), p["rate"] or 0, distance_nm(a["lat"], a["lon"], p["lat"], p["lon"])
    best = None
    for name, start, end, way in runs if away < 20 and high < 7000 else ():
        if angle_between(track, way) > 14:
            continue
        along, side = beside(p, start, way)
        long = distance_nm(*start, *end)
        # Landing: in the narrow funnel before the runway, near the usual slope of about 320 feet for each nautical mile.
        if -14 < along < long and abs(side) < .12 + .035 * max(0, -along) and rate < 250 and high < 420 * max(0, -along) + 700:
            best = min(best or (9, None), (abs(side), ("Final" if along < 0 else "Landing", "in", name)))
        elif long * .3 < along < long + 5 and abs(side) < .12 + .1 * max(0, along - long) and rate > 300 and high < 6500:
            best = min(best or (9, None), (abs(side), ("Climbing out", "out", name)))
    if best:
        return best[1]
    toward = angle_between(track, bearing(p["lat"], p["lon"], a["lat"], a["lon"]))
    if away < 30 and max(0, away - 5) * SLOPE_FT < high < 1000 * away + 3000:   # lower than that so far out, it uses another airport
        if rate < -250 and (toward < 100 or away < 12):
            return "Approaching", "in", None
        if rate > 250 and toward > 80:
            return "Departing", "out", None
    return None, None, None


def in_use(runs, seen, wind, now):
    """{"landing", "leaving", "by"}: from what aircraft did lately, or else the runways that face the wind."""
    found = {}
    for way in ("in", "out"):
        used = Counter(name for at, w, name in seen if w == way and now - at < USED_S)
        most = max(used.values(), default=0)
        found[way] = sorted(n for n, times in used.items() if times * 4 >= most)
    if found["in"] or found["out"]:
        return {"landing": found["in"], "leaving": found["out"], "by": "traffic"}
    if wind and wind["knots"] >= 3 and wind["from"] is not None:
        names = sorted(name for name, _, _, way in runs if angle_between(way, wind["from"]) <= 60)
        return {"landing": names, "leaving": names, "by": "wind" if names else None}
    return {"landing": [], "leaving": [], "by": None}


# ---- weather and delays
def weather(r):
    """What an airport's own weather report says, or None."""
    if not isinstance(r, dict) or not r.get("rawOb"):
        return None
    number = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    way, knots, gust = number(r.get("wdir")), number(r.get("wspd")), number(r.get("wgst"))
    base = min((c["base"] for c in r.get("clouds") or [] if c.get("cover") in ("BKN", "OVC", "OVX") and number(c.get("base")) is not None), default=None)
    see = str(r.get("visib") or "").strip()
    return {"raw": str(r["rawOb"])[:200], "category": str(r.get("fltCat") or "")[:5] or None, "from": way, "knots": knots, "gust": gust, "sky": sky(str(r.get("wxString") or ""), [c.get("cover") or "" for c in r.get("clouds") or []] or ["CLR"]), "c": number(r.get("temp")),
            "visibility": see[:8] or None, "ceiling": base, "at": number(r.get("obsTime"))}


def fetch_weather(icao):
    text = get_text(METAR + quote(icao))
    return weather((json.loads(text) or [None])[0]) if text.strip() else None


def fetch_delays(iata):
    return delays(get_text(DELAYS), iata)


def reason(words):
    """The FAA's reason in plain words: "WX:Wind" is weather, wind. "TM Initiatives:MIT:VOL" is heavy traffic."""
    parts = [x.strip().lower() for x in words.split(":")]
    said = [WHY.get(x, x) for x in parts if x not in ("tm initiatives", "mit", "minit", "esp", "stop", "multi-taxi", "other")]
    return ", ".join(dict.fromkeys(x for x in said if x))


def delays(text, iata):
    """What the FAA announces for this airport, in plain sentences."""
    out, get = [], lambda e, *names: next((e.findtext(n).strip() for n in names if e.findtext(n)), "")
    because = lambda e: f", {reason(get(e, 'Reason'))}" if reason(get(e, "Reason")) else ""
    for e in xml.fromstring(text).iter():
        if e.findtext("ARPT") != iata:
            continue
        if e.tag == "Program":
            out.append(f"Ground stop until {get(e, 'End_Time')}{because(e)}")
        elif e.tag == "Ground_Delay":
            out.append(f"Flights to here are held, {get(e, 'Avg')} on average{because(e)}")
        elif e.tag == "Airport":
            if not re.search(r"\bCLSD (TO|EXC)\b", get(e, "Reason").upper()):   # those keep out only some kinds of aircraft
                out.append("Airport closed")
        elif e.tag == "Delay":
            for one in e.iter("Arrival_Departure"):
                what = "Arrivals" if one.get("Type") == "Arrival" else "Departures"
                out.append(f"{what} delayed {get(one, 'Min')} to {get(one, 'Max')}{because(e)}")
    return [" ".join(line.split())[:120] for line in out][:4]


def runway_of(t):
    """True when it lines up with a runway, which leaves no doubt."""
    return bool(t["phase"] and t["phase"].rsplit(" ", 1)[-1][:1].isdigit())


class Airfield:
    """The chosen airport. keep() is called every second while it is wanted, and asks for what is due in the background."""

    def __init__(self, lookup, online=True):
        self.lookup, self.online, self.lock = lookup, online, threading.Lock()
        self.code = None
        self.forget()

    def forget(self):
        self.planes, self.source, self.at, self.problem = {}, None, 0, None
        self.used, self.last, self.trails, self.weather, self.delays = deque(maxlen=400), {}, {}, None, []
        self.did, self.ground, self.drawn, self.runs = {}, None, "", []
        self.due, self.busy = {}, set()

    demo = None   # for invented flights: what gives them at a moment

    def choose(self, a):
        if a["code"] != self.code:
            with self.lock:
                self.code = a["code"]
                self.forget()

    def ask(self, what, every, job, now):
        if not self.online or what in self.busy or now < self.due.get(what, 0):
            return
        self.busy.add(what)
        self.due[what] = now + every
        threading.Thread(target=self._run, args=(self.code, what, job), daemon=True).start()

    def _run(self, code, what, job):
        try:
            found = job()
        except Exception as e:
            log.info("no %s for %s: %s", what, code, e)
            with self.lock:
                if code == self.code:
                    self.due[what] = max(self.due[what], time.time() + 30)
                    self.problem = "No answer from the internet right now." if what == "planes" else self.problem
        else:
            with self.lock:
                if code == self.code:   # the owner may have chosen another airport meanwhile
                    if what == "planes":
                        self.source, self.at, self.problem = found[0], time.time(), None
                        self.planes = {p["hex"]: p for p in found[1]}
                    else:
                        setattr(self, what, found)
        with self.lock:
            if code == self.code:
                self.busy.discard(what)

    def keep(self, a, now):
        self.choose(a)
        if self.demo:
            self.planes, self.source, self.at = {p["hex"]: p for p in self.demo(now)}, "demo", now
            return
        self.ask("planes", EVERY_S, lambda: read_online(a["lat"], a["lon"], REACH_MI), now)
        icao = a.get("icao") or ""
        if len(icao) == 4:
            self.ask("weather", WEATHER_S, lambda: fetch_weather(icao), now)
            if icao[0] in "KP" and a.get("iata"):   # the FAA only speaks for the United States
                self.ask("delays", DELAYS_S, lambda: fetch_delays(a["iata"]), now)

    def map(self, a):
        if not self.ground:   # kept, because reading it again every second is slow on a Pi
            self.ground = self.lookup.want(f"airfield:{a['code']}", fetch_map, (a["lat"], a["lon"]), KEEP_MAP_S)[1]
            self.runs = directions(self.ground["runways"]) if self.ground else []
            self.drawn = json.dumps(self.ground) if self.ground else ""   # as text, which reaches the drawing program much faster
        return self.ground

    def online_now(self, now):
        """{hex: aircraft} from the internet, unless that is too old."""
        return self.planes if now - self.at < OLD_S else {}

    def report(self, a, own, look, now, describe, reach, picked=None, expect=None):
        """Everything the view shows. own: what the board's own antenna hears, which comes first. describe adds names and routes.
        expect: tells for a departure that is not heard yet whether it probably will be, see flyover.py."""
        self.choose(a)
        self.map(a)
        near = lambda p: p["lat"] is not None and distance_nm(a["lat"], a["lon"], p["lat"], p["lon"]) < REACH_MI * NM_PER_MI
        mine = {p["hex"]: p for p in own if near(p)}
        planes = {**{k: p for k, p in self.online_now(now).items() if near(p)}, **mine}
        rows = []
        for hexid, p in planes.items():
            now_at = p["lat"], p["lon"], p["altitude"], p["rate"], p["track"], p["speed"], p["ground"], len(self.runs)
            if self.did.get(hexid, (None,))[0] != now_at:
                self.did[hexid] = now_at, doing(p, a, self.runs)
            phase, way, runway = self.did[hexid][1]
            if way in ("in", "out") and runway and self.last.get(hexid) != (way, runway):
                self.last[hexid] = way, runway
                self.used.append((now, way, runway))
            away, at = distance_nm(a["lat"], a["lon"], p["lat"], p["lon"]) / NM_PER_MI, bearing(a["lat"], a["lon"], p["lat"], p["lon"])
            trail = self.trails.setdefault(hexid, deque(maxlen=24))
            if not p["ground"] and (not trail or abs(trail[-1][0] - away) + abs(angle_between(trail[-1][1], at)) * away / 57 > .25):
                trail.append((round(away, 2), round(at, 1), p["altitude"] or 0))
            rows.append({"hex": hexid, "name": p["callsign"] or p["registration"] or hexid, "distance": away, "bearing": at, "altitude": p["altitude"], "rate": p["rate"], "speed": p["speed"],
                         "track": p["track"], "type": p["type"], "ground": p["ground"], "phase": f"{phase} {runway}" if runway else phase, "way": way, "heard": hexid in mine, "trail": list(trail),
                         "edge": False, "expect": None, "place": None, "kind": None, "plane": p})
        for key in [k for k in self.trails if k not in planes]:
            del self.trails[key]
            self.last.pop(key, None), self.did.pop(key, None)
        rows.sort(key=lambda t: t["distance"])
        lists = {"in": [], "out": []}
        for t in rows:   # only flights that will be listed are looked up, so the free route tables are not asked about everything
            if t["way"] in lists and len(lists[t["way"]]) < MOST:
                p = describe(dict(t["plane"]))
                r, end = p.get("route"), "origin" if t["way"] == "in" else "destination"
                here = {a["code"], a.get("icao"), a.get("iata")}
                if r and r["destination" if t["way"] == "in" else "origin"]["code"] in here:
                    t["place"] = {k: r[end].get(k) for k in ("code", "city", "flag", "home", "country")}
                    t["route"] = [t["place"]["code"], a["code"]] if t["way"] == "in" else [a["code"], t["place"]["code"]]
                elif r and not self.elsewhere(p):   # landing here on a route that names other places: that route is not today's
                    r = None
                t.update(name=p["flight"], kind=p.get("kind"), type=p.get("type") or t["type"], picture=p.get("picture"), airline=p.get("airline"))
                if not t["place"] and (r or not runway_of(t) and t["distance"] * NM_PER_MI > LOCAL_NM):   # it passes by, or uses another airport
                    t["way"], t["phase"] = None, None
                    continue
                if expect and t["way"] == "out" and not t["heard"]:
                    t["expect"] = expect(p["flight"], t["place"])
                lists[t["way"]].append(t)
        w = self.weather
        shown = [t for t in rows if t["distance"] <= REACH_MI]
        for t in shown:
            t.pop("plane")
        return {"code": a["code"], "name": a["name"], "city": a.get("city"), "middle": (a["lat"], a["lon"]), "map": self.drawn or EMPTY, "mapped": bool(self.drawn), "targets": shown,
                "arrivals": lists["in"], "departures": lists["out"], "ground": sum(bool(t["ground"]) for t in rows), "heard": len(mine), "weather": w, "delays": list(self.delays or []),
                "runways": in_use(self.runs, self.used, w and {"from": w["from"], "knots": w["knots"] or 0}, now), "source": self.source if now - self.at < OLD_S else None,
                "problem": self.problem if now - self.at >= OLD_S else None, "range": reach, "places": [], "unplaced": 0, "picked": picked}

    @staticmethod
    def elsewhere(p):
        """True while it is high or level enough to be only passing by."""
        return (p["altitude"] or 0) > 9000


def words(w, look):
    """The weather in words: {"words", "raw", "category", "wind", "visibility", "ceiling"}."""
    if not w:
        return None
    k, unit = {"kt": 1, "mph": 1.15078, "km/h": 1.852}[look["speed_unit"]], look["speed_unit"]
    wind = None if w["knots"] is None else "Calm" if not w["knots"] else \
        (f"{round(w['from']):03d}° at " if w["from"] is not None else "Variable, ") + f"{round(w['knots'] * k)} {unit}" + (f", gusts {round(w['gust'] * k)}" if w["gust"] else "")
    warm = None if w["c"] is None else f"{round(w['c'] * 9 / 5 + 32)}°F" if look["temperature_unit"] == "F" else f"{round(w['c'])}°C"
    base = "None" if w["ceiling"] is None else f"{round(w['ceiling'] * .3048, -1):,.0f} m" if look["altitude_unit"] == "m" else f"{w['ceiling']:,.0f} ft"
    says = {"VFR": "Good visibility", "MVFR": "Marginal visibility", "IFR": "Low clouds or poor visibility", "LIFR": "Very low clouds or very poor visibility"}.get(w["category"])
    return {"words": ", ".join(x for x in (says, warm) if x), "raw": w["raw"], "category": w["category"], "wind": wind, "visibility": w["visibility"] and f"{w['visibility']} mi", "ceiling": base}


def across(way, w):
    """(headwind, crosswind) in knots on a runway in this direction, or None."""
    if not w or w["from"] is None or not w["knots"]:
        return None
    a = math.radians(w["from"] - way)
    return round(w["knots"] * math.cos(a)), round(abs(w["knots"] * math.sin(a)))
