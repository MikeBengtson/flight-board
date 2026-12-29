"""Which departures from the owner's airport will probably be heard at home, and how many minutes after takeoff.

It rests only on what the own radio heard before: the same flight, or others from there to the same city. Nothing online
goes in. When a flight took off is not heard, so it is worked out from where its first position was. Needs no Pillow.
"""
import logging
import threading
import time
from statistics import median

from .geo import distance_nm

DAYS = 30                    # how far back the logbook counts. Routes and numbers change with the seasons
COUNT_S = 600                # how long a count of the logbook is good for
NM_MIN, FEET_MIN = 3.6, 2000   # how fast a departure gets away and climbs in its first minutes
FAR_NM, HIGH_FT, SINK = 80, 25000, -500   # first heard beyond this, it says nothing about the time since takeoff
log = logging.getLogger("board.flyover")


def flown(spot, origin):
    """About how many seconds ago a flight took off when it was at this spot (lat, lon, altitude, climb), or None."""
    lat, lon, high, rate = spot
    if high is None or origin.get("lat") is None or (rate or 0) < SINK:
        return None
    away, up = distance_nm(origin["lat"], origin["lon"], lat, lon), max(0, high - (origin.get("feet") or 0))
    return None if away > FAR_NM or up > HIGH_FT else round(max(away / NM_MIN, up / FEET_MIN) * 60)


class Flyovers:
    def __init__(self, logbook, tracks):
        self.logbook, self.tracks = logbook, tracks
        self.code, self.at, self.flights, self.cities, self.usual, self.filled = None, 0, {}, {}, None, set()

    def count(self, a, now):
        """Counts the departures from this airport that were heard, unless that was done lately."""
        if a["code"] == self.code and 0 <= now - self.at < COUNT_S:
            return
        self.code, self.at = a["code"], now
        self.flights, self.cities, waits = {}, {}, []
        for v in self.logbook.departures({a["code"], a.get("iata"), a.get("icao")} - {None, ""}, a.get("city"), now - DAYS * 86400):
            city = (v["destination"], v["destination_country"]) if v["destination"] else None
            for group, key in ((self.flights, v["flight"]), (self.cities, city)):
                if key:
                    one = group.setdefault(key, {"times": 0, "waits": [], "city": None})
                    one["times"] += 1
                    one["city"] = city or one["city"]   # the latest, because a number may move to another route
                    if v["wait"] is not None:
                        one["waits"].append(v["wait"])
            if v["wait"] is not None:
                waits.append(v["wait"])
        self.usual = median(waits) if waits else None

    def expect(self, flight, to):
        """{"by": "flight" or "city", "times", "minutes"} for a departure that was not heard yet, or None. to: where it goes, if that is known."""
        city = to and (to.get("city"), to.get("country"))
        same, others = self.flights.get(flight), self.cities.get(city)
        if same and city and same["city"] and same["city"] != city:
            same = None
        found = same or others
        if not found:
            return None
        wait = next((median(g["waits"]) for g in (same, others) if g and g["waits"]), self.usual)
        return {"by": "flight" if same else "city", "times": found["times"], "minutes": None if wait is None else max(1, round(wait / 60))}

    def fill(self, a):
        """Once for each airport: works out the minutes of flights from before the logbook kept them, as far back as the recording goes."""
        if a["code"] not in self.filled:
            self.filled.add(a["code"])
            threading.Thread(target=self._fill, args=(dict(a),), daemon=True).start()

    def _fill(self, a, rest=.2):
        try:
            found = {}
            for v in self.logbook.departures({a["code"], a.get("iata"), a.get("icao")} - {None, ""}, a.get("city"), time.time() - self.tracks.hours * 3600):
                if v["wait"] is None:
                    first = next((p for p in self.tracks.between(v["start"] - 3, v["start"] + 60) if p["hex"] == v["hex"] and not p["ground"]), None)
                    wait = first and flown((first["lat"], first["lon"], first["altitude"], first["rate"]), a)
                    if wait is not None:
                        found[v["id"]] = wait
                    time.sleep(rest)   # it is in no hurry, and the board is
            if found:
                self.logbook.waited(found)
                self.at = 0
        except Exception:
            log.exception("the minutes of earlier flights could not be worked out")
