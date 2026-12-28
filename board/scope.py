"""Draws the radar scope and the 3D airspace. Each decade's skin is inspired by the equipment of its time, not an exact copy.

The scope is two finished pictures, one glowing and one faded. A map of angles turns the beam's position into how much of
each to show, and only the slice behind the beam is mixed again. Labels and lists are drawn by the helper program, so the
beam keeps moving on a Pi 2.
"""
import math
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import chart, depth, fins, signs, terrain
from .livery import nose_low, turned
from .look import units, worn
from .pen import FONTS, load, wide
from .radar import PER_MI, SKY_FT, TURN_S, beam, where

G = (120, 255, 150)
# back, face: outside and inside the scope. ink: data. grid. mark: headings. fade: how bright things stay after the beam has passed.
SKINS = {
    "1960s": {"name": "Green phosphor", "back": (52, 58, 56), "face": (3, 20, 10), "ink": (165, 255, 165), "grid": (48, 128, 70), "mark": (240, 226, 178), "panel": (38, 43, 41),
              "beam": (90, 255, 130), "fade": .4, "blip": "smear", "tag": "boat", "face_name": "plain", "rim": "steel", "tail": 60},
    "1970s": {"name": "Amber data blocks", "back": (74, 52, 34), "face": (24, 11, 2), "ink": (255, 190, 88), "grid": (140, 84, 26), "mark": (255, 214, 140), "panel": (46, 32, 21),
              "beam": (255, 150, 40), "fade": .64, "blip": "star", "tag": "block", "face_name": "plain", "rim": "wood", "tail": 45},
    "1980s": {"name": "Green vector", "back": (10, 12, 22), "face": (0, 0, 8), "ink": (90, 255, 230), "grid": (120, 40, 170), "mark": (255, 92, 200), "panel": (14, 14, 34),
              "beam": (60, 220, 255), "fade": .74, "blip": "square", "tag": "pixel", "face_name": "strong", "rim": "line", "tail": 35},
    "1990s": {"name": "Gray workstation", "back": (150, 154, 156), "face": (74, 84, 86), "ink": (250, 250, 238), "grid": (112, 124, 126), "mark": (20, 24, 40), "panel": (190, 193, 194),
              "beam": (150, 170, 165), "fade": .86, "blip": "box", "tag": "block", "face_name": "plain", "rim": "bevel", "tail": 25, "kinds": True},
    "2000s": {"name": "Black color display", "back": (0, 0, 0), "face": (0, 0, 0), "ink": (90, 255, 110), "grid": (58, 62, 66), "mark": (240, 240, 240), "panel": (8, 9, 11),
              "beam": (30, 70, 40), "fade": .9, "blip": "letter", "tag": "block", "face_name": "strong", "rim": "line", "tail": 25, "kinds": True},
    "2010s": {"name": "Slate", "back": (32, 41, 54), "face": (24, 31, 42), "ink": (226, 234, 242), "grid": (62, 77, 96), "mark": (86, 190, 255), "panel": (38, 48, 63),
              "beam": (70, 130, 180), "fade": .9, "blip": "diamond", "tag": "block", "face_name": "plain", "rim": "none", "tail": 30, "kinds": True},
    "2020s": {"name": "Glass", "back": (7, 11, 22), "face": (11, 18, 36), "ink": (238, 243, 255), "grid": (44, 60, 98), "mark": (150, 170, 255), "panel": (15, 23, 44),
              "beam": (96, 120, 255), "fade": .92, "blip": "plane", "tag": "glass", "face_name": "strong", "rim": "glow", "tail": 40, "kinds": True, "heights": True},
}
ALERT = (255, 84, 72)
KINDS = {"private": (110, 225, 205), "military": (205, 220, 120), "police": (255, 138, 128)}
PLANE = ((0, -12), (2.2, -4), (11, 3), (11, 5.5), (2, 3), (1.6, 8), (5, 11), (5, 12.5), (0, 11.2), (-5, 12.5), (-5, 11), (-1.6, 8), (-2, 3), (-11, 5.5), (-11, 3), (-2.2, -4))   # nose up
POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
STRAIGHT = 8           # degrees. Flying this close to straight away or straight toward us, a plane keeps facing the side it did
SPAN = 156             # how long aircraft are drawn in the 3D airspace
ARROW = ((0, -13), (6.5, 10), (0, 5), (-6.5, 10))   # the shadow: squashed wings would look like a second nose
TAIL = 120             # degrees behind the beam that still glow
SIDES = [(1, -1), (1, 1), (-1, -1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1)]


DOTS = (0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26, 12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22,
        3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25, 15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21)   # an even spread


STEPS = [round(v * top / 255) for top in (248, 252, 248) for v in range(256)]


def blended(im):
    """The picture for a 16-bit screen, which has few dark shades: a soft change of color would show as bands.
    A fine dot pattern, less than one step deep, mixes neighboring shades. Black stays black.
    The screen makes 31 steps of red and blue and 63 of green, so each is scaled first. Otherwise light grays look pink."""
    tile = Image.new("RGB", (8, 8))
    tile.putdata([(d >> 3, 3 - (d >> 4), d >> 3) for d in DOTS])
    dots, n = Image.new("RGB", im.size), 8
    dots.paste(tile, (0, 0))
    while n < max(im.size):   # doubled until it covers everything
        dots.paste(dots.crop((0, 0, n, n)), (n, 0))
        dots.paste(dots.crop((0, 0, 2 * n, n)), (0, n))
        n *= 2
    return ImageChops.add(im.point(STEPS), dots)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def skin_for(look, view="radar"):
    """The radar and the 3D airspace can each have their own decade, or follow the flight list. Classic has no scope of its own."""
    chosen = worn(look, view)["style"]
    return chosen if chosen in SKINS else "1960s"


def height_color(feet):
    """Low is warm and high is cool, as on today's flight maps."""
    stops = ((0, (255, 140, 70)), (8000, (255, 214, 90)), (18000, (110, 235, 140)), (30000, (90, 205, 255)), (42000, (190, 150, 255)))
    f = max(0, min(42000, feet or 0))
    for (a, c), (b, e) in zip(stops, stops[1:]):
        if f <= b:
            return mix(c, e, (f - a) / (b - a))
    return stops[-1][1]


@lru_cache(maxsize=160)
def aircraft(picture, length, right):
    """The aircraft in its airline's colors, flying level to the left or to the right. None without a picture."""
    try:
        with Image.open(FONTS.parent / picture) as im:
            im = im.convert("RGBA")
    except (OSError, TypeError):
        return None
    tall, name = max(1, round(im.height * length / im.width)), picture.rsplit("/", 1)[-1].removesuffix(".webp")
    if right:   # the pictures all face left
        im = turned(im, name)
    im = im.resize((length, tall), Image.Resampling.LANCZOS)
    slope = -nose_low(name) if right else nose_low(name)   # how far each column moves down, going right
    return im.transform((length, tall + round(abs(slope) * length)), Image.Transform.AFFINE, (1, 0, 0, -slope, 1, min(0, slope * length)), Image.Resampling.BICUBIC)


@lru_cache(maxsize=2)
def angles(size):
    """A picture that holds each dot's direction from the middle: 0 is north, and 256 steps make a full turn."""
    im = Image.new("L", (size, size))
    d = ImageDraw.Draw(im)
    for i in range(256):
        a = i * 360 / 256 - 90
        d.pieslice([-size, -size, 2 * size, 2 * size], a - .8, a + 1.5, fill=i)
    return im


def numbers(t, look):
    """Altitude, speed and heading as controllers write them, and in full for the list."""
    high = look["altitude_unit"] == "m"
    alt = t["altitude"]
    short = "---" if alt is None else f"{round(alt * .3048 / 10 if high else alt / 100):03d}"
    full = "–" if alt is None else f"{round(alt * .3048 if high else alt, -1 if high else 0):,.0f}"
    k = {"kt": 1, "mph": 1.15078, "km/h": 1.852}[look["speed_unit"]]
    speed = "–" if t["speed"] is None else str(round(t["speed"] * k))
    way = 0 if abs(t["rate"] or 0) < 300 else 1 if t["rate"] > 0 else -1
    turn = None if t["track"] is None else round(t["track"]) % 360
    return {"short": short, "full": full, "way": way, "speed": speed, "heading": "---" if turn is None else f"{turn:03d}",
            "point": "" if turn is None else POINTS[round(turn / 45) % 8]}


def dashes(d, points, long, fill, width):
    """A dashed line whose dashes carry on around corners."""
    gone = 0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        size, at = math.hypot(x1 - x0, y1 - y0), 0
        while size and at < size:
            step = min(size - at, long - gone % long)
            if gone // long % 3 < 2:
                a, b = at / size, (at + step) / size
                d.line([x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b], fill=fill, width=width)
            at, gone = at + max(step, .01), gone + max(step, .01)


class View:
    """What the flat scope and the 3D airspace share."""

    def __init__(self, w, h, look):
        self.w, self.h, self.look = w, h, look
        self.era = skin_for(look, self.KIND)
        self.s = SKINS[self.era]
        self.state, self.sides, self.base, self.marks = None, {}, {}, {}
        self.spots = {}    # where each aircraft is on the finished picture: [x, y, how large its sign is, whether it reports an emergency, its gauge]
        self.lamps = {}    # where the gauges in the labels are
        self.rows = []     # where the list names each aircraft on the finished picture: [hex, x, y, width, height]
        self.few = False   # True for a screen with few colors

    @property
    def per(self):
        return PER_MI[self.look["distance_unit"]]

    def note(self, d, reach, at, words, **how):
        """Writes a word that belongs to the ground, and remembers where, so that airport codes keep clear of it."""
        d.text(at, words, **how)
        self.marks.setdefault(reach, []).append(d.textbbox(at, words, font=how["font"], anchor=how["anchor"]))

    def code(self, d, x, y, words, font, fill, taken, off=0):
        """An airport's code beside its cross, on the first side with nothing in the way."""
        u, best = self.u, None
        for i, (a, b, anchor) in enumerate(((9, 6, "ls"), (-9, 6, "rs"), (9, -5, "ls"), (-9, -5, "rs"), (0, 9, "mt"), (0, -9, "mb"))):
            at = x + (a + math.copysign(off, a) * bool(a)) * u, y + (b + math.copysign(off, b) * (not a)) * u
            box = d.textbbox(at, words, font=font, anchor=anchor)
            hits = sum(max(0, min(box[2], o[2]) - max(box[0], o[0]) + 3 * u) * max(0, min(box[3], o[3]) - max(box[1], o[1]) + 2 * u) for o in taken if box[0] < o[2] + 3 * u and o[0] < box[2] + 3 * u and box[1] < o[3] + 2 * u and o[1] < box[3] + 2 * u)
            if best is None or hits < best[0]:
                best = hits, at, anchor, box
            if not hits:
                break
        d.text(best[1], words, font=font, fill=fill, anchor=best[2])
        return best[3]

    def chart(self, im, reach, at, area, u):
        """Coasts, lakes, rivers, borders and roads on the empty ground, quieter than anything that flies. area: the ground, white on black,
        twice as large as im. at: where a distance in miles and a direction are on im."""
        middle = self.state.get("middle")
        if self.KIND != "airspace":
            self.relief(im, reach, at, area)
        if self.look["radar_map"] != "on" or not middle or middle[0] is None:
            return
        s, layers, more = self.s, {}, 1.35 if self.KIND == "airspace" else 1   # the tilted ground is lighter, so its lines need more
        # Only the colors of the chosen style: water glows like the beam, roads like the lettering, borders like the compass marks.
        water, land, border = (lambda k: mix(s["face"], s["beam"], k * more)), (lambda k: mix(s["face"], s["ink"], k * more)), (lambda k: mix(s["face"], s["mark"], k * more))
        styles = {"road": (land(.2), 1), "river": (water(.34), 1.2), "highway": (land(.32), 1.7), "lake": (water(.55), 1.4), "coast": (water(.72), 2.2),
                  "state": (border(.42), 1.6), "country": (border(.6), 2.3)}
        for kind, line in chart.around(*middle, reach / self.per):
            layers.setdefault(kind, []).append(line)
        for kind, (color, wide_) in styles.items():
            if kind not in layers:
                continue
            m = Image.new("L", area.size)
            d = ImageDraw.Draw(m)
            for line in layers[kind]:
                points = [(x * 2, y * 2) for x, y in (at(away * self.per / reach, way) for away, way in line)]
                if kind in ("state", "country"):   # borders are dashed, so nobody takes them for roads
                    dashes(d, points, 14 * u * 2, 255, max(1, round(wide_ * u * 2)))
                else:
                    d.line(points, fill=255, width=max(1, round(wide_ * u * 2)), joint="curve")
            im.paste(color, (0, 0), ImageChops.multiply(m, area).reduce(2))

    def land(self, wide_=1, reach=None):
        """What terrain.py needs to know for a square this many times the range, or None without heights."""
        path, middle = self.state.get("terrain"), self.state.get("middle")
        if self.look["radar_terrain"] != "on" or not path or not middle or middle[0] is None:
            return None
        return path, tuple(middle), round((reach or self.state["range"]) / self.per * wide_, 3)

    SOFT = 1   # less makes the hills fainter

    def relief(self, im, reach, at, area):
        """Hills and valleys as soft light and shade on ground seen from above."""
        (x, y), (edge, _) = at(0, 0), at(1, 90)
        r = edge - x
        far = max(x, y, im.width - x, im.height - y) / r * 1.01
        land = self.land(far, reach)
        lit = land and terrain.shade(*land)
        if not lit:
            return
        k = lit.width / (2 * far * r)
        lit = lit.resize(im.size, Image.Resampling.BICUBIC, (max(0, lit.width / 2 - x * k), max(0, lit.height / 2 - y * k), min(lit.width, lit.width / 2 + (im.width - x) * k), min(lit.height, lit.height / 2 + (im.height - y) * k)))
        s, area = self.s, area.reduce(2)
        bright = sum(s["face"]) > 180
        im.paste(mix(s["face"], mix(s["grid"], s["ink"], .5), .75), (0, 0), ImageChops.multiply(lit.point([max(0, min(255, round((v - 128) * (1.15 if bright else 1) * self.SOFT))) for v in range(256)]), area))
        im.paste((0, 0, 0), (0, 0), ImageChops.multiply(lit.point([max(0, min(255, round((128 - v) * (.8 if bright else 1.5) * self.SOFT))) for v in range(256)]), area))

    def airports(self, d, at, flat, tone, px=12):
        """Airports within range, on the ground. The owner's own are larger, in a ring, and flight labels keep clear of them: returns
        their boxes. at: where a distance and a direction are on the picture. flat: how much the ground is tilted, 1 from above."""
        s, u, own = self.s, self.u, []
        taken = list(self.marks[self.state["range"]])
        mark = s["mark"] if s["rim"] != "bevel" else s["ink"]
        for p in sorted(self.state["places"], key=lambda p: not p.get("home")):   # the owner's pick their place first
            if p["distance"] * self.per > self.state["range"] * .97:
                continue
            (x, y), home = at(p["distance"], p["bearing"]), p.get("home")
            c, a = tone(mark if home else mix(s["grid"], s["ink"], .5)), (7 if home else 5) * u
            d.line([x - a, y, x + a, y], fill=c, width=max(1, round((2.4 if home else 1.6) * u)))
            d.line([x, y - a * flat, x, y + a * flat], fill=c, width=max(1, round((2.4 if home else 1.6) * u)))
            if home:
                r = 11 * u
                d.ellipse([x - r, y - r * flat, x + r, y + r * flat], outline=c, width=max(1, round(2 * u)))
                ring = x - r, y - r * flat, x + r, y + r * flat
                box = self.code(d, x, y, p["code"], load("strong", max(12, round(px * 1.6 * u))), c, taken, 6)
                taken.append(ring)
                own += [ring, box]
            else:
                box = self.code(d, x, y, p["code"], load("strong", max(9, round(px * u))), c, taken)
            taken.append(box)
        return own

    def pick(self, d, t, x, y, tone, r, flat=1):
        """Four corners around the aircraft that somebody has opened on the phone."""
        if t["hex"] != self.state.get("picked"):
            return
        a, b, u = r * self.u, r * flat * self.u, self.u
        for i in (-1, 1):
            for j in (-1, 1):
                d.line([(x + i * a, y + j * b * .45), (x + i * a, y + j * b), (x + i * a * .45, y + j * b)], fill=tone(self.s["mark"] if self.s["rim"] != "bevel" else self.s["ink"]), width=max(2, round(3 * u)))

    def away(self, t):
        """How far out to draw it, in miles. One beyond an automatic range waits on the edge."""
        return self.state["range"] / self.per if t.get("edge") else t["distance"]

    @property
    def read(self):
        """The look with the units that the readings stand in now. The rings and the wall keep the chosen ones."""
        return units(self.look, self.state.get("turned"))

    def inside(self, t):
        return t.get("edge") or t["distance"] * self.per <= self.state["range"]

    def far_words(self, t):
        return [self.named(t), f"{t['distance'] * self.per:.0f} {self.look['distance_unit']}"]

    @staticmethod
    def faint(tone, t):
        """tone for an aircraft: the longer it has been quiet, the more of it fades."""
        left = 1 - signs.FADES[t.get("quiet") or 0]
        return tone if left == 1 else lambda c, more=1: tone(c, more * left)

    def named(self, t):
        """What it is called, and what matters most about it."""
        return t["name"] + (" practice" if t.get("alert") == "drill" else " 7700" if t.get("alert") else f" to {t['homebound']}" if t.get("homebound") else f" from {t['outbound']}" if t.get("outbound") else "")

    def ladder(self, d, t, box, px, back):
        """The gauge at the right end of a label. back: the color of the label. Where it stands is kept, because it lights up with each transmission."""
        if t.get("bars"):
            x, y, h = round(box[2] - self.rung(t, px) + self.u), round(box[1] + 2 * self.u), round(px * 1.2)
            color = (190, 52, 14) if self.s["tag"] == "boat" and self.KIND != "airport" else self.s["mark"] if self.s["rim"] != "bevel" else self.s["ink"]
            signs.rest(d, x, y, t["bars"], h, color, back)
            self.lamps[t["hex"]] = [x, y, h, t["bars"], color, back]

    def rung(self, t, px):
        return px * 1.2 * signs.WIDE + 2 * self.u if t.get("bars") else 0

    def lamp(self, t, x, y, up):
        """Where the gauge of an aircraft lights up: in its label, or above the aircraft if it has none."""
        if not t.get("bars"):
            return None
        h = max(8, round(22 * self.u))
        return self.lamps.get(t["hex"]) or [round(x - h * signs.WIDE / 2), round(y - up * self.u - h), h, t["bars"], self.s["mark"] if self.s["rim"] != "bevel" else self.s["ink"], self.s["face"]]

    def color(self, t):
        if t.get("alert"):
            return ALERT
        if self.s.get("heights"):
            return height_color(t["altitude"])
        return KINDS.get(t.get("kind"), self.s["ink"]) if self.s.get("kinds") else self.s["ink"]

    def lines(self, t):
        n = numbers(t, self.look)
        how = self.look["radar_labels"]
        if how == "off":
            return []
        if t.get("edge"):
            return self.far_words(t)
        arrow = {1: "↑", -1: "↓", 0: " "}[n["way"]]
        first = [self.named(t), f"{n['short']}{arrow} {n['speed']}"]
        return first if how == "brief" else first + [f"{n['heading']}°" + (f" {t['type']}" if t.get("type") else "")]

    def labels(self, flights, size, room, half=None, keep=()):
        """Finds a free place for each label, nearest aircraft first. flights: (target, x, y). half: {hex: half its width and height} where they are large. A label stays on its side while there is room."""
        u, px = self.u, max(10, round(size * (1 if len(flights) < 18 else .84) * self.u))
        half = half or {}
        reach = lambda t: half.get(t["hex"], (7, 7))
        planes = [(x - reach(t)[0] * u, y - reach(t)[1] * u, x + reach(t)[0] * u, y + reach(t)[1] * u) for t, x, y in flights]
        taken = list(keep)   # titles and other words that labels must not cover
        out, sides = [], {}
        # Labels that are already up choose first and stay put while they can, so they don't swap places as aircraft move.
        for t, x, y in sorted(flights, key=lambda f: (f[0]["hex"] not in self.sides, f[0]["distance"], f[0]["hex"])):
            words = self.lines(t)
            if not words:
                continue
            face = self.s["face_name"]
            w, h = max(wide(face, line) for line in words) * px + 8 * u + self.rung(t, px), len(words) * px * 1.12 + 4 * u

            def place(far, i):
                a, b = SIDES[i]
                cx, cy = x + a * (far + (reach(t)[0] - 7) * .7) * u, y + b * (far * .8 + (reach(t)[1] - 7) * .8) * u
                left, top = cx - (0 if a > 0 else w if a < 0 else w / 2), cy - (0 if b > 0 else h if b < 0 else h / 2)
                box = left, top, left + w, top + h
                out_by = sum(max(0, v) for v in (4 - box[0], 4 - box[1], box[2] - room[0] + 4, box[3] - room[1] + 4))
                over = lambda those: sum(max(0, min(box[2], o[2]) - max(box[0], o[0])) * max(0, min(box[3], o[3]) - max(box[1], o[1])) for o in those)
                hits = over(planes) + 4 * over(taken)   # covering another label is worse than touching an aircraft
                return hits + out_by * 400 + far * 3 + i * 2, box, (cx, cy), (far, i), hits, out_by

            was = self.sides.get(t["hex"])
            best = place(*was) if was else None
            if not best or best[5] or best[4] > .15 * w * h:
                best = None
                for far in (17, 34, 56, 82, 112, 150):
                    best = min([best] * bool(best) + [place(far, i) for i in range(len(SIDES))], key=lambda p: p[0])
                    if best[4] == 0:
                        break
            taken.append(best[1])
            sides[t["hex"]] = best[3]
            out.append((t, words, best[1], best[2], px, x, y))
        self.sides = sides
        return out

    def tag(self, d, t, words, box, tip, px, x, y, tone, k):
        s, u, c = self.s, self.u, self.color(t)
        reach = math.hypot(tip[0] - x, tip[1] - y) or 1
        near = 9 * u / reach
        d.line([x + (tip[0] - x) * near, y + (tip[1] - y) * near, *tip], fill=tone(c, .6), width=max(1, round(1.3 * u)))
        ink = tone(c)
        if s["tag"] in ("boat", "glass"):   # they float a little above the glass
            d.rounded_rectangle([box[0] + 2 * u, box[1] + 3 * u, box[2] + 2.5 * u, box[3] + 3.5 * u], 4 * u, fill=mix(s["face"], (0, 0, 0), .55))
        if s["tag"] == "boat":   # controllers pushed small plastic markers along with each aircraft
            d.rounded_rectangle(box, 3 * u, fill=mix(s["face"], (236, 206, 120), .45 + .55 * k), outline=(92, 70, 28), width=max(1, round(1.2 * u)))
            d.line([box[0] + 3 * u, box[1] + 1.8 * u, box[2] - 3 * u, box[1] + 1.8 * u], fill=mix(s["face"], (255, 240, 190), .4 + .6 * k), width=max(1, round(1.2 * u)))
            ink = (38, 26, 10)
        elif s["tag"] == "glass":
            d.rounded_rectangle(box, 5 * u, fill=mix(s["face"], (40, 56, 100), .75), outline=tone(c, .5), width=max(1, round(1.2 * u)))
            ink = tone(s["ink"])
        if t.get("homebound") or t.get("alert"):   # framed, so it is found at a glance
            d.rounded_rectangle([box[0] - 1.5 * u, box[1] - 1.5 * u, box[2] + 1.5 * u, box[3] + 1.5 * u], 4 * u, outline=tone(ALERT if t.get("alert") else s["mark"] if s["rim"] != "bevel" else s["ink"]), width=max(1, round(1.8 * u)))
        elif t.get("outbound"):   # and one that left has a line under its label
            d.line([box[0], box[3] + 1.5 * u, box[2], box[3] + 1.5 * u], fill=tone(s["mark"] if s["rim"] != "bevel" else s["ink"]), width=max(1, round(1.8 * u)))
        self.ladder(d, t, box, px, mix(s["face"], (236, 206, 120), .45 + .55 * k) if s["tag"] == "boat" else mix(s["face"], (40, 56, 100), .75) if s["tag"] == "glass" else s["face"])
        for i, line in enumerate(words):
            at = box[0] + 4 * u, box[1] + 2 * u + px * (.92 + 1.12 * i)
            d.fontmode = "1" if s["tag"] == "pixel" else "L"   # coarse lettering, as on early computer screens
            d.text(at, line, font=load(s["face_name"], px), fill=tone(c) if s["tag"] == "glass" and i == 0 else ink, anchor="ls")
        d.fontmode = "L"

    # ---- the list beside it
    def listed(self):
        """What the list says, so it is only drawn again when that changes."""
        read = self.read
        rows = [(t["name"], t.get("type") or "", *(numbers(t, read)[k] for k in ("full", "way", "speed", "heading", "point")), f"{t['distance'] * PER_MI[read['distance_unit']]:.1f}", t.get("kind"),
                 t.get("homebound"), t.get("outbound"), t.get("alert"), fins.line(t["name"], t.get("kind")), self.inside(t)) for t in self.state["targets"]]
        return rows[:self.room()], len(self.state["targets"]), sum(r[-1] for r in rows), self.state["unplaced"], self.state["range"], self.state.get("turned")

    def room(self):
        return max(1, int((self.side[3] / self.v - 232) // 46))

    @property
    def v(self):
        return self.side[2] / self.ACROSS if not self.upright else self.side[2] / 1000

    # How wide the list is on its own scale, and where its columns stand: flight, type, altitude, its arrow, speed, the word above it, heading, distance.
    # POINTED: with NW and so on after the degrees.
    ACROSS, COLUMNS, TITLE, POINTED = 700, (44, 200, 346, 361, 430, 440, 540, 656), "Radar", True

    def under(self):
        """The list's last line, which explains the picture beside it."""
        if self.look["radar_labels"] == "off":
            return ""
        how = "tens of meters" if self.look["altitude_unit"] == "m" else "hundreds of feet"
        return f"Labels: altitude in {how}, then speed" + (", then heading and type." if self.look["radar_labels"] == "full" else ".")

    def backdrop(self, w, h):
        """What the list's panel stands on."""
        return Image.new("RGB", (w, h), self.s["back"])

    def list(self):
        rows, count, shown, unplaced, reach, _ = self.listed()
        s, v = self.s, self.v
        w, h = self.side[2:]
        wide_, high, pad = w / v, h / v, 22
        light = sum(s["panel"]) > 420
        if not self.sheet:   # the raised panel and the well for the list, drawn once
            im, edge, r = self.backdrop(w, h), pad * v * .6, (4 if s["rim"] == "bevel" else 12) * v
            depth.raised(im, (edge, edge, w - 2 * edge, h - 2 * edge), r, s["panel"], v, .45, .7 if light else .22, .3)
            depth.sunk(im, (pad * 1.05 * v, 118 * v, w - pad * 2.1 * v, h - 212 * v), r * .7, v, mix(s["panel"], (0, 0, 0), .06 if light else .28), .4, .7 if light else .12)
            self.sheet = blended(im) if self.few else im
        im = self.sheet.copy()
        d = ImageDraw.Draw(im)
        ink = (24, 28, 40) if light else s["ink"] if s["rim"] not in ("steel",) else (190, 255, 190)
        dim, unit, read = mix(ink, s["panel"], .38), self.look, self.read
        say = lambda x, y, words, px, face, fill, anchor="ls": d.text((round(x * v), round(y * v)), words, font=load(face, max(8, round(px * v))), fill=fill, anchor=anchor)
        say(pad * 1.5, 62, self.TITLE, 34, "strong", s["mark"])
        say(wide_ - pad * 1.5, 62, f"Range {reach:g} {unit['distance_unit']}", 22, "strong", ink, "rs")
        flight, type_, high_, arrow, fast, fast_head, turn, far = self.COLUMNS
        scale = (wide_ - pad * 3) / far
        at = lambda x: pad * 1.5 + x * scale
        heads = [(flight, "Flight", "ls"), (type_, "Type", "ls"), (high_ - (0 if self.POINTED else 14), f"Altitude {read['altitude_unit']}", "rs"), (fast_head, f"Speed {read['speed_unit']}", "rs"), (turn, "Heading", "rs"), (far, f"Away {read['distance_unit']}", "rs")]
        for x, words, a in heads:
            say(at(x), 102, words, 14.5, "plain", dim, a)
        y = 148
        self.rows = [[t["hex"], self.side[0] + round(pad * v), self.side[1] + round((148 - 32 + 46 * i) * v), round((wide_ - 2 * pad) * v), round(46 * v)] for i, t in enumerate(self.state["targets"][:len(rows)])]
        for name, kind, alt, way, speed, heading, point, away, what, home, out, alert, flies, on in rows:
            c = KINDS.get(what, ink) if s.get("kinds") and not light else ink
            c = (signs.DARK_RED if light else ALERT) if alert else c if on else mix(c, s["panel"], .45)
            if out and not alert:   # an open mark for one that left, a full one for one that comes home
                d.rectangle([(pad * 1.5 - 9) * v, (y - 20) * v, (pad * 1.5 - 4) * v, (y + 5) * v], outline=ink if light else s["mark"], width=max(1, round(1.4 * v)))
            if home or alert:
                d.rectangle([(pad * 1.5 - 9) * v, (y - 20) * v, (pad * 1.5 - 5) * v, (y + 5) * v], fill=ALERT if alert else ink if light else s["mark"])
            if flies:
                art = fins.mark(flies, max(12, round(35 * v)), ink, s["panel"], load)
                im.paste(art, (round(at(16) * v - art.width / 2), round((y - 8) * v - art.height / 2)), art if on else art.getchannel("A").point(lambda a: a * 55 // 100))
            say(at(flight), y, name, 23, "strong", c)
            say(at(type_), y, kind, 20, "plain", c)
            say(at(high_), y, alt, 22, "plain", c, "rs")
            if way:
                x0, y0 = at(arrow), y - 8
                p = [(x0 - 6, y0 + 5 * way), (x0 + 6, y0 + 5 * way), (x0, y0 - 6 * way)]
                d.polygon([(a * v, b * v) for a, b in p], fill=c)
            say(at(fast), y, speed, 22, "plain", c, "rs")
            say(at(turn), y, (f"{heading}° {point}" if self.POINTED else f"{heading}°") if point else "–", 22, "plain", c, "rs")
            say(at(far), y, away, 22, "strong", c, "rs")
            y += 46
        back = self.state.get("replay")
        notes = [back["say"]] if back else []
        if count > len(rows):
            notes.append(f"{count - len(rows)} more farther away")
        edge = sum(bool(t.get("edge")) for t in self.state["targets"])
        if edge:
            notes.append(f"{edge} on the edge, farther than {reach:g} {unit['distance_unit']}")
        if count > shown:
            notes.append(f"{count - shown} beyond this range")
        if self.state.get("more"):
            notes.append(f"{self.state['more']} more not drawn")
        if unplaced:
            notes.append(f"{unplaced} heard without a position")
        while len(notes) > 1 and wide("plain", ".  ".join(notes) + ".") * 17 > wide_ - pad * 3:   # the least important one goes first
            notes.pop()
        say(at(0), high - 62, ".  ".join(notes) + "." if notes else "Every aircraft heard is on the scope." if count else "No aircraft with a position right now.", 17, "plain", dim)
        say(at(0), high - 34, self.under(), 17, "plain", dim)
        return im


class Scope(View):
    KIND = "radar"

    def __init__(self, w, h, look):
        super().__init__(w, h, look)
        self.upright = h > w
        self.size = min(w, h) if self.upright else min(h, round(w * .62))
        self.disc = (0, 0, self.size, self.size) if self.upright else (0, (h - self.size) // 2, self.size, self.size)
        self.side = (0, self.size, w, h - self.size) if self.upright else (self.size, 0, w - self.size, h)
        self.u = self.size / 1000
        self.mid, self.r = self.size / 2, self.size * (.455 if self.s["rim"] in ("steel", "wood") else .44)
        self.sweeping, self.sheet = look["radar_sweep"] == "on", None
        self.rim = None

    # ---- what does not move
    def case(self):
        """The cabinet around the glass, which never changes."""
        if self.rim:
            return self.rim.copy()
        s, big, k = self.s, self.size * 2, 2
        im = Image.new("RGB", (big, big), s["back"])
        d, m, r = ImageDraw.Draw(im), self.mid * k, self.r * k
        ring = lambda q, **how: d.ellipse([m - q, m - q, m + q, m + q], **how)
        u = self.u * k
        if s["rim"] not in ("bevel", "glow"):   # the frame around the glass throws a shadow on the cabinet
            q = r + (46 if s["rim"] in ("steel", "wood") else 9) * u
            depth.shadow(im, (m - q, m - q, 2 * q, 2 * q), q, 7 * u, 12 * u, .5)
        if s["rim"] in ("line", "none"):
            for i in range(9):
                ring(r + (9 - i) * u, fill=mix(mix(s["panel"], s["grid"], .5), (0, 0, 0), i / 13))
        if s["rim"] == "steel":
            for i in range(24):
                ring(r + (46 - i * 1.6) * u, width=round(3 * u), outline=mix((30, 34, 33), (128, 136, 132), abs(math.sin(i / 7))))
            ring(r + 9 * u, fill=(12, 14, 13))
            for a in range(45, 360, 90):
                x, y = where(1, a, (self.mid * 1.27) * k)
                d.ellipse([m + x - 15 * u, m + y - 15 * u, m + x + 15 * u, m + y + 15 * u], fill=(112, 120, 116), outline=(20, 22, 21), width=round(2 * u))
                d.line([m + x - 10 * u, m + y - 6 * u, m + x + 10 * u, m + y + 6 * u], fill=(30, 33, 32), width=round(4 * u))
        elif s["rim"] == "wood":
            for y in range(0, big, max(2, round(5 * u))):
                d.line([(0, y), (big, y + 9 * u)], fill=mix((66, 44, 27), (98, 67, 41), (math.sin(y / 31 / u) + math.sin(y / 11 / u) + 2) / 4), width=round(5 * u))
            ring(r + 44 * u, fill=(26, 20, 15))
            ring(r + 38 * u, fill=(48, 38, 28))
            ring(r + 8 * u, fill=(14, 9, 5))
        elif s["rim"] == "bevel":
            q = r + 30 * u
            d.rectangle([m - q, m - q, m + q, m + q], fill=s["face"])
            for i in range(round(4 * u)):
                d.line([(m - q + i, m + q - i), (m - q + i, m - q + i), (m + q - i, m - q + i)], fill=(92, 96, 98))
                d.line([(m - q + i, m + q - i), (m + q - i, m + q - i), (m + q - i, m - q + i)], fill=(232, 234, 234))
        elif s["rim"] == "glow":
            glow = Image.new("L", (big // 8, big // 8))
            n, q = big / 16, (r + 10 * u) / 8
            ImageDraw.Draw(glow).ellipse([n - q, n - q, n + q, n + q], fill=150)
            glow = glow.filter(ImageFilter.GaussianBlur(5 * self.u * 2)).resize((big, big), Image.Resampling.BICUBIC)
            im.paste(mix(s["back"], s["beam"], .5), (0, 0, big, big), glow)
        ring(r, fill=s["face"])
        if s["rim"] == "glow":
            for i in range(12):
                ring(r * (1 - i / 12), fill=mix(s["face"], (24, 36, 74), i / 12))
        im = im.reduce(2)
        m, r, u = self.mid, self.r, self.u
        if s["rim"] in ("steel", "wood", "line", "none"):   # light catches the frame at the upper left
            q = r + (45 if s["rim"] in ("steel", "wood") else 8) * u
            depth.bevel(im, (m - q, m - q, 2 * q, 2 * q), q, .32, .3, 2 * u)
        depth.sunk(im, (m - r, m - r, 2 * r, 2 * r), r, u, None, .75 if sum(s["face"]) > 60 else .9, .16, 13)
        glass = Image.new("L", im.size)   # and the glass shines a little there
        ImageDraw.Draw(glass).ellipse([m - r * .93, m - r * .93, m + r * .93, m + r * .93], fill=255)
        cut = Image.new("L", im.size, 255)
        ImageDraw.Draw(cut).ellipse([m - r * .80, m - r * .74, m + r * 1.18, m + r * 1.24], fill=0)
        im.paste(mix((255, 255, 255), s["ink"], .35), (0, 0), depth.part(depth.soft(ImageChops.multiply(glass, cut), 16 * u), .06))
        self.rim = im
        return self.rim.copy()

    def ground(self, reach):
        """The empty scope, glowing and faded. Drawn once for each range."""
        if reach in self.base:
            return self.base[reach]
        s, k, im = self.s, 2, self.case()
        u, m, r = self.u * k, self.mid * k, self.r * k
        area = Image.new("L", (self.size * k, self.size * k))
        ImageDraw.Draw(area).ellipse([m - r, m - r, m + r, m + r], fill=255)
        self.chart(im, reach, lambda d, b: tuple(self.mid + v for v in where(d, b, self.r)), area, self.u)
        mask = Image.new("L", (self.size * k, self.size * k))   # lines are drawn twice as large and shrunk, which makes them smooth
        d = ImageDraw.Draw(mask)
        ring = lambda q, **how: d.ellipse([m - q, m - q, m + q, m + q], **how)
        for i in range(1, 5):
            ring(r * i / 4, outline=255, width=round((2.4 if i == 4 else 1.6) * u))
        for a in range(0, 360, 30):
            x, y = where(1, a, r)
            at = 0 if a % 90 == 0 else .25
            d.line([m + x * at, m + y * at, m + x, m + y], fill=200 if a % 90 == 0 else 100, width=max(1, round(1.4 * u)))
        im.paste(s["grid"], (0, 0), mask.reduce(2))
        on_rim = s["rim"] in ("steel", "wood")
        d, u, m, r = ImageDraw.Draw(im), self.u, self.mid, self.r
        for a in range(0, 360, 5):
            long = 14 if a % 30 == 0 else 9 if a % 10 == 0 else 5
            p, q = where(1, a, r), where(1, a, r + (long if on_rim else -long) * u)
            d.line([m + p[0], m + p[1], m + q[0], m + q[1]], fill=s["mark"] if on_rim else mix(s["grid"], s["ink"], .5), width=max(1, round((2.4 if a % 30 == 0 else 1.4) * u)))
        inks = s["mark"] if s["rim"] in ("steel", "wood") else mix(s["grid"], s["ink"], .6)
        for a in range(0, 360, 30):
            x, y = where(1, a, r + (28 if on_rim or s["rim"] == "glow" else 22 if s["rim"] != "bevel" else 15) * u)
            d.text((m + x, m + y), f"{a or 360:03d}", font=load("strong", round(15 * u)), fill=inks, anchor="mm")
        for i in range(1, 5):   # how far each ring is
            v = reach * i / 4
            self.note(d, reach, (self.mid + 5 * self.u, self.mid - self.r * i / 4 + 4 * self.u), f"{v:g}", font=load("strong", max(9, round(13 * self.u))), fill=mix(s["grid"], s["ink"], .45), anchor="la")
        faded = im.copy()
        if s["fade"] < .8:
            mask = Image.new("L", im.size)
            ImageDraw.Draw(mask).ellipse([self.mid - self.r, self.mid - self.r, self.mid + self.r, self.mid + self.r], fill=round(255 * (1 - s["fade"]) * .55))
            faded.paste(s["face"], (0, 0), mask)
        lit = im.copy()
        if self.sweeping:   # the beam lights the glass itself
            mask = Image.new("L", im.size)
            ImageDraw.Draw(mask).ellipse([self.mid - self.r, self.mid - self.r, self.mid + self.r, self.mid + self.r], fill=62 if s["fade"] < .8 else 80)
            lit.paste(s["beam"], (0, 0), mask)
        if len(self.base) > 3:
            self.base.clear()
            self.marks = {reach: self.marks[reach]}
        self.base[reach] = (blended(lit), blended(faded)) if self.few else (lit, faded)   # the beam mixes the two, and the dots stay
        return self.base[reach]

    # ---- what does
    def spot(self, distance, at):
        x, y = where(distance * self.per, at, self.r / self.state["range"])
        return self.mid + x, self.mid + y

    def scenes(self, painted):
        """The glowing and the faded picture with everything on them."""
        lit, faded = self.ground(self.state["range"])
        lit, faded, u, s = lit.copy(), faded.copy(), self.u, self.s
        flights = [(t, *self.spot(self.away(t), t["bearing"])) for t in painted]
        own = self.airports(ImageDraw.Draw(Image.new("RGB", (1, 1))), self.spot, 1, lambda c: c)   # only to learn where they go
        self.lamps = {}
        labels = self.labels(flights, 17, (self.size, self.size), keep=own)
        for im, k in ((lit, 1), (faded, s["fade"])):
            d = ImageDraw.Draw(im)
            tone = lambda c, more=1: mix(s["face"], c, k * more)
            self.airports(d, self.spot, 1, tone)
            c = tone(s["mark"] if s["rim"] not in ("bevel",) else s["ink"])
            d.ellipse([self.mid - 4 * u, self.mid - 4 * u, self.mid + 4 * u, self.mid + 4 * u], outline=c, width=max(1, round(2 * u)))
            for t, x, y in flights:
                self.blip(d, t, self.faint(tone, t))
                self.pick(d, t, x, y, tone, 17)
            for one in labels:
                self.tag(d, *one, self.faint(tone, one[0]), k * (1 - signs.FADES[one[0].get("quiet") or 0]))
        self.spots = {t["hex"]: [round(x), round(y), round(30 * u), bool(t.get("alert")), self.lamp(t, x, y, 14)] for t, x, y in flights}
        return lit, faded

    def blip(self, d, t, tone):
        s, u, how = self.s, self.u, self.s["blip"]
        x, y = self.spot(self.away(t), t["bearing"])
        c = self.color(t)
        if t.get("edge"):   # an arrowhead on the rim: it is out there, farther than the scope reaches
            turn = math.radians(t["bearing"])
            d.polygon([(x + (a * math.cos(turn) - b * math.sin(turn)) * u, y + (a * math.sin(turn) + b * math.cos(turn)) * u) for a, b in ((0, 0), (8, 13), (-8, 13))], fill=tone(c))
            return
        if self.look["radar_trails"] == "on":
            old = [self.spot(*p[:2]) for p in t["trail"][:-1]] if t["trail"] else []
            for i, (a, b) in enumerate(old[-14:]):
                f = .12 + .5 * (i + 1) / 14 * (14 / max(1, len(old[-14:])))
                q = (1.5 if how in ("diamond", "plane") else 2) * u
                if how == "smear":
                    self.arc(d, t["trail"][:-1][-14:][i], tone(c, f * .8), 3 * u, .8)
                else:
                    d.ellipse([a - q, b - q, a + q, b + q], fill=tone((70, 120, 255) if how == "letter" else c, min(1, f)))
        if t["track"] is not None and how not in ("smear", "plane") and t["speed"]:   # where it will be in a minute
            ahead = min(60 * u, max(12 * u, t["speed"] * 1.15078 / 60 * self.per * self.r / self.state["range"]))
            p = where(1, t["track"], ahead)
            d.line([x, y, x + p[0], y + p[1]], fill=tone(c, .8), width=max(1, round(1.6 * u)))
        q = 5 * u
        full = tone(c)
        if how == "smear":
            self.arc(d, (t["distance"], t["bearing"]), full, 6 * u, 1.3)
        elif how == "star":
            for a in (0, 60, 120):
                p = where(1, a, 7 * u)
                d.line([x - p[0], y - p[1], x + p[0], y + p[1]], fill=full, width=max(1, round(2.2 * u)))
        elif how == "square":
            d.rectangle([x - q, y - q, x + q, y + q], fill=full)
        elif how == "box":
            d.rectangle([x - q, y - q, x + q, y + q], outline=full, width=max(1, round(2 * u)))
        elif how == "letter":
            d.ellipse([x - 8 * u, y - 8 * u, x + 8 * u, y + 8 * u], fill=tone((22, 60, 190)))
            letter = {"private": "V", "military": "M", "police": "P"}.get(t.get("kind"), "A")
            d.text((x, y), letter, font=load("strong", max(9, round(13 * u))), fill=tone((255, 255, 255)), anchor="mm")
        elif how == "diamond":
            q = 6.5 * u
            d.polygon([(x, y - q), (x + q, y), (x, y + q), (x - q, y)], fill=full)
        else:
            turn = math.radians(t["track"] or 0)
            d.polygon([(x + (a * math.cos(turn) - b * math.sin(turn)) * u, y + (a * math.sin(turn) + b * math.cos(turn)) * u) for a, b in PLANE], fill=full)

    def arc(self, d, at, fill, thick, half):
        """A raw radar return: smeared sideways, because the beam is wide."""
        x, y = self.spot(at[0], at[1])
        long = max(half * math.pi / 180 * math.hypot(x - self.mid, y - self.mid), 7 * self.u)
        a, b = where(long, at[1] + 90, 1)
        d.line([x - a, y - b, x + a, y + b], fill=fill, width=max(2, round(thick)))

    def glow(self, head):
        """How lit each direction is: full at the beam, then fading behind it."""
        tail, i = self.s["tail"], round(head / 360 * 256)
        behind = [((i - a) % 256) * 360 / 256 for a in range(256)]
        return [round(255 * math.exp(-b / tail) * min(1, (TAIL - b) / 40)) if b < TAIL else 0 for b in behind]

    def slice(self, start, end):
        """The box around everything between two directions."""
        r, pts = self.r + 4, [(self.mid, self.mid)]
        for a in [start, end, *range(math.ceil(start / 90) * 90, math.floor(end / 90) * 90 + 1, 90)]:
            x, y = where(r, a, 1)
            pts.append((self.mid + x, self.mid + y))
        xs, ys = zip(*pts)
        return max(0, int(min(xs)) - 3), max(0, int(min(ys)) - 3), min(self.size, int(max(xs)) + 4), min(self.size, int(max(ys)) + 4)


class Airspace(View):
    """The sky from a tilt. Every aircraft stands on a post as tall as its altitude, against a cut-away wall marked in feet."""
    TILTS = {"low": 13, "medium": 20, "high": 31}

    KIND = "airspace"
    ACROSS, COLUMNS, TITLE, POINTED = 590, (44, 168, 320, 334, 393, 404, 474, 546), "Airspace", False   # closer together than beside the radar, so the letters stay large
    SHARE = 2 / 3   # of a wide screen. The list gets the rest; an upright screen is all sky

    def __init__(self, w, h, look):
        self.upright = h > w
        sky = w if self.upright else round(w * self.SHARE)
        self.side, self.sheet = None if self.upright else (sky, 0, w - sky, h), None
        w = sky   # from here on, the sky is all there is
        super().__init__(w, h, look)
        self.u = min(w / 1300, h / 1000) if not self.upright else w / 900
        # The owner wants every map north up, so the far side is always north.
        self.facing, tilt = 0, math.radians(self.TILTS[look["airspace_tilt"]])
        self.hills = None, None
        self.faces = {}   # which aircraft are drawn facing right
        self.lean, self.deep = math.sin(tilt), .24
        self.flat = max(.42, self.lean)   # how much planes and shadows are squashed, a little less than the ground so they stay readable
        self.r = w * (.41 if not self.upright else .43)
        self.cx = w / 2
        while True:   # a steep view needs a smaller floor, or no height is left for the altitudes
            flat = self.r * self.lean
            self.cy = h - 66 * self.u - flat / (1 - self.deep)
            self.tall = min((self.cy - (104 if self.upright else 60) * self.u) * (1 + self.deep) - flat, h * (.7 if self.upright else .52))   # the wall reaches up to just under the title, which a wide screen has in the list
            if self.tall >= h * .34:
                break
            self.r *= .97

    def at(self, distance, bearing, feet, reach=None):
        """Where a point in the sky is on the screen. Nearer things are drawn a little larger."""
        d, a = distance * (self.per if reach is None else 1) / (self.state["range"] if reach is None else reach), math.radians(bearing - self.facing)
        x, away = d * math.sin(a), d * math.cos(a)
        k = 1 / (1 + self.deep * away)
        return self.cx + x * self.r * k, self.cy - (away * self.r * self.lean + min(feet or 0, SKY_FT) / SKY_FT * self.tall) * k

    def high(self, distance, bearing, reach=None):
        """How high the ground is there, in feet. distance: in miles, or in shares of the range where reach is given."""
        key = self.state.get("terrain"), self.state.get("middle"), reach or self.state["range"]
        if self.hills[0] != key:   # asked for every bend of every road
            land = self.land(1.03, reach)
            ground = land and terrain.patch(*land)
            self.hills = key, ground and (ground.load(), ground.width, land[2])
        if not self.hills[1]:
            return 0
        dots, n, miles = self.hills[1]
        a, k = math.radians(bearing), distance * (1 if reach is None else reach / self.per) / miles
        return dots[(max(0, min(n - 1, int((1 + k * math.sin(a)) * n / 2))), max(0, min(n - 1, int((1 - k * math.cos(a)) * n / 2))))]

    def surface(self, im, reach):
        """The land itself, as high as the altitude marks say, drawn from the far side to the near side.
        Returns its outline, white on black and twice as large, or None without heights."""
        land = self.land(1.03, reach)
        ground, light = land and terrain.patch(*land), land and terrain.shade(*land)
        if not ground:
            return None
        light = light.resize((100, 100), Image.Resampling.BOX).resize(ground.size, Image.Resampling.BICUBIC)   # each piece of land takes the average of its place
        s, n, half = self.s, 58, ground.width / 2
        turn, px, lit = math.radians(self.facing), ground.load(), light.load()
        base = mix(s["face"], mix(s["grid"], s["beam"], .5), .3)
        low, high = ground.reduce(8).getextrema()
        shades = [mix(base, mix(s["grid"], s["ink"], .45), (v - 128) / 127 * .62) if v >= 128 else mix(base, (0, 0, 0), (128 - v) / 128 * .72) for v in range(256)]
        tint, span = mix(s["grid"], s["ink"], .35), max(high - low, 2500)
        cos, sin = math.cos(turn), math.sin(turn)
        m = Image.new("RGB", (self.w // 2 + 1, self.h // 2 + 1), base)   # half as large: it is softened anyway
        cover = Image.new("L", (self.w * 2, self.h * 2))
        d, c = ImageDraw.Draw(m), ImageDraw.Draw(cover)

        def corner(x, away):   # shares of the range, to the right and into the distance
            e, north = x * cos + away * sin, away * cos - x * sin
            i, j = min(ground.width - 1, int((1 + e / 1.03) * half)), min(ground.width - 1, int((1 - north / 1.03) * half))
            k = 1 / (1 + self.deep * away)
            return (self.cx + x * self.r * k) * 2, (self.cy - (away * self.r * self.lean + min(px[i, j], SKY_FT) / SKY_FT * self.tall) * k) * 2, i, j
        rows = []
        for a in range(n + 1):   # each row reaches from edge to edge, so the rim is smooth
            away = math.cos(math.pi * a / n)
            side = math.sin(math.pi * a / n)
            rows.append([corner(side * (2 * b / n - 1), away) for b in range(n + 1)])
        for back, front in zip(rows, rows[1:]):
            for p, q, r, t in zip(back, back[1:], front[1:], front):
                i, j = (p[2] + r[2]) // 2, (p[3] + r[3]) // 2
                box = [p[:2], q[:2], r[:2], t[:2]]
                d.polygon([(x / 4, y / 4) for x, y in box], fill=mix(shades[lit[i, j]], tint, .3 * (px[i, j] - low) / span))
                c.polygon(box, fill=255)
        m = m.filter(ImageFilter.GaussianBlur(2.2 * self.u)).resize((self.w, self.h), Image.Resampling.BILINEAR, (0, 0, self.w / 2, self.h / 2))   # rolling land, not tiles
        im.paste(m, (0, 0), cover.reduce(2))
        # The land is cut off at the rim: its side reaches down to the floor.
        rim = [row[-1][:2] for row in rows[n // 2:]] + [row[0][:2] for row in rows[:n // 2 - 1:-1]]
        foot = [tuple(v * 2 for v in self.at(1, self.facing + a, 0, 1)) for a in range(90, 271, 4)]
        top = max(0, int(min(y for _, y in rim) / 2) - 4)
        for points, color in ((rim + foot[::-1], mix(base, (0, 0, 0), .4)), (None, mix(base, s["ink"], .4))):
            edge = Image.new("L", (self.w * 2, (self.h - top) * 2))
            low = [(x, y - 2 * top) for x, y in points or rim]
            ImageDraw.Draw(edge).polygon(low, fill=255) if points else ImageDraw.Draw(edge).line(low, fill=255, width=max(1, round(3 * self.u)))
            im.paste(color, (0, top), edge.reduce(2))
        return cover

    def backdrop(self, w, h):
        """The empty sky, which goes on behind the list."""
        s = self.s
        im = Image.new("RGB", (w, h), s["face"])
        shade = Image.linear_gradient("L").resize((w, h)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        im.paste(mix(s["face"], s["back"] if sum(s["back"]) < 380 else s["grid"], .55), (0, 0), shade)
        return im

    def under(self):
        return "Looking north. Each post is as tall as its aircraft is high."

    def ground(self, reach):
        if reach in self.base:
            return self.base[reach]
        s, k = self.s, 2
        im = self.backdrop(self.w, self.h)
        scale = lambda pts: [(x * k, y * k) for x, y in pts]
        at = lambda d, b, f=0: self.at(d, b, f, 1)
        around = lambda d, f, a, b: [at(d, self.facing + i, f) for i in range(a, b + 1, 4)]
        # The floor is a thick disc: a shadow under it, a dark side at the front, and light along its upper edge.
        front, thick = around(1, 0, 88, 272), 15 * self.u
        low = lambda much: [(x, y + much) for x, y in front]
        m = Image.new("L", (self.w, self.h))
        ImageDraw.Draw(m).polygon(low(thick * 2.1) + front[::-1], fill=255)
        im.paste((0, 0, 0), (0, 0), depth.part(depth.soft(m, 11 * self.u), .6))
        m = Image.new("L", (self.w * k, self.h * k))
        ImageDraw.Draw(m).polygon(scale(low(thick) + front[::-1]), fill=255)
        im.paste(mix(s["face"], s["grid"], .42), (0, 0), m.reduce(k))
        m = Image.new("L", (self.w * k, self.h * k))
        ImageDraw.Draw(m).line(scale(low(thick)), fill=255, width=round(3 * self.u * k))
        im.paste((0, 0, 0), (0, 0), depth.part(m.reduce(k), .45))
        fill = Image.new("L", (self.w, self.h))
        d = ImageDraw.Draw(fill)
        d.polygon(around(1, 0, -92, 92) + around(1, SKY_FT, -92, 92)[::-1], fill=26)
        d.polygon(around(1, 0, 0, 360), fill=46)
        im.paste(mix(s["grid"], s["beam"], .5), (0, 0), fill)
        area = Image.new("L", (self.w * k, self.h * k))
        ImageDraw.Draw(area).polygon(scale(around(1, 0, 0, 360)), fill=255)
        area = self.surface(im, reach) or area
        on = lambda d, b: at(d, b, self.high(d, b, reach))
        self.chart(im, reach, on, area, self.u)
        lying = lambda q, a, b, step=4: [on(q, i) for i in range(a, b + 1, step)]
        mask = Image.new("L", (self.w * k, self.h * k))
        d, u = ImageDraw.Draw(mask), self.u * k
        for i in range(1, 5):
            d.line(scale(lying(i / 4, 0, 360)), fill=255 if i == 4 else 170, width=round((2.4 if i == 4 else 1.5) * u))
        for a in range(0, 360, 30):
            d.line(scale([on(i / 16, a) for i in range(17)]), fill=150 if a % 90 == 0 else 70, width=max(1, round(1.3 * u)))
        for f in range(10000, SKY_FT + 1, 10000):
            d.line(scale(around(1, f, -92, 92)), fill=130, width=max(1, round(1.3 * u)))
        for a in range(-92, 93, 23):
            d.line(scale([at(1, self.facing + a), at(1, self.facing + a, SKY_FT)]), fill=70 if abs(a) < 92 else 160, width=max(1, round(1.3 * u)))
        im.paste(s["grid"], (0, 0), mask.reduce(k))
        m = Image.new("L", (self.w * k, self.h * k))
        ImageDraw.Draw(m).line(scale(low(2.2 * self.u)), fill=255, width=round(1.6 * self.u * k))
        ImageDraw.Draw(m).line(scale([(x, y - 2.2 * self.u) for x, y in around(1, SKY_FT, -92, 92)]), fill=200, width=round(1.6 * self.u * k))
        im.paste((255, 255, 255), (0, 0), depth.part(m.reduce(k), .3))
        d, u, ink = ImageDraw.Draw(im), self.u, mix(s["grid"], s["ink"], .6)
        meters = self.look["altitude_unit"] == "m"
        for f in range(10000, SKY_FT + 1, 10000):
            words = f"{round(f * .3048, -1):,.0f} m" if meters else f"{f:,} ft"
            for side, anchor in ((-92, "rm"), (92, "lm")):
                x, y = at(1, self.facing + side, f)
                inside = self.upright
                d.text((x + (8 if side > 0 else -8) * u * (-1 if inside else 1), y - (9 * u if inside else 0)), words, font=load("plain", max(9, round(15 * u))),
                       fill=ink, anchor=anchor if not inside else "lm" if side < 0 else "rm")
        for a, words in ((0, "N"), (45, "NE"), (90, "E"), (135, "SE"), (180, "S"), (225, "SW"), (270, "W"), (315, "NW")):
            behind = math.cos(math.radians(a - self.facing)) > .01   # those in front stay below the land
            x, y = at(1.075, a, self.high(1, a, reach) if behind else 0)
            self.note(d, reach, (x, y), words, font=load("strong", max(9, round((25 if a % 90 == 0 else 15) * u))), fill=s["mark"] if s["rim"] != "bevel" else s["ink"], anchor="mm")
        for i in range(1, 5):
            x, y = on(i / 4, self.facing + 180)
            self.note(d, reach, (x + 5 * u, y - 3 * u), f"{reach * i / 4:g}", font=load("strong", max(9, round(13 * u))), fill=ink, anchor="ls")
        im = blended(im) if self.few else im
        self.base, self.marks = {reach: im}, {reach: self.marks[reach]}
        return im

    def lines(self, t):
        read = self.read
        n, how = numbers(t, read), self.look["radar_labels"]
        if how == "off":
            return []
        if t.get("edge"):
            return self.far_words(t)
        arrow = {1: " ↑", -1: " ↓", 0: ""}[n["way"]]
        out = [self.named(t), f"{n['full']} {read['altitude_unit']}{arrow}"]
        moving = " ".join([f"{n['speed']} {read['speed_unit']}"] * (t["speed"] is not None) + [f"{n['heading']}°"] * (t["track"] is not None))
        return out if how == "brief" or not moving else out + [moving]

    def heading(self, track):
        """The direction on the ground, as an angle clockwise from straight into the distance."""
        return math.radians((track - self.facing) % 360)

    def art(self, t):
        """The aircraft in its own colors, level, facing left or right as it flies. The arrow on the ground shows the exact direction.
        Always the same size, near or far and whichever way it flies, so its colors and name can be made out."""
        across = math.sin(self.heading(t["track"])) if t["track"] is not None else 0
        if t["hex"] not in self.faces or abs(across) > math.sin(math.radians(STRAIGHT)):
            self.faces[t["hex"]] = across > 0
        return aircraft(t.get("picture"), max(12, round(SPAN * self.u / 4) * 4), self.faces[t["hex"]])

    def lying(self, d, x, y, track, fill, size, shape=PLANE):
        """A flat aircraft shape in the plane of the ground."""
        turn, k = self.heading(track), size * self.u
        d.polygon([(x + (a * math.cos(turn) - b * math.sin(turn)) * k, y + (a * math.sin(turn) + b * math.cos(turn)) * self.flat * k) for a, b in shape], fill=fill)

    def aside(self):
        """How far the sky moves to the left, so the flight whose details are open is not under them."""
        clear, t = self.state.get("covered"), next((t for t in self.state["targets"] if t["hex"] == self.state.get("picked") and self.inside(t)), None)
        x = t and self.at(self.away(t), t["bearing"], t["altitude"])[0]
        return round(max(0, min(self.w - clear, x + 110 * self.u - clear))) if t and clear else 0

    def scene(self):
        self.cx = self.w / 2
        ground, aside = self.ground(self.state["range"]), self.aside()
        im = ground.copy()
        if aside:
            im.paste(ground.crop((aside, 0, self.w, self.h)), (0, 0))   # what is left at the right is under the details
            self.cx -= aside
        try:
            im = self.sky(im)
        finally:
            self.cx = self.w / 2
        if not self.side:
            return im
        whole = Image.new("RGB", (self.w + self.side[2], self.h))
        whole.paste(im, (0, 0))
        whole.paste(self.list(), self.side[:2])
        return whole

    def sky(self, im):
        s, u = self.s, self.u
        d, reach = ImageDraw.Draw(im), self.state["range"]
        full = tone = lambda c, more=1: mix(s["face"], c, more)
        own = self.airports(d, lambda far, at: self.at(far, at, self.high(far, at)), .5, tone, 13)
        x, y = self.at(0, 0, self.high(0, 0))
        d.ellipse([x - 8 * u, y - 4 * u, x + 8 * u, y + 4 * u], outline=s["mark"] if s["rim"] != "bevel" else s["ink"], width=max(1, round(2.4 * u)))
        near = [t for t in self.state["targets"] if self.inside(t)]
        flights = [(t, *self.at(self.away(t), t["bearing"], t["altitude"])) for t in near]
        half = {}
        self.faces = {k: v for k, v in self.faces.items() if k in {t["hex"] for t in near}}
        depth = lambda t: math.cos(math.radians(t["bearing"] - self.facing)) * self.away(t)
        for t, x, y in sorted(flights, key=lambda f: -depth(f[0])):   # far ones first, so near ones cover them
            c, tone = self.color(t), self.faint(full, t)
            gx, gy = self.at(self.away(t), t["bearing"], self.high(self.away(t), t["bearing"]))
            if t["track"] is None:
                d.ellipse([gx - 6 * u, gy - 3 * u, gx + 6 * u, gy + 3 * u], fill=tone(c, .5))
            else:   # its shadow on the ground shows exactly where it is headed
                self.lying(d, gx, gy, t["track"], tone(c, .6), 1.1, ARROW)
            d.line([gx, gy, x, y], fill=tone(c, .55), width=max(1, round(2 * u)))
            if self.look["radar_trails"] == "on":
                old = [self.at(p[0], p[1], p[2]) for p in t["trail"] if p[0] * self.per <= reach * 1.02]
                for i, (a, b) in enumerate(old):
                    q = 1.9 * u
                    d.ellipse([a - q, b - q, a + q, b + q], fill=tone(c, .2 + .55 * i / max(1, len(old))))
            art = self.art(t)
            if art:
                half[t["hex"]] = art.width * .42 / u, art.height * .4 / u
            if art:
                gone = signs.FADES[t.get("quiet") or 0]
                im.paste(art, (round(x - art.width / 2), round(y - art.height / 2)), art.getchannel("A").point(lambda v: round(v * (1 - gone))) if gone else art)
            elif t["track"] is None:
                d.ellipse([x - 6 * u, y - 6 * u, x + 6 * u, y + 6 * u], fill=tone(c))
            else:
                self.lying(d, x, y, t["track"], tone(c), 3.6)
            self.pick(d, t, x, y, full, 88, .5)
        moved = self.cx - self.w / 2   # to the left, while details cover the right
        keep = [*own, *((a + moved, b, c + moved, e) for a, b, c, e in self.marks[reach][:8])]   # the eight compass marks come first
        if self.upright:   # beside the list, its panel says all this
            say = lambda x, y, words, px, face, fill, anchor="ls": d.text((x, y), words, font=load(face, max(9, round(px * u))), fill=fill, anchor=anchor)
            mark, dim = s["mark"] if s["rim"] != "bevel" else s["ink"], mix(s["ink"], s["face"], .3)
            say(26 * u, 48 * u, "Airspace", 34, "strong", mark)
            say(self.w - 26 * u, 48 * u, f"Range {reach:g} {self.look['distance_unit']}", 22, "strong", s["ink"], "rs")
            back = self.state.get("replay")
            notes = [*([back["say"]] if back else []), f"{len(near)} aircraft shown"]
            edge = sum(bool(t.get("edge")) for t in near)
            if edge:
                notes.append(f"{edge} on the edge, farther than {reach:g} {self.look['distance_unit']}")
            if len(self.state["targets"]) > len(near):
                notes.append(f"{len(self.state['targets']) - len(near)} beyond this range")
            if self.state.get("more"):
                notes.append(f"{self.state['more']} more not drawn")
            if self.state["unplaced"]:
                notes.append(f"{self.state['unplaced']} heard without a position")
            say(26 * u, 76 * u, ".  ".join(notes) + ".", 17, "plain", dim)
            words = ".  ".join(notes) + "."
            keep += [(0, 0, 34 * u + wide("plain", words) * 17 * u, 84 * u), (self.w - 170 * u, 0, self.w, 84 * u)]
            say(self.w - 26 * u, 76 * u, "Looking north", 17, "plain", dim, "rs")
        self.lamps = {}
        for one in self.labels(flights, 17, (min(self.w, self.state.get("covered") or self.w), self.h - 40 * u), half, keep):
            self.tag(d, *one, self.faint(full, one[0]), 1 - signs.FADES[one[0].get("quiet") or 0])
        self.spots = {t["hex"]: [round(x), round(y - (0 if t.get("alert") else 47 * u)), round((150 if t.get("alert") else 44) * u), bool(t.get("alert")), self.lamp(t, x, y, 44)] for t, x, y in flights}
        return im


# ---- drawn by the helper program
views = {}


def make(kind, w, h, look, state, painted, few=False):
    """The finished pictures: {name: picture}."""
    key = kind, w, h, tuple(sorted(look.items())), few
    if key not in views:
        if len(views) > 3:
            views.clear()
        from .fieldview import Field
        views[key] = {"airspace": Airspace, "airport": Field}.get(kind, Scope)(w, h, look)
    v = views[key]
    if v.state and any(v.state.get(k) != state.get(k) for k in ("middle", "terrain")):   # the board has moved, or the heights have arrived: another ground
        v.base.clear()
    v.state, v.few = state, few
    if kind != "radar":
        return {"whole": v.scene(), "spots": v.spots, "rows": v.rows}
    lit, faded = v.scenes(painted)
    return {"lit": lit, "faded": faded, "list": v.list(), "spots": v.spots, "rows": v.rows}


PLAIN = "spots", "rows"   # lists, not pictures


def shipped(*args):
    return {name: im if name in PLAIN else (im.mode, im.size, im.tobytes()) for name, im in make(*args).items()}


class Live:
    """The radar on a screen. New pictures come from the helper while the beam turns here."""

    def __init__(self, kind, w, h, look, maker=None, few=False):
        self.few, self.kind, self.w, self.h, self.look, self.maker = few, kind, w, h, look, maker
        self.scope = Scope(w, h, look) if kind == "radar" else None
        self.sweeping = kind == "radar" and look["radar_sweep"] == "on"
        self.state, self.painted, self.asked, self.job, self.parts, self.at = None, {}, None, None, None, None
        self.flashed, self.lamps = {}, set()   # when each aircraft was last heard, and the signs that are on screen

    def take(self, state, now):
        self.state, per = state, PER_MI[self.look["distance_unit"]]
        latest = {t["hex"]: t for t in state["targets"] if t.get("edge") or t["distance"] * per <= state["range"]}
        if not self.sweeping or not self.parts or self.asked and self.asked[0] != state["range"]:
            self.painted = latest
        else:   # each aircraft moves when the beam passes it, as on a real scope
            passed, head = min(360, (now - self.at) / TURN_S * 360), beam(now)
            self.painted = {k: t if k not in self.painted or (head - t["bearing"]) % 360 <= passed else self.painted[k] for k, t in latest.items()}
        self.at = now
        self.ask()

    def ask(self):
        want = self.state["range"], self.painted, self.state
        if self.job or want == self.asked:
            return
        self.asked = want
        args = self.kind, self.w, self.h, self.look, self.state, list(self.painted.values()), self.few
        if self.maker:
            self.job = self.maker.run(shipped, *args)
        else:
            self.parts = make(*args)

    def fresh(self):
        """True when new pictures have arrived."""
        if not self.job or not self.job.done():
            return False
        job, self.job = self.job, None
        self.parts = {name: one if name in PLAIN else Image.frombytes(*one) for name, one in job.result().items()}
        self.ask()
        return True

    def whole(self, now, beam_on=True):
        """The complete picture, or None before the first one is ready."""
        if not self.parts:
            return None
        if self.kind != "radar":
            return self.parts["whole"]
        im = Image.new("RGB", (self.w, self.h), self.scope.s["back"])
        im.paste(self.lit(now) if self.sweeping and beam_on else self.parts["lit" if not self.sweeping else "faded"], self.scope.disc[:2])
        im.paste(self.parts["list"], self.scope.side[:2])
        return im

    def lit(self, now, box=None):
        """The scope with its beam, or only the part inside box."""
        c = self.scope
        glow = c.glow(beam(now))
        cut = (lambda im: im.crop(box)) if box else lambda im: im
        return Image.composite(cut(self.parts["lit"]), cut(self.parts["faded"]), cut(angles(c.size)).point(glow))

    def turn(self, now, since, far=TAIL, near=0):
        """(x, y, picture) of the slice that changes as the beam moves on from since. far and near: only what lies between so many degrees behind it."""
        c, head = self.scope, beam(now)
        box = c.slice(head - far - min(200, (now - since) / TURN_S * 360) - 3, head - near + 3)
        return c.disc[0] + box[0], c.disc[1] + box[1], self.lit(now, box)

    def flash(self, names, now):
        """These aircraft have just sent something."""
        self.flashed.update(dict.fromkeys(names, now))

    def sparks(self, now, slow=False):
        """[(x, y, picture)] of what has to be put on the screen now, over the finished picture: a sign for every transmission that has just
        come in, a red mark around an aircraft in an emergency, and the ground itself where a sign has gone out."""
        if not self.parts:
            return []
        era, out, lamps = self.scope.era if self.scope else skin_for(self.look, self.kind) if self.kind != "airport" else "2020s", [], {}
        self.flashed = {k: t for k, t in self.flashed.items() if now - t < signs.BRIGHT_S}
        for key, (x, y, h, alert, lamp) in self.parts.get("spots", {}).items():
            t = self.flashed.get(key)
            if alert and int(now if slow else now * 2) % 2:
                h = max(8, h if self.kind == "airspace" else round(h * 1.7))
                lamps[key, "alarm"] = x - h // 2, y - h // 2, signs.alarm(era, h)
            if t is not None and lamp:
                a, b, h, level, color, back = lamp
                lamps[key, ""] = a, b, signs.gauge(level, True, h, tuple(color), tuple(back), True)
        left, top = self.scope.disc[:2] if self.scope else (0, 0)
        size = self.parts["lit"].size if self.scope else self.parts["whole"].size
        lit = {(max(0, x), max(0, y), min(size[0], x + art.width), min(size[1], y + art.height)) for x, y, art in lamps.values()}
        boxes = lit | self.lamps
        glow = None
        for box in boxes:
            if box[2] <= box[0] or box[3] <= box[1] or box[2] > size[0] or box[3] > size[1]:
                continue
            if not self.scope:
                im = self.parts["whole"].crop(box)
            elif self.sweeping:
                glow = glow or self.scope.glow(beam(now))
                im = Image.composite(self.parts["lit"].crop(box), self.parts["faded"].crop(box), angles(self.scope.size).crop(box).point(glow))
            else:
                im = self.parts["lit"].crop(box)
            for x, y, art in lamps.values():
                a, b = x - box[0], y - box[1]
                if a < im.width and b < im.height and a + art.width > 0 and b + art.height > 0:
                    im.paste(art, (a, b), art)
            out.append((left + box[0], top + box[1], im))
        self.lamps = lit
        return out

    def beam_box(self, tall):
        """Where a browser draws its own beam: middle and radius, as shares of the picture that is tall high."""
        if not self.sweeping:
            return None
        c = self.scope
        return {"x": (c.disc[0] + c.mid) / self.w, "y": (c.disc[1] + c.mid) / tall, "r": c.r / self.w, "color": c.s["beam"], "turn_s": TURN_S, "tail": c.s["tail"]}
