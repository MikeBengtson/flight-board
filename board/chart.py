"""The map under the radar and the 3D airspace: coasts, lakes, rivers, borders and main roads around the board.

It comes with the board (web/map.sqlite, made by tools/make-map.py from Natural Earth, public domain), so no map service is ever asked.
"""
import math
import sqlite3
import struct
from pathlib import Path

from .geo import NM_PER_MI, bearing, distance_nm

FILE = Path(__file__).resolve().parents[1] / "web/map.sqlite"
KINDS = "coast", "lake", "river", "state", "country", "highway", "road"
SCALE = 10_000      # steps in one degree, about 11 m
ROADS_TO = 80       # miles: with more ground in view, only highways are drawn
kept = {}


def around(lat, lon, miles, file=FILE):
    """[(kind, [(miles away, direction), ...])] for everything within reach, or nothing if there is no map."""
    key = lat, lon, miles, str(file)
    if key in kept:
        return kept[key]
    up = miles / 69
    side = up / max(.05, math.cos(math.radians(min(89, abs(lat) + up))))
    out, edge = [], miles * 1.6 + 8
    try:
        db = sqlite3.connect(f"file:{file}?mode=ro&immutable=1", uri=True)
        found = []
        for turn in (0, 360, -360):   # near the date line the map continues on its other side
            if -180 <= lon + turn + side and lon + turn - side <= 180:
                found += db.execute("SELECT kind, points FROM pieces WHERE west<=? AND east>=? AND south<=? AND north>=? AND kind<=?",
                                    (lon + turn + side, lon + turn - side, lat + up, lat - up, 6 if miles <= ROADS_TO else 5)).fetchall()
        db.close()
    except sqlite3.Error:
        found = []
    for kind, blob in found:
        x, y, *steps = struct.unpack(f"<2i{(len(blob) - 8) // 2}h", blob)
        line = []
        for dx, dy in zip([0, *steps[::2]], [0, *steps[1::2]]):
            x, y = x + dx, y + dy
            here = lat, lon, y / SCALE, x / SCALE
            away = distance_nm(*here) / NM_PER_MI
            if away <= edge:
                line.append((away, bearing(*here)))
            else:   # out of sight: the line stops here, and may come back
                if len(line) > 1:
                    out.append((KINDS[kind], line))
                line = []
        if len(line) > 1:
            out.append((KINDS[kind], line))
    if len(kept) > 5:
        kept.clear()
    kept[key] = out
    return out
