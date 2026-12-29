"""The airports the owner cares about: their home airport and others nearby.

Their codes stand out wherever a route is shown. Most private flights publish no route, so for those the
board watches what the antenna hears: low, close to one of these airports, and coming down toward it or
climbing away from it.
"""
import csv
import io
import re

from .feeds import NotFound, get_text
from .geo import angle_between, bearing, distance_nm

LIST = "https://raw.githubusercontent.com/vradarserver/standing-data/main/airports/schema-01/{one}/{two}.csv"
CODE = re.compile(r"[A-Z0-9]{3,4}\Z")
MOST = 6
KEEP_S = 365 * 86400
NEAR_NM = 6          # farther out, a low aircraft could be headed anywhere
SURE = 4             # readings that must agree
FORGET_S = 900


def parse(words):
    """(codes, problem). The first is the home airport."""
    codes = list(dict.fromkeys(re.split(r"[\s,;]+", str(words).upper().strip(" ,;")))) if str(words).strip(" ,;") else []
    for c in codes:
        if not CODE.match(c):
            return None, f"\u201c{c[:12]}\u201d is not an airport code. Use three or four letters, such as ATL."
    return (codes, None) if len(codes) <= MOST else (None, f"The list holds up to {MOST} airports.")


def fetch(code):
    """One airport by the code people use. The list is in small files by the first two letters of the four-letter code."""
    for full in ([code] if len(code) == 4 else ["K" + code, "C" + code, "P" + code]):   # United States, Canada, Alaska and Hawaii
        try:
            rows = csv.DictReader(io.StringIO(get_text(LIST.format(one=full[0], two=full[:2]))))
        except NotFound:
            continue
        for r in rows:
            if full == r["ICAO"] or code == r["IATA"]:
                return {"icao": r["ICAO"], "iata": r["IATA"], "name": re.sub(r"\s+(International )?Airport$", "", r["Name"]), "city": r["Location"],
                        "lat": float(r["Latitude"]), "lon": float(r["Longitude"]), "feet": float(r["AltitudeFeet"] or 0)}
    raise NotFound(code)


def sign(p, a):
    """"to" or "from" when this one reading looks like a landing at or a takeoff from the airport, or None."""
    if p["lat"] is None or p["ground"] or None in (p["altitude"], p["rate"], p["track"]):
        return None
    away, high = distance_nm(a["lat"], a["lon"], p["lat"], p["lon"]), p["altitude"] - a["feet"]
    if away > NEAR_NM:
        return None
    if p["rate"] < -200 and high < 350 * away + 600 and (away < 1 or angle_between(p["track"], bearing(p["lat"], p["lon"], a["lat"], a["lon"])) < 25):
        return "to"
    if p["rate"] > 300 and high < min(4000, 1000 * away + 800) and (away < 1 or angle_between(p["track"], bearing(a["lat"], a["lon"], p["lat"], p["lon"])) < 45):
        return "from"
    return None


class Airports:
    def __init__(self, lookup):
        self.lookup, self.seen = lookup, {}

    def list(self, cfg):
        """Every airport on the list, in its order. state is found, looking, or unknown."""
        out = []
        for code in parse(cfg.get("airports", {}).get("watch") or "")[0] or []:
            found, a = self.lookup.want("airport:" + code, fetch, code, KEEP_S)
            out.append({"code": code, "state": "found" if a else "unknown" if found else "looking", **(a or {})})
        return out

    def note(self, planes, mine, now):
        """Watches all aircraft for landings and takeoffs."""
        mine = [a for a in mine if a["state"] == "found"]
        for p in planes:
            hits = [(distance_nm(a["lat"], a["lon"], p["lat"], p["lon"]), way, a) for a in mine for way in [sign(p, a)] if way]
            if hits:
                _, way, a = min(hits, key=lambda h: h[0])
                t = self.seen.setdefault(p["hex"], {"what": None, "next": None, "count": 0})
                t["at"] = now
                t["count"] = t["count"] + 1 if t["next"] == (a["code"], way) else 1
                t["next"] = a["code"], way
                if t["count"] >= SURE:
                    t["what"] = {"code": a["code"], "name": a["name"], "way": way}
            elif p["hex"] in self.seen:
                self.seen[p["hex"]]["at"] = now
        codes = {a["code"] for a in mine}
        for key in [k for k, t in self.seen.items() if now - t["at"] > FORGET_S or t["what"] and t["what"]["code"] not in codes]:
            del self.seen[key]

    def tell(self, p, mine):
        """Marks the ends of the route that are on the list, or adds the airport that a flight without a route uses."""
        r, p["airport"] = p["route"], None
        if r:
            known = {c: a for a in mine for c in (a["code"], a.get("icao"), a.get("iata")) if c}
            p["route"] = {k: {**end, "home": end["code"] in known, "feet": known.get(end["code"], {}).get("feet")} for k, end in r.items()}   # a copy: the lookup keeps its own
        elif p.get("route_state") != "waiting":
            p["airport"] = (self.seen.get(p["hex"]) or {}).get("what")
        return p
