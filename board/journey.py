"""What a poster says about a flight beyond its latest reading: where it is headed, when it took off and lands, and the last few minutes."""
from collections import deque

from .geo import NM_PER_MI, distance_nm

HOME_MI = 60          # an airport this close counts as ours
LOW_FT = 5000         # first heard climbing below this near our airport: we heard the takeoff
KEEP_S, EVERY_S, POINTS = 900, 6, 50
SLOW_NM_MIN = 5       # the last part of a flight is slower than the rest


class Journeys:
    def __init__(self, loc):
        self.loc, self.seen = loc, {}

    def note(self, planes, now):
        for p in planes:
            if p["altitude"] is None or p["ground"]:
                continue
            key = p["hex"]
            j = self.seen.get(key)
            if not j or now - j["last"] > KEEP_S or p["callsign"] and j["callsign"] and p["callsign"] != j["callsign"]:
                j = self.seen[key] = {"first": now, "low": p["altitude"] if (p["rate"] or 0) > 300 else None, "callsign": p["callsign"], "lands": None,
                                      "points": deque(maxlen=POINTS), "count": 0, "last": now, "closest": None}
            j["callsign"] = j["callsign"] or p["callsign"]
            j["last"] = now
            if p["lat"] is not None:
                away = distance_nm(self.loc["lat"], self.loc["lon"], p["lat"], p["lon"]) / NM_PER_MI
                j["closest"] = away if j["closest"] is None else min(away, j["closest"])
            if not j["points"] or now - j["points"][-1][0] >= EVERY_S:
                j["points"].append((round(now), p["altitude"], p["signal"]))
                j["count"] = p.get("messages") or j["count"]   # in steps, so the small print is not redrawn every second
        for key in [k for k, j in self.seen.items() if now - j["last"] > KEEP_S]:
            del self.seen[key]

    def near_home(self, place):
        return distance_nm(self.loc["lat"], self.loc["lon"], place["lat"], place["lon"]) / NM_PER_MI <= HOME_MI

    def tell(self, p, now):
        """Adds the journey to a flight that is about to be shown."""
        j, route = self.seen.get(p["hex"]), p["route"]
        out = {"way": None, "took_off": None, "lands": None, "first": j and j["first"], "messages": j and j["count"],
               "points": [list(x) for x in j["points"]] if j else []}
        if route:
            a, b = self.near_home(route["origin"]), self.near_home(route["destination"])
            out["way"] = "arriving" if b and not a else "departing" if a else "passing"
            if j and a and j["low"] is not None and j["low"] < LOW_FT:
                out["took_off"] = j["first"]
            if j and (p["speed"] or 0) > 80:
                left = distance_nm(p["lat"], p["lon"], route["destination"]["lat"], route["destination"]["lon"])
                at = now + (left / p["speed"] + SLOW_NM_MIN / 60) * 3600
                if j["lands"] is None or abs(at - j["lands"]) > 150:   # small changes would only make the time flicker
                    j["lands"] = at
            out["lands"] = j and j["lands"]
        p["journey"], p["more"] = out, {**(p.get("more") or {}), "closest": j and j["closest"]}
        return p
