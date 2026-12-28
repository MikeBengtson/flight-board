"""The height of the land around the board, for the radar, the 3D airspace and the airport view.

The heights come from the public Terrain Tiles on Amazon's open data, as pictures that each cover a region some 80 miles
wide or more, so asking for one says little about where the board is. They are kept on disk for good. The main program
fetches them; the program that draws opens the finished file. Without them the ground stays flat. Needs Pillow.
"""
import io
import logging
import math
import re
import threading
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

from .feeds import USER_AGENT

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
CLOSEST = 8            # never finer: a tile of this size covers a whole region
SIDE, RETRY_S, LARGEST = 256, 600, 600_000
SPARE = 1.6            # the airport view also shows the corners beyond its range
STEP = 4               # heights are kept in quarters of a meter
FEET = 3.28084
NAME = re.compile(r"\d+_\d+_\d+_\d+_\d+\.png\Z")
log = logging.getLogger("board.terrain")


def spot(lat, lon, z):
    """Where a place is on the world map of this size, in tiles from the upper left."""
    n, s = 2 ** z, math.sin(math.radians(max(-85, min(85, lat))))
    return (lon + 180) / 360 * n, (.5 - math.log((1 + s) / (1 - s)) / 4 / math.pi) * n


def tiles(lat, lon, miles):
    """(size, left, top, how many across, how many down) of the few tiles that cover the land this far around a place."""
    high = miles / 69.17
    side = high / max(.1, math.cos(math.radians(lat)))
    for z in range(CLOSEST, 0, -1):
        (left, top), (right, low) = spot(lat + high, lon - side, z), spot(lat - high, lon + side, z)
        across, down = int(right // 1 - left // 1) + 1, int(low // 1 - top // 1) + 1
        if across <= 2 and down <= 2:
            return z, int(left // 1), int(max(0, top)), across, down
    return 1, 0, 0, 2, 2


def fetch(z, x, y):
    ask = urllib.request.Request(URL.format(z=z, x=x % 2 ** z, y=y), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(ask, timeout=20) as r:
        raw = r.read(LARGEST + 1)
    if len(raw) > LARGEST:
        raise ValueError("a tile is too large")
    return raw


def join(parts, across, down):
    """One picture of heights from the tiles: {(column, row): PNG}. The sea is flat."""
    from PIL import Image, ImageMath
    out = Image.new("I", (across * SIDE, down * SIDE))
    for (i, j), raw in parts.items():
        with Image.open(io.BytesIO(raw), formats=("PNG",)) as im:
            if im.size != (SIDE, SIDE):
                raise ValueError("not a tile")
            r, g, b = im.convert("RGB").split()
        meters = lambda a: a["convert"](a["max"](a["float"](a["r"]) * 256.0 + a["g"] + a["float"](a["b"]) / 256.0 - 32768.0, 0.0) * float(STEP) + .5, "I")
        out.paste(ImageMath.lambda_eval(meters, r=r, g=g, b=b), (i * SIDE, j * SIDE))
    return out.convert("I;16")


class Terrain:
    """near() answers at once. What is missing is fetched in the background, unless online is False."""

    def __init__(self, folder, online=True):
        self.folder, self.online = Path(folder), online
        self.busy, self.later = set(), {}

    def near(self, lat, lon, miles):
        """The file with the heights around a place, as text, or None while there is none."""
        if lat is None or lon is None:
            return None
        want = tiles(lat, lon, miles * SPARE)
        path = self.folder / ("_".join(map(str, want)) + ".png")
        if path.exists():
            return str(path)
        if self.online and want not in self.busy and time.time() >= self.later.get(want, 0):
            self.busy.add(want)
            threading.Thread(target=self._fetch, args=(want, path), daemon=True).start()
        return None

    def _fetch(self, want, path):
        z, left, top, across, down = want
        try:
            parts = {(i, j): fetch(z, left + i, top + j) for i in range(across) for j in range(down) if top + j < 2 ** z}
            self.folder.mkdir(parents=True, exist_ok=True)
            half = path.with_suffix(".part")
            join(parts, across, down).save(half, "PNG")
            half.replace(path)   # whole or not at all, because another program reads it
        except Exception as e:
            self.later[want] = time.time() + RETRY_S
            log.info("no heights yet: %s", e)
        self.busy.discard(want)


# ---- for the drawing program
@lru_cache(maxsize=2)
def opened(path):
    """(size, left, top, heights in quarters of a meter), or None if the file is gone or broken."""
    from PIL import Image
    if not NAME.search(Path(path).name):
        return None
    try:
        with Image.open(path, formats=("PNG",)) as im:
            z, left, top, _, _ = map(int, Path(path).stem.split("_"))
            return z, left, top, im.convert("I").convert("F")
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=4)
def patch(path, middle, miles, dots=200):
    """A square of heights in feet, north up, this far around a place. None without heights."""
    from PIL import Image
    found = opened(path) if path else None
    if not found:
        return None
    z, left, top, heights = found
    full, n = dots, 2 ** z
    dots = max(16, min(full, round(2 * miles / (24902 * math.cos(math.radians(middle[0]))) * n * SIDE)))   # as fine as the heights are, then smoothly enlarged
    parts, cells = [], 8   # the map of the tiles is stretched a little; so many small squares make up for that

    def source(x, y):
        far, way = math.hypot(x, y) * miles / 3958.8, math.atan2(x, y)
        a = math.radians(middle[0])
        lat = math.asin(max(-1, min(1, math.sin(a) * math.cos(far) + math.cos(a) * math.sin(far) * math.cos(way))))
        lon = middle[1] + math.degrees(math.atan2(math.sin(way) * math.sin(far) * math.cos(a), math.cos(far) - math.sin(a) * math.sin(lat)))
        u, v = spot(math.degrees(lat), lon, z)
        return (u - left) * SIDE, (v - top) * SIDE
    edge = lambda i: round(i * dots / cells)
    share = lambda i: edge(i) / dots * 2 - 1
    for i in range(cells):
        for j in range(cells):
            corners = [source(share(i + a), -share(j + b)) for a, b in ((0, 0), (0, 1), (1, 1), (1, 0))]
            parts.append(((edge(i), edge(j), edge(i + 1), edge(j + 1)), [v for c in corners for v in c]))
    out = heights.transform((dots, dots), Image.Transform.MESH, parts, Image.Resampling.BILINEAR)
    if dots < full:
        out = out.resize((full, full), Image.Resampling.BICUBIC)
    return out.point(lambda v: v * (FEET / STEP) + 0)


@lru_cache(maxsize=4)
def shade(path, middle, miles):
    """How the light from the upper left falls on that square: brighter or darker than 128. Gentle land is brought out more than mountains."""
    from PIL import Image, ImageMath
    ground = patch(path, middle, miles)
    if not ground:
        return None
    moved = ground.transform(ground.size, Image.Transform.AFFINE, (1, 0, -1, 0, 1, -1))
    slope = ImageMath.lambda_eval(lambda a: a["float"](a["here"]) - a["float"](a["there"]), here=ground, there=moved)
    few = sorted(abs(slope.getpixel((x, y))) for x in range(3, slope.width, 7) for y in range(3, slope.height, 7))
    usual = max(few[len(few) * 9 // 10], ground.width and miles * 1.2)   # flat land stays calm
    out = slope.point(lambda v: v * (62 / usual) + 128).convert("L")
    out.paste(128, (0, 0, out.width, 1))   # nothing lies beyond the edge
    out.paste(128, (0, 0, 1, out.height))
    return out
