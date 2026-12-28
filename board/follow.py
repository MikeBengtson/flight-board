"""Follows one flight from an airport to the sky over the house, or from there to one of the owner's airports.

The 3D airspace shows a flight only while the board's own radio hears it. Until then, and afterwards, the airport view shows
where it is online. In between, when nobody knows, the board says so.
"""
import math

from .geo import NM_PER_MI, angle_between, bearing, distance_nm

GONE_S = 120          # after the radio has lost it for this long, following it here is over
QUIET_S = 20          # on the way to an airport, a shorter silence is enough to look online
NOBODY_S = {"here": 900, "airport": 3600}   # give up when nobody has known where it is for this long
LANDED_S = 300        # stays with it this long after it is on the ground
MOST_S = 6 * 3600


class Follow:
    def __init__(self, hexid, name, to, airport, now):
        self.hex, self.name, self.to, self.airport = hexid, name, to, airport
        self.since = self.seen = now
        self.heard = self.landed = self.away = None      # when the radio last had it, when it was first on the ground at the airport, and how far from there it is
        self.view = "airport" if to == "here" else "airspace"
        self.over = self.known = False

    def step(self, own, online, close_mi, now):
        """own and online: this aircraft as the radio and the internet have it, or None. Returns True when the view changes."""
        was, p, a = self.view, own or online, self.airport
        if p:
            self.seen = now
        if own:
            self.heard = now
        self.known, self.away = bool(p), distance_nm(a["lat"], a["lon"], p["lat"], p["lon"]) / NM_PER_MI if p else None
        if self.to == "here":
            if own and not own["ground"]:
                self.view = "airspace"
            elif self.view == "airspace" and now - self.heard > GONE_S:
                self.over = True
        else:
            if p and p["ground"] and self.away < 5:
                self.landed = self.landed or now
            if self.view == "airspace":
                if p and self.away <= close_mi or now - (self.heard or self.since) > QUIET_S:
                    self.view = "airport"
            elif own and self.away > close_mi * 1.5:
                self.view = "airspace"
        if now - self.seen > NOBODY_S[self.to] or self.landed and now - self.landed > LANDED_S or now - self.since > MOST_S:
            self.over = True
        return self.view != was

    def says(self, unit="mi", per=1):
        a, far = self.airport["code"], f"{(self.away or 0) * per:.0f} {unit}"
        if self.to == "here":
            if self.view == "airspace":
                return f"Following {self.name}"
            return f"Following {self.name}, " + (f"{far} from {a}. Waiting to hear it by radio" if self.known else "out of sight. Waiting to hear it by radio")
        if self.landed:
            return f"{self.name} has landed at {a}"
        return f"Following {self.name} to {a}, " + (f"{far} to go" if self.known else "out of sight until it comes closer")

    def report(self, unit="mi", per=1):
        return {"hex": self.hex, "name": self.name, "to": self.to, "code": self.airport["code"], "say": self.says(unit, per)}


class Along(Follow):
    """Stays with a flight for as long as the radio hears it. No airport view belongs to it: it has left one of the airports, or reports an emergency."""

    def __init__(self, hexid, name, to, now, code=None):
        super().__init__(hexid, name, to, None, now)
        self.view, self.heard, self.code = "airspace", now, code

    def step(self, own, online, close_mi, now):
        if own:
            self.seen = self.heard = now
            self.landed = (self.landed or now) if own["ground"] else None
        self.known = bool(own)
        self.over = now - self.heard > GONE_S or bool(self.landed and now - self.landed > 60)
        return False

    def says(self, unit="mi", per=1):
        return f"Following {self.name}, out of {self.code}" + ("" if self.known else ". Not heard at the moment")

    def report(self, unit="mi", per=1):
        return {"hex": self.hex, "name": self.name, "to": self.to, "code": self.code, "say": self.says()}


class Attend(Along):
    """Stays with a flight that reports an emergency. drill: it is only practice."""

    def __init__(self, hexid, name, now, drill=False):
        super().__init__(hexid, name, "alert", now)
        self.drill = drill

    def says(self, unit="mi", per=1):
        return f"Following {self.name}, " + ("practice alert" if self.drill else "emergency 7700")


def comes_by(p, lat, lon, reach_mi=15, within_h=.5):
    """True if an aircraft that flies on as it does now soon passes close to a place."""
    if p["lat"] is None or p["ground"] or p["track"] is None or not p["speed"]:
        return False
    away = distance_nm(p["lat"], p["lon"], lat, lon) / NM_PER_MI
    off = math.radians(angle_between(p["track"], bearing(p["lat"], p["lon"], lat, lon)))
    return away <= reach_mi or off < math.pi / 2 and away * math.sin(off) <= reach_mi and away * NM_PER_MI / p["speed"] <= within_h
