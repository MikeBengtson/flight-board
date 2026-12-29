"""Invented flights around your location, so the screen can be tried with no antenna or internet."""
import gzip
import json
import math
import time
from functools import lru_cache
from pathlib import Path

# callsign, type, registration, altitude, feet/min, knots, track, miles out, bearing, loop seconds
FLIGHTS = [
    ("DAL2802", "B712", "N001DM", 11500, -1200, 312, 142, 3.0, 320, 160),
    ("SWA1467", "B738", "N002DM", 6300, 1900, 285, 318, 5.0, 170, 170),
    ("DAL0295", "A359", "N003DM", 10900, 1700, 331, 344, 6.0, 200, 190),
    ("EDV5071", "CRJ9", "N004DM", 8200, -900, 268, 128, 8.0, 300, 210),
    ("FFT2210", "A20N", "N005DM", 12000, -1100, 305, 140, 11.0, 330, 220),
    ("N172DM", "C172", "N172DM", 2800, 0, 104, 45, 11.4, 80, 400),
]
AIRPORTS = {
    "ATL": ("Atlanta", 33.6367, -84.4281), "BNA": ("Nashville", 36.1245, -86.6782),
    "MDW": ("Chicago", 41.786, -87.7524), "SEA": ("Seattle", 47.449, -122.309), "HND": ("Tokyo", 35.5523, 139.78),
    "XNA": ("Fayetteville", 36.2819, -94.3068), "DEN": ("Denver", 39.8617, -104.673),
}
ROUTES = {"DAL2802": ("BNA", "ATL"), "SWA1467": ("ATL", "MDW"), "DAL0295": ("ATL", "HND"),
          "EDV5071": ("XNA", "ATL"), "FFT2210": ("DEN", "ATL")}

# At Atlanta's airport. Landing: from where on which runway, and how many seconds behind the one before. The runways' ends come from the bundled map.
LANDING = [("DAL1204", "B739", "26R", 0), ("SWA880", "B738", "26R", 95), ("EDV4417", "CRJ9", "28", 40), ("DAL66", "A333", "27L", 120), ("FFT1733", "A20N", "28", 150)]
LEAVING = [("DAL931", "A321", "27R", 20), ("DAL418", "B752", "26L", 80), ("SWA2350", "B737", "27R", 130)]
PARKED = [("DAL2017", "B712", 33.6412, -84.4303, 90), ("DAL1550", "A321", 33.6402, -84.4366, 270), ("DAL88", "B763", 33.6396, -84.4239, 180), ("SWA41", "B738", 33.6425, -84.4405, 0),
          ("DAL709", "B739", 33.6331, -84.4210, 95), ("EDV3920", "CRJ9", 33.6479, -84.4350, 270)]
ROUTES |= {"DAL1204": ("SEA", "ATL"), "SWA880": ("MDW", "ATL"), "EDV4417": ("BNA", "ATL"), "DAL66": ("HND", "ATL"), "FFT1733": ("DEN", "ATL"),
           "DAL931": ("ATL", "SEA"), "DAL418": ("ATL", "DEN"), "SWA2350": ("ATL", "BNA")}


@lru_cache(maxsize=1)
def layout():
    """The map of Atlanta's airport, from OpenStreetMap, for when there is no internet."""
    return json.loads(gzip.decompress((Path(__file__).parent / "atl.json.gz").read_bytes()))


def traffic(now):
    """Invented flights that land at, leave and wait at Atlanta's airport."""
    from .aircraft import parse
    from .geo import bearing
    ends, out = {}, []
    for r in layout()["runways"]:
        for i, name in enumerate(r["names"]):
            a, b = r["ends"][i], r["ends"][1 - i]
            ends[name] = a, bearing(*a, *b)
    fly = lambda i, cs, kind, lat, lon, **more: out.append({"hex": f"dea{i:03x}", "flight": cs, "t": kind, "r": f"N1{i:02d}DM", "category": "A3", "lat": lat, "lon": lon, **more})
    for i, (cs, kind, runway, late) in enumerate(LANDING + LEAVING):
        (lat, lon), way = ends[runway]
        s = (now + late) % 260
        landing = i < len(LANDING)
        miles = (225 - s) * .0417 if landing else -(s * s * .00035 if s < 60 else 1.26 + (s - 60) * .06)   # before the start of the runway, or beyond it
        along = math.radians(way)
        lat, lon = lat - miles * math.cos(along) / 69.05, lon - miles * math.sin(along) / (69.17 * math.cos(math.radians(lat)))
        low = miles < 0 if landing else s < 45
        fly(i, cs, kind, lat, lon, track=way, gs=max(20, 150 - max(0, -miles) * 70) if landing else min(270, 20 + s * 3),
            **({"alt_baro": "ground"} if low else {"alt_baro": round((1026 + (miles * 318 if landing else (s - 45) * 38)) / 25) * 25, "baro_rate": -750 if landing else 2300}))
    for i, (cs, kind, lat, lon, way) in enumerate(PARKED, 40):
        fly(i, cs, kind, lat, lon, track=way, gs=8, alt_baro="ground")
    return parse({"now": now, "aircraft": out})


def field():
    """An airport view with invented flights, for previews and the pictures in the guides."""
    from . import airfield, look
    from .pictures import Pictures

    class Known:
        online = False
        want = staticmethod(lambda *_: (True, layout()))
    now, art = 1e9 + 170, Pictures(Path(__file__).parent.parent / "web" / "art")
    a = {"code": "ATL", "iata": "ATL", "icao": "KATL", "name": "Hartsfield Jackson Atlanta", "city": "Atlanta", "lat": 33.6367, "lon": -84.4281, "feet": 1026}
    place = lambda code: {"code": code, "city": AIRPORTS[code][0], "lat": AIRPORTS[code][1], "lon": AIRPORTS[code][2], "flag": None, "home": code == "ATL"}
    lines = {"DAL": "DL", "SWA": "WN", "EDV": "9E", "FFT": "F9"}

    def describe(p):
        ends = ROUTES.get(p["callsign"])
        return art.describe({**p, "flight": f"{lines[p['callsign'][:3]]} {p['callsign'][3:]}", "airline": None, "kind": "commercial", "model": None, "built": None, "year": None, "owner": None, "airport": None,
                             "route": ends and {"origin": place(ends[0]), "destination": place(ends[1])}, "route_state": "known" if ends else "unknown"})
    f = airfield.Airfield(Known, online=False)
    f.demo = traffic
    for ago in range(40, -1, -8):
        f.keep(a, now - ago)
        out = f.report(a, [], look.tidy({}), now - ago, describe, 10, expect=lambda flight, to: {"DL 931": {"by": "flight", "times": 4, "minutes": 6}}.get(flight) or to and {"by": "city", "times": 9, "minutes": 7 + len(to["city"]) % 4})
    return out


def payload(loc, now):
    out = []
    for i, (cs, t, reg, alt, rate, kt, track, miles, brg, loop) in enumerate(FLIGHTS):
        s = (now + i * 37) % loop - loop / 2
        north = miles * math.cos(math.radians(brg)) + kt * 1.15078 / 3600 * s * math.cos(math.radians(track))
        east = miles * math.sin(math.radians(brg)) + kt * 1.15078 / 3600 * s * math.sin(math.radians(track))
        out.append({"hex": f"de0{i:03x}", "flight": cs, "t": t, "r": reg, "gs": kt, "track": track,
                    "alt_baro": round((alt + rate * s / 60) / 25) * 25, "baro_rate": rate, "category": "A3", "rssi": round(-9 - miles * 1.6 + math.sin(now / 9 + i), 1), "messages": round(now % 1e6 * 3) + i, "seen": 0,
                    "lat": loc["lat"] + north / 69.05,
                    "lon": loc["lon"] + east / (69.17 * math.cos(math.radians(loc["lat"])))})
    return {"now": now, "aircraft": out}


def fill_routes(cache):
    for code, name, lat, lon, feet in (("ATL", "Hartsfield Jackson Atlanta", 33.6367, -84.4281, 1026), ("PDK", "DeKalb Peachtree", 33.8756, -84.302, 1003)):
        cache.put("airport:" + code, {"icao": "K" + code, "iata": code, "name": name, "city": "Atlanta", "lat": lat, "lon": lon, "feet": feet}, 9e8)
    cache.put("airfield:ATL", layout(), 9e8)
    def stop(code):
        city, lat, lon = AIRPORTS[code]
        return {"code": code, "city": city, "lat": lat, "lon": lon, "country": "jp" if code == "HND" else "us"}
    for cs, (a, b) in ROUTES.items():
        cache.put("vrs2:" + cs, {"stops": [stop(a), stop(b)], "number": None, "airline": None}, 9e8)
        cache.put("adsbdb2:" + cs, None, 9e8)


def radar(loc=None):
    """A radar picture with a few minutes of invented flights behind it, for the style pictures."""
    from .aircraft import parse
    from .radar import Radar
    r, now = Radar(loc or {"lat": 33.6407, "lon": -84.4277}), time.time()
    for ago in range(140, -1, -7):
        r.note(parse(payload(r.loc, now - ago)), now - ago)
    r.named([{"hex": t["hex"], "type": t["type"], "picture": f"art/{art}.webp"} for t, art in zip(r.seen.values(), ("B712-DAL", "B738-SWA", "A359-DAL", "CRJ9", "A20N-FFT", "C172"))])
    return r


def samples():
    """A few finished flights, for previews when nothing is in the air and for the style pictures on the admin page."""
    now, out = time.time(), []
    place = lambda code: {"code": code, "city": AIRPORTS[code][0], "lat": AIRPORTS[code][1], "lon": AIRPORTS[code][2]}
    for i, (flight, line, kind, name, art, reg, ends, way, feet, rate, track, knots, miles, wx) in enumerate((
            ("WN 1467", "Southwest Airlines", "commercial", "Boeing 737-800", "B738-SWA", "N002DM", ("ATL", "DEN"), "departing", 6300, 1900, 318, 285, 3.8, ("few", 4, 9)),
            ("DL 2802", "Delta Air Lines", "commercial", "Airbus A321", "A321-DAL", "N001DM", ("SEA", "ATL"), "arriving", 11500, -1200, 142, 312, 5.1, ("rain", 12, 11)),
            ("N172DM", None, "private", "Cessna 172", "C172", "N172DM", None, None, 2800, 0, 45, 104, 7.4, None),
            ("F9 2210", "Frontier Airlines", "commercial", "Airbus A320neo", "A20N-FFT", "N005DM", ("DEN", "ATL"), "arriving", 12000, -1100, 140, 305, 9.0, ("rain", 12, 11)),
            ("DL 295", "Delta Air Lines", "commercial", "Boeing 757-200", "B752-DAL", "N003DM", ("ATL", "BNA"), "departing", 10900, 1700, 344, 331, 11.2, ("snow", -1, 14)))):
        out.append({"hex": f"DEC{i:03X}", "callsign": {"WN": "SWA", "DL": "DAL", "F9": "FFT"}.get(flight[:2], "N17") + flight[-3:], "flight": flight, "airline": line, "kind": kind,
                    "type_name": name, "picture": f"art/{art}.webp", "shape": "jet", "registration": reg, "altitude": feet, "rate": rate, "track": track, "speed": knots,
                    "speed_kind": "ground", "distance": miles, "bearing": track, "signal": -14.2, "new": i == 2, "year": None, "route_state": None if ends else "private",
                    "route": ends and {"origin": place(ends[0]), "destination": place(ends[1])}, "more": {},
                    "journey": {"way": way, "took_off": now - 480 if way == "departing" else None, "lands": now + 1500 if ends else None, "first": now - 480, "messages": 1200,
                                "points": [[now - 300 + 6 * n, feet - rate * (49 - n) / 10, -16 + 3 * math.sin(n / 7 + i) + (n * 7 % 5) / 5] for n in range(50)]},
                    "weather": wx and {"sky": wx[0], "c": wx[1], "wind": wx[2]}})
    return out


def day(now):
    """Invented counts for the stats, for the sample pictures and the tests."""
    hours = [24, 31, 38, 44, 41, 47, 58, 61, 49, 52, 46, 33, 18, 6, 4, 3, 3, 5, 14, 29, 42, 51, 48, 30]
    named = lambda **counts: [{"name": n.replace("_", " "), "aircraft": c} for n, c in counts.items()]
    return {"hours": [{"at": now - 3600 * (23 - i), "hour": (i + 11) % 24, "aircraft": n} for i, n in enumerate(hours)],
            "aircraft": 512, "new": 37, "total": 4280, "models": 61, "airlines": 31, "countries": 14, "no_kind": 8, "no_model": 2, "no_destination": 61,
            "kinds": {"commercial": 388, "private": 104, "military": 9, "police": 3},
            "closest": {"miles": .8, "name": "DL 2802"}, "farthest": {"miles": 142.0, "name": "UA 618"},
            "continents": {"North America": 301, "South America": 6, "Europe": 14, "Asia": 5, "Africa": 1, "Oceania": 0},
            "top_airlines": named(Delta_Air_Lines=142, Southwest_Airlines=63, American_Airlines=41, United_Airlines=32, Frontier_Airlines=21),
            "top": [{"name": n, "aircraft": c} for n, c in (("Boeing 737-800", 64), ("Airbus A321", 52), ("Boeing 717-200", 45), ("Boeing 737-900ER", 38), ("Airbus A320", 31),
                                                              ("Bombardier CRJ900", 29), ("Airbus A220-100", 22), ("Boeing 757-200", 19), ("Cessna 172", 15), ("Airbus A350-900", 11))]}
