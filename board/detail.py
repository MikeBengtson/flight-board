"""Everything known about one flight, for the tray that a phone opens on the display: live readings, route or filed plan, aircraft, history and a photo.

Photos come from airport-data.com, small and with the photographer's name. Filed flight plans come from FlightAware, only with
the owner's own key, only when somebody opens a flight, and only up to a monthly number of lookups.
"""
import io
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

from .feeds import USER_AGENT, NotFound, get_json
from .look import MONTHLY, units

PHOTOS = "https://airport-data.com/api/ac_thumb.json?m={hex}&n=1"
AERO = "https://aeroapi.flightaware.com/aeroapi/flights/{ident}?max_pages=1"
OPEN_S = 180          # how long the display shows a flight after the last touch
FRESH_S = 600         # a flight plan is asked for again after this, if the flight is still open
RETRY_S = 120
HOW = {"adsb": "ADS-B", "adsr": "ADS-B relay", "mlat": "MLAT", "tisb": "TIS-B", "mode": "Mode S"}   # how its position reached the receiver
LARGEST = 3_000_000
log = logging.getLogger("board.detail")


def photo(hexid):
    """(picture bytes, photographer, page) or None."""
    try:
        found = (get_json(PHOTOS.format(hex=quote(hexid))).get("data") or [None])[0]
    except NotFound:
        return None
    if not found:
        return None
    where = urlsplit(str(found.get("image")))
    if where.scheme != "https" or where.hostname not in ("airport-data.com", "www.airport-data.com", "image.airport-data.com"):
        return None
    with urllib.request.urlopen(urllib.request.Request(where.geturl(), headers={"User-Agent": USER_AGENT}), timeout=10) as r:
        raw = r.read(LARGEST + 1)
    if len(raw) > LARGEST:
        return None
    from PIL import Image   # drawn again here, so only a real picture is passed on
    with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
        if im.width * im.height > 12_000_000:
            return None
        im = im.convert("RGB")
        im.thumbnail((900, 700))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    link = str(found.get("link") or "")
    return out.getvalue(), str(found.get("photographer") or "Unknown")[:60], link if re.match(r"https?://(www\.)?airport-data\.com/", link) else None


def moment(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except (AttributeError, ValueError):
        return None


def place(a):
    a = a if isinstance(a, dict) else {}
    code = a.get("code_iata") or a.get("code_lid") or a.get("code_icao") or a.get("code")
    return {"code": str(code), "city": str(a.get("city") or a.get("name") or "")[:40]} if code else None


def current(flights, now):
    """The flight that is in the air now, or else the one nearest in time."""
    def order(f):
        off, on = moment(f.get("actual_off")), moment(f.get("actual_on"))
        start = off or moment(f.get("estimated_off")) or moment(f.get("scheduled_off")) or 0
        return not (off and not on), bool(f.get("cancelled")), abs(start - now)
    flights = [f for f in flights if isinstance(f, dict) and not f.get("position_only")]
    return min(flights, key=order, default=None)


def plan(ident, key, now=None):
    """The filed plan of a flight in plain terms, or None."""
    req = urllib.request.Request(AERO.format(ident=quote(ident, safe="")), headers={"x-apikey": key, "Accept": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=10) as r:
        import json
        f = current((json.loads(r.read(LARGEST)).get("flights") or []), now or time.time())
    if not f:
        return None
    first = lambda *names: next(((n.split("_")[0], moment(f[n])) for n in names if moment(f.get(n))), None)
    words = lambda name, most=30: str(f[name])[:most] if f.get(name) not in (None, "") else None
    whole = lambda name: int(f[name]) if isinstance(f.get(name), (int, float)) and not isinstance(f.get(name), bool) else None
    return {"origin": place(f.get("origin")), "destination": place(f.get("destination")), "route": words("route", 400), "status": words("status", 60),
            "altitude": whole("filed_altitude") and whole("filed_altitude") * 100, "speed": whole("filed_airspeed"), "miles": whole("route_distance"), "time_s": whole("filed_ete"),
            "left": first("actual_off", "actual_out", "estimated_off", "scheduled_off", "estimated_out", "scheduled_out"),
            "lands": first("actual_on", "actual_in", "estimated_on", "scheduled_on", "estimated_in", "scheduled_in"),
            "from_gate": words("gate_origin"), "to_gate": words("gate_destination"), "progress": whole("progress_percent")}


class Details:
    """Fetches what is not known yet in the background. Nothing is asked until somebody opens a flight."""

    def __init__(self, online=True):
        self.online, self.lock = online, threading.Lock()
        self.photos, self.plans, self.busy, self.later = OrderedDict(), OrderedDict(), set(), {}
        self.problem = None
        self.used = lambda: True   # takes one lookup from this month's number. False when none is left

    def _want(self, shelf, key, fetch, keep):
        with self.lock:
            if key in shelf and time.time() - shelf[key][0] < keep:
                return True, shelf[key][1]
            if not self.online or (id(shelf), key) in self.busy or self.later.get((id(shelf), key), 0) > time.time():
                return key in shelf or (id(shelf), key) in self.later, shelf.get(key, (0, None))[1]
            self.busy.add((id(shelf), key))
        threading.Thread(target=self._fetch, args=(shelf, key, fetch), daemon=True).start()
        return key in shelf, shelf.get(key, (0, None))[1]

    def _fetch(self, shelf, key, fetch):
        try:
            found = fetch()
            with self.lock:
                shelf[key] = time.time(), found
                while len(shelf) > 24:
                    shelf.popitem(last=False)
        except Exception as e:
            log.info("no detail for %s: %s", key, e)
            self.later[(id(shelf), key)] = time.time() + RETRY_S
        finally:
            self.busy.discard((id(shelf), key))

    def photo(self, hexid):
        """(answered yet, (picture, photographer, page) or None)."""
        return self._want(self.photos, hexid, lambda: photo(hexid), 86400)

    def plan(self, ident, key):
        """(answered yet, plan or None). The problem, if any, is in self.problem."""
        if not key or not ident:
            return True, None

        def ask():
            if not self.used():
                self.problem = "This month's flight plan lookups are used up."
                raise RuntimeError(self.problem)
            try:
                found = plan(ident, key)
                self.problem = None
                return found
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                self.problem = {401: "FlightAware did not accept the key.", 403: "FlightAware did not accept the key.", 429: "FlightAware asks to wait before the next lookup."}.get(e.code, "FlightAware did not answer.")
                raise
            except Exception:
                self.problem = "FlightAware did not answer."
                raise
        return self._want(self.plans, ident, ask, FRESH_S)


def tidy_key(value):
    """(key, problem). Blank removes it."""
    value = str(value or "").strip()
    return (value, None) if not value or re.fullmatch(r"[A-Za-z0-9_-]{16,80}", value) else (None, "That does not look like an AeroAPI key.")


def tidy_limit(value):
    try:
        value = int(value)
        if 0 < value <= MONTHLY[1]:
            return value, None
    except (TypeError, ValueError):
        pass
    return None, f"The monthly limit can be 1 to {MONTHLY[1]:,}. That is as many as FlightAware gives free."


def sheet(p, look, now, book=None, filed=None, answered=True, problem=None, keyed=False, picture=None):
    """The words for one flight, the same on the display and the phone: {title, ..., live, sections: [{title, note, facts, text, rows}]}."""
    from . import pages, poster
    m, sections = p.get("more") or {}, []
    known = lambda pairs: [[k, v] for k, v in pairs if v not in (None, False, "", "–")]
    ends = lambda r: {k: {"code": r[k]["code"], "city": r[k].get("city") or "", "flag": r[k].get("flag"), "home": bool(r[k].get("home"))} for k in ("origin", "destination")}
    lost = p.get("lost_s") or 0
    out = {"hex": p["hex"], "title": p["flight"], "airline": p.get("airline"), "type": p.get("type_name"), "registration": p.get("registration"), "kind": p.get("kind"), "new": bool(p.get("new")),
           "picture": p.get("picture"), "shape": p.get("shape") or "jet", "right": poster.faces_right(p), "photo": bool(picture), "photographer": picture and picture[1], "photo_page": picture and picture[2],
           "lost": f"Last heard {pages.moment(now - lost)}" if lost > 60 or p.get("remembered") else None}
    unit = lambda pair: " ".join(x for x in pair if x)
    readings = poster.stats({**p, "altitude": p.get("altitude") or 0, "distance": p.get("distance") or 0}, look)
    if p.get("distance") is None:
        readings = (("–", ""), ""), *readings[1:]
    if p.get("altitude") is None:
        readings = readings[0], (("–", ""), ""), *readings[2:]
    out["live"] = [["Distance", unit(readings[0][0])], ["Altitude", unit(readings[1][0])], ["Speed", unit(readings[3][0])], ["Heading", unit(readings[2][0])]] \
        + [[k, v] for k, v in poster.details(p, look) if k in ("Climb rate", "Squawk")]
    past = p.get("remembered")
    if past:   # nothing is live: what its latest flight came to
        read = units(look, p.get("turned"))
        out["live"] = [[k, "–" if v is None else unit(how(v, read))] for k, v, how in (("Closest", past["closest"], poster.far), ("Farthest", past["farthest"], poster.far), ("Lowest", past["lowest"], poster.height))]
    # what else the aircraft sends, live too. Many leave some of it out, so only what is known is listed, the most telling first
    extra = dict(poster.details(p, look))
    out["air"] = known([("Selected altitude", extra["Selected altitude"]), ("Selected heading", m.get("toward") is not None and f"{round(m['toward']) % 360:03d}°"), ("Signal", extra["Signal"]),
                        ("GPS altitude", m.get("gps") is not None and unit(poster.height(m["gps"], units(look, p.get("turned"))))), ("Wind", extra["Wind"]), ("Outside air", extra["Outside air"]), ("Mach", extra["Mach"]),
                        ("Indicated airspeed", extra["Indicated airspeed"]), ("Position from", HOW.get((m.get("from") or "").split("_")[0])),
                        ("Last position", m.get("placed") is not None and f"{round(m['placed'])} s ago"), ("Messages", p.get("messages") and f"{round(p['messages']):,}")])
    timed = lambda t: poster.clock(t, look)
    route = p.get("route")
    if filed and (filed["route"] or filed["origin"] and filed["destination"]):
        flags = {e["code"]: e for e in (route or {}).values()} if route else {}
        out["ends"] = {k: {**filed[k], "flag": flags.get(filed[k]["code"], {}).get("flag"), "home": bool(flags.get(filed[k]["code"], {}).get("home"))} for k in ("origin", "destination")} \
            if filed["origin"] and filed["destination"] else ends(route) if route else None
        hours = filed["time_s"] and f"{filed['time_s'] // 3600} h {filed['time_s'] % 3600 // 60} min"
        when = {"actual": "", "estimated": " (expected)", "scheduled": " (scheduled)"}
        sections.append({"title": "Flight plan", "note": "Filed with air traffic control, from FlightAware", "text": filed["route"], "facts": known([
            ("Status", filed["status"]), ("Takeoff", filed["left"] and timed(filed["left"][1]) + when[filed["left"][0]]), ("Landing", filed["lands"] and timed(filed["lands"][1]) + when[filed["lands"][0]]),
            ("Filed altitude", filed["altitude"] and unit(poster.height(filed["altitude"], look))), ("Filed speed", filed["speed"] and unit(poster.pace(filed["speed"], look))), ("Time in the air", hours),
            ("Route length", filed["miles"] and f"{filed['miles'] * {'mi': 1, 'km': 1.609344, 'nm': .868976}[look['distance_unit']]:,.0f} {look['distance_unit']}"), ("From gate", filed["from_gate"]), ("To gate", filed["to_gate"])])})
    else:
        j, at = p.get("journey") or {}, p.get("airport")
        facts = known([("Took off", j.get("took_off") and timed(j["took_off"]) + " (est.)"), ("Lands", j.get("lands") and timed(j["lands"]) + " (est.)"),
                       (at and ("Landing at" if at["way"] == "to" else "Took off from"), at and f"{at['name']} ({at['code']})")])
        e, often = p.get("expect"), lambda n: f"{n:,} times" if n > 1 else "once"
        if e:
            facts += known([("Should be heard here", f"about {e['minutes']} min after takeoff" if e["minutes"] else "soon after takeoff"),
                            ("Because", f"this flight was heard here {often(e['times'])}" if e["by"] == "flight" else f"flights to {route['destination']['city'] if route else 'that city'} were heard here {often(e['times'])}")])
        if route:
            out["ends"] = ends(route)
        note = problem or ("Looking for a filed plan" if keyed and not answered else "No filed plan was found. " if keyed else "") if not route else \
            problem or ("Looking for a filed plan. " if keyed and not answered else "") + "The usual route of this flight number, not a filed plan"
        if past:
            note = "The route of its latest flight here" if route else "The route of its latest flight here is not known."
        if not route and not note:
            note = "No published route. Small and private aircraft rarely have one."
        sections.append({"title": "Route", "note": note.strip(), "facts": facts})
    sections.append({"title": "Aircraft", "facts": known([("Tail number", p.get("registration")), ("Type", p.get("type_name")), ("Type code", p.get("type")), ("Owner", p.get("owner")),
                     ("Built", str(p["year"]) if p.get("year") else None), ("Type first flew", pages.flew(book["first_flew"]) if book else None), ("Aircraft ID", p["hex"]), ("Flown as", p.get("callsign"))])})
    if book:
        sections.append({"title": "Heard here before" if book["visits"] > 1 else "First time heard here",
                         "facts": known([("First time", pages.moment(book["first_seen"])), ("Visits", pages.times(book["visits"])), ("Closest", pages.miles(book["closest"]))]),
                         "rows": [[pages.moment(v["start"]), v["flight"] or "–", pages.trip(v) or "", pages.miles(v["closest"])] for v in book["log"][:12]]})
    out["sections"] = [s for s in sections if s["facts"] or s.get("note") or s.get("text")]
    return out
