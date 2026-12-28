"""The weather now at the airport where a flight lands, from the US National Weather Service.

One file covers every airport in the world, so nothing about your flights leaves the house.
"""
import csv
import gzip
import io
import logging
import threading
import time
import urllib.request
from datetime import datetime

from .geo import distance_nm

URL = "https://aviationweather.gov/data/cache/metars.cache.csv.gz"
EVERY_S, RETRY_S, OLD_S, NEAR_NM = 600, 120, 7200, 12
log = logging.getLogger("board.weather")


def sky(codes, covers):
    """One of eight skies for a report's weather codes and cloud layers, or None if it does not say."""
    codes, worst = " ".join(c for c in codes.upper().split() if not c.startswith("VC")), 0   # VC: only nearby
    for c in covers:
        worst = max(worst, {"FEW": 1, "SCT": 1, "BKN": 2, "OVC": 3, "OVX": 3, "VV": 3}.get(c, 0))
    if "TS" in codes:
        return "storm"
    if any(c in codes for c in ("SN", "SG", "PL", "IC")):
        return "snow"
    if any(c in codes for c in ("RA", "DZ", "SH", "UP", "GR", "GS")):
        return "rain"
    if any(c in codes for c in ("FG",)):
        return "fog"
    return ("clear", "few", "broken", "overcast")[worst] if any(covers) else None


def read(text):
    """[(lat, lon, time, sky, °C, wind in knots)] from the file, which has a few lines of notes above its column names."""
    lines = io.StringIO(text)
    for line in lines:
        if line.startswith("raw_text,"):
            break
    else:
        return []
    names, out = line.strip().split(","), []
    at = {n: names.index(n) for n in ("latitude", "longitude", "observation_time", "temp_c", "wind_speed_kt", "wx_string")}
    layers = [i for i, n in enumerate(names) if n == "sky_cover"]
    for r in csv.reader(lines):
        try:
            open_sky = ["CLR"] if {"NCD", "NSC", "CAVOK", "SKC", "CLR"} & set(r[0].split()) else []
            cond = sky(r[at["wx_string"]], open_sky + [r[i] for i in layers])
            if cond:
                out.append((float(r[at["latitude"]]), float(r[at["longitude"]]), datetime.fromisoformat(r[at["observation_time"]].replace("Z", "+00:00")).timestamp(),
                            cond, float(r[at["temp_c"]]), float(r[at["wind_speed_kt"]] or 0)))
        except (ValueError, IndexError):
            continue
    return out


class Weather:
    def __init__(self):
        self.reports, self.next, self.busy = [], 0, False

    def refresh(self, now):
        if now >= self.next and not self.busy:
            self.busy = True
            threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "home-flight-board/1.0"}), timeout=20) as r:
                found = read(gzip.decompress(r.read(3_000_000)).decode("utf-8", "replace"))
            self.reports, self.next = found or self.reports, time.time() + EVERY_S
        except Exception as e:
            self.next = time.time() + RETRY_S
            log.info("no weather yet: %s", e)
        self.busy = False

    def at(self, place, now):
        """{"sky", "c", "wind"} at an airport, or None. Weather is never guessed."""
        if not place:
            return None
        near = [(distance_nm(place["lat"], place["lon"], r[0], r[1]), r) for r in self.reports
                if abs(r[0] - place["lat"]) < .3 and abs(r[1] - place["lon"]) < .5 and now - r[2] < OLD_S]
        best = min(near, default=None, key=lambda n: n[0])
        return {"sky": best[1][3], "c": best[1][4], "wind": best[1][5]} if best and best[0] <= NEAR_NM else None
