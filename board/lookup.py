"""Looks up routes and aircraft types online, in the background, and remembers the answers.

Free route tables list one callsign's usual route and are sometimes out of date, so every
answer is compared with where the aircraft actually is before it is shown.
"""
import json
import queue
import re
import sqlite3
import threading
import time

from . import airframes, airlines
from .aircraft import is_airline
from .feeds import NotFound, get_json
from .geo import angle_between, bearing, distance_nm

ADSBDB = "https://api.adsbdb.com/v0"
VRS = "https://vrs-standing-data.adsb.lol/routes/{two}/{callsign}.json"
DAY = 86400
RETRY_S = 120


class Cache:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("create table if not exists cache (key text primary key, value text, expires real)")
        self.lock = threading.Lock()

    def get(self, key):
        """(found, value). A remembered miss is found with the value None."""
        with self.lock:
            row = self.db.execute("select value, expires from cache where key=?", (key,)).fetchone()
        return (True, json.loads(row[0])) if row and row[1] > time.time() else (False, None)

    def put(self, key, value, seconds):
        with self.lock, self.db:
            self.db.execute("replace into cache values (?,?,?)", (key, json.dumps(value), time.time() + seconds))
            self.db.execute("delete from cache where expires < ?", (time.time(),))


def country(code):
    """A two-letter country code in small letters, or None. It names a flag's file, so nothing else may pass."""
    return code.lower() if isinstance(code, str) and re.fullmatch("[A-Za-z]{2}", code) else None


def flagged(origin, dest):
    """The two ends of a leg. If it crosses a border, both get a flag."""
    a, b = origin.get("country"), dest.get("country")
    abroad = a and b and a != b
    return {"origin": {**origin, "flag": a if abroad else None}, "destination": {**dest, "flag": b if abroad else None}}


def _adsbdb_airport(a):
    return {"code": a.get("iata_code") or a["icao_code"], "city": a.get("municipality") or a["name"],
            "lat": float(a["latitude"]), "lon": float(a["longitude"]), "country": country(a.get("country_iso_name"))}


def fetch_adsbdb(callsign):
    r = get_json(f"{ADSBDB}/callsign/{callsign}")["response"]["flightroute"]
    stops = [r["origin"], r.get("midpoint"), r["destination"]]
    return {"stops": [_adsbdb_airport(a) for a in stops if a], "number": r.get("callsign_iata"),
            "airline": (r.get("airline") or {}).get("name")}


def fetch_vrs(callsign):
    r = get_json(VRS.format(two=callsign[:2], callsign=callsign))
    return {"stops": [{"code": a.get("iata") or a["icao"], "city": a.get("location") or a["name"],
                       "lat": float(a["lat"]), "lon": float(a["lon"]), "country": country(a.get("countryiso2"))} for a in r["_airports"]],
            "number": None, "airline": None}


def fetch_type(hexid):
    a = get_json(f"{ADSBDB}/aircraft/{hexid}")["response"]["aircraft"]
    return {"type": a.get("icao_type"), "registration": a.get("registration"),
            "model": " ".join(x for x in (a.get("manufacturer"), a.get("type")) if x) or None}


def leg_misfit(origin, dest, p):
    """How badly this leg fits the aircraft's position, in nautical miles. None means impossible."""
    total = distance_nm(origin["lat"], origin["lon"], dest["lat"], dest["lon"])
    if total < 20:
        return None
    done = distance_nm(origin["lat"], origin["lon"], p["lat"], p["lon"])
    left = distance_nm(p["lat"], p["lon"], dest["lat"], dest["lon"])
    misfit = done + left - total
    limit = max(60, total * 0.12)
    rate, low = p["rate"] or 0, (p["altitude"] or 99999) < 15000
    if low and min(done, left) < 60:
        # Near an airport, climbing means leaving it and descending means arriving.
        if done < left and rate < -400 or left < done and rate > 400:
            misfit += 100
    if left > 40 and done > 40 and p["track"] is not None:
        if angle_between(p["track"], bearing(p["lat"], p["lon"], dest["lat"], dest["lon"])) > 100:
            misfit += 200
    return misfit if misfit <= limit else None


def leg_rank(origin, dest, p):
    """Orders believable legs. Out-and-back flights fit the position equally well both ways, and a plane
    held level near the airport gives no climb or descent to go by, so flying toward the destination counts."""
    misfit = leg_misfit(origin, dest, p)
    if misfit is None or p["track"] is None:
        return misfit
    return misfit + 40 * angle_between(p["track"], bearing(p["lat"], p["lon"], dest["lat"], dest["lon"])) / 180


def best_route(answers, plane):
    """The leg, from any source, that best matches the aircraft. None if none is believable."""
    best = None   # (rank, origin, destination); lower is better
    for answer in answers:
        stops = (answer or {}).get("stops") or []
        for a, b in zip(stops, stops[1:]):
            rank = leg_rank(a, b, plane)
            if rank is not None and (best is None or rank < best[0]):
                best = (rank, a, b)
    return best and flagged(best[1], best[2])


class Lookup:
    def __init__(self, cache_path, routes=True, online=True, frames=None):
        self.airframes = frames
        self.cache = Cache(cache_path)
        self.routes, self.online = routes, online
        self.jobs, self.pending, self.retry = queue.Queue(), set(), {}
        self.settled = {}   # (hex, callsign) -> route, so a row does not change its mind mid-flight
        for _ in range(2):
            threading.Thread(target=self._work, daemon=True).start()

    def want(self, key, fetch, arg, keep_s):
        found, value = self.cache.get(key)
        if not found and self.online and key not in self.pending and self.retry.get(key, 0) < time.time():
            self.pending.add(key)
            self.jobs.put((key, fetch, arg, keep_s))
        return found, value

    def _work(self):
        while True:
            key, fetch, arg, keep_s = self.jobs.get()
            try:
                self.cache.put(key, fetch(arg), keep_s)
            except (NotFound, KeyError, TypeError, IndexError):
                self.cache.put(key, None, DAY / 4)
            except Exception:
                self.retry[key] = time.time() + RETRY_S
            self.pending.discard(key)
            time.sleep(0.3)

    def keeps(self, flight, route, p):
        """True if the route already shown should stay. Only a clear climb or descent overturns it."""
        old = self.settled.get(flight)
        if not old:
            return False
        was, now = (leg_rank(r["origin"], r["destination"], p) for r in (old, route))
        return was is not None and was - now < 60

    def identify(self, p):
        """Adds only what belongs to the airframe and callsign, for the logbook. Routes are looked up for shown flights only."""
        self._airframe(p)
        self._name(p, None)
        return p

    def _airframe(self, p):
        a = self.airframes and self.airframes.get(p["hex"]) or {}
        listed, model = p["type"], None
        if not p["type"] or not p["registration"]:
            _, extra = self.want("type:" + p["hex"], fetch_type, p["hex"], 30 * DAY)
            extra = extra or {}
            # The two sources naming different registrations means one is out of date. The database is newer.
            if not a.get("registration") or extra.get("registration") in (None, a["registration"]):
                listed, model = listed or extra.get("type"), extra.get("model")
            p["registration"] = p["registration"] or a.get("registration") or extra.get("registration")
        best = self.airframes.best(listed, p) if self.airframes else listed
        p["model"] = model if best and best == listed and model else a.get("model") if best == a.get("type") else None
        p["type"] = best
        name, p["built"] = self.airframes.kind(best) if self.airframes else (None, None)
        p["model"] = p["model"] or name
        p["year"], p["owner"] = a.get("year"), a.get("owner")
        p["kind"] = airframes.ARMED if a.get("military") or airframes.military(p["hex"]) else airframes.POLICED if a.get("police") else None

    @staticmethod
    def _name(p, answer):
        """Flight number, who flies it, and whether it is commercial, private, military or police."""
        cs, number = p["callsign"], (answer or {}).get("number")
        p["flight"], p["airline"] = cs or p["registration"] or p["hex"], None
        if p["kind"] == airframes.ARMED:
            p["airline"] = airframes.operator(p)
            return
        if p["kind"] != airframes.POLICED and is_airline(cs):
            name, iata = airlines.lookup(cs[:3])
            p["airline"] = name or (answer or {}).get("airline")
            if cs[:3] not in airlines.PRIVATE_FLEETS:
                # "DL2802" is shown as "DL 2802" so codes such as F9 stay readable.
                own = airlines.flight_number(cs, iata)   # the online tables have old codes for some airlines, and leave out others
                p["flight"] = f"{number[:2]} {number[2:]}" if number and own == cs and not number[:2].isdigit() else own
                if p["airline"] or airframes.AIRLINER.match(p["type"] or ""):
                    p["kind"] = airframes.COMMERCIAL
        p["kind"] = p["kind"] or airframes.unnamed(p)
        p["airline"] = p["airline"] or p["owner"]

    def describe(self, p):
        """Adds airline, flight number, route, type and registration to an aircraft."""
        self._airframe(p)
        cs = p["callsign"]
        p["route"], p["route_state"] = None, p["kind"] or (airframes.PRIVATE if airframes.unnamed(p) == airframes.PRIVATE else "unknown")
        if p["kind"] or not is_airline(cs) or cs[:3] in airlines.PRIVATE_FLEETS:
            self._name(p, None)
            return p
        answers, waiting = [], False
        if self.routes:
            for key, fetch in (("adsbdb2:", fetch_adsbdb), ("vrs2:", fetch_vrs)):   # 2: with countries
                found, value = self.want(key + cs, fetch, cs, DAY)
                waiting |= not found
                answers.append(value)
        self._name(p, answers[0] if answers else None)
        flight = (p["hex"], cs)
        if not waiting:
            route = best_route(answers, p)
            if route and not self.keeps(flight, route, p):
                if len(self.settled) > 2000:
                    self.settled.clear()
                self.settled[flight] = route
        p["route"] = self.settled.get(flight)
        p["route_state"] = "known" if p["route"] else "waiting" if waiting and self.online else "unknown"
        return p
