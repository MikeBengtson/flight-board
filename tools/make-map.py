#!/usr/bin/env python3
"""Shrinks Natural Earth's public-domain map to web/map.sqlite, which the radar and the 3D airspace draw.

  python3 tools/make-map.py FOLDER     FOLDER holds these files of github.com/nvkelso/natural-earth-vector (geojson/ne_10m_*.geojson),
                                       named as in FILES below
Every line is cut into short pieces with their own bounds, so a board finds its surroundings quickly.
"""
import json
import math
import struct
import sys
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from board.chart import KINDS, SCALE

FILES = {"coastline": "coast", "lakes": "lake", "rivers_lake_centerlines": "river", "admin_1_states_provinces_lines": "state",
         "admin_0_boundary_lines_land": "country", "roads": "road"}
FINE, LONGEST, PIECE = .004, .1, 60   # degrees that may be smoothed away, the longest straight step, points in a piece


def simpler(line, fine=FINE):
    """Douglas-Peucker, without recursion."""
    keep, todo = {0, len(line) - 1}, [(0, len(line) - 1)]
    while todo:
        a, b = todo.pop()
        (x0, y0), (x1, y1) = line[a], line[b]
        squash = math.cos(math.radians((y0 + y1) / 2))
        dx, dy = (x1 - x0) * squash, y1 - y0
        size, worst, at = math.hypot(dx, dy), 0, None
        for i in range(a + 1, b):
            px, py = (line[i][0] - x0) * squash, line[i][1] - y0
            off = abs(px * dy - py * dx) / size if size else math.hypot(px, py)
            if off > worst:
                worst, at = off, i
        if worst > fine:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [line[i] for i in sorted(keep)]


def stepped(line):
    """Long straight lines get points along the way, so that they can be cut at the edge of a scope."""
    out = [line[0]]
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0)) / LONGEST))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(1, n + 1)]
    return out


def lines(shape):
    if not shape:
        return []
    c, kind = shape["coordinates"], shape["type"]
    return {"LineString": lambda: [c], "MultiLineString": lambda: c, "Polygon": lambda: c, "MultiPolygon": lambda: [r for p in c for r in p]}[kind]()


def main(folder):
    out = ROOT / "web/map.sqlite"
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.execute("CREATE TABLE pieces (kind INTEGER, west REAL, south REAL, east REAL, north REAL, points BLOB)")
    for file, kind in FILES.items():
        n = 0
        for f in json.loads((Path(folder) / f"{file}.geojson").read_text())["features"]:
            p, what = f["properties"], kind
            if kind == "road":
                if p["scalerank"] >= 9 or "Ferry" in (p["featurecla"] + str(p["type"])):
                    continue
                what = "highway" if p["type"] in ("Major Highway", "Beltway", "Bypass") or p["scalerank"] <= 4 else "road"
            for line in lines(f["geometry"]):
                line = stepped(simpler([(c[0], c[1]) for c in line]))
                for i in range(0, max(1, len(line) - 1), PIECE):
                    part = [(round(x * SCALE), round(y * SCALE)) for x, y in line[i:i + PIECE + 1]]
                    if len(part) < 2:
                        continue
                    xs, ys = zip(*part)
                    steps = [v for a, b in zip(part, part[1:]) for v in (b[0] - a[0], b[1] - a[1])]
                    db.execute("INSERT INTO pieces VALUES (?,?,?,?,?,?)", (KINDS.index(what), min(xs) / SCALE, min(ys) / SCALE, max(xs) / SCALE, max(ys) / SCALE,
                                                                           struct.pack(f"<2i{len(steps)}h", *part[0], *steps)))
                    n += len(part)
        print(f"{kind}: {n:,} points")
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1])
