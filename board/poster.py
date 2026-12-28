"""Turns one flight into a travel poster, upright for a landscape screen or a full-width lane for a portrait one.

What stays the same is drawn once and kept ("still"). The numbers go on a copy of it every second ("live").
Sizes are design units: a poster is about 460 wide and a lane 1080 wide, whatever the screen.
"""
import math
import random
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import depth, landmarks, signs
from .geo import NM_PER_MI
from .look import ERAS, units
from .livery import LETTERED, turned
from .pen import FACES, Pen, wide
from .scenery import SEVENTIES, SHIFTS, gradient, scene, shifted
from .sky import WORDS, icon, mix, rgb

ROOT = Path(__file__).resolve().parent.parent
LOGOS = ROOT / "logos"    # not part of the shared project, because logos belong to their owners. Without them, names are set in type.
BLACK = (0, 0, 0)
WHITE, DARK, INK = (255, 255, 255), (16, 18, 38), (28, 28, 32)
CREAM, BROWN = (244, 231, 200), (110, 78, 58)
POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
# Only logos really in use during the decade. A missing one means the name is set in type.
MARKS = {"60": {"DAL": "DAL70", "BOE": "BOEw"}, "70": {"DAL": "DAL66", "SWA": "SWA70", "FFT": "FFT70", "BOE": "BOEw", "AIR": "AIR70"},
         "80": {"DAL": "DAL80", "SWA": "SWA83", "FFT": "FFT70", "BOE": "BOEw", "AIR": "AIR86"}, "90": {"DAL": "DAL90", "BOE": "BOEw", "AIR": "AIR86"},
         "00": {"DAL": "DAL00", "FFT": "FFT90", "BOE": "BOEc", "AIR": "AIR86"}, "10": {"DAL": "DAL", "SWA": "SWA", "FFT": "FFT", "BOE": "BOEc", "AIR": "AIR10"},
         "20": {"DAL": "DAL", "SWA": "SWA", "FFT": "FFT", "BOE": "BOEc", "AIR": "AIR"}}
# decade: tag, headline, numbers, small words; then the same for the paper-white modes: headline and numbers
FACE = {"60": ("geo", "geo", "geo-bold", "geo"), "70": ("geo-bold", "geo-black", "geo-bold", "geo-bold"), "80": ("slant", "slant", "slant", "slant"), "90": ("chunky", "chunky", "chunky", "bold"),
        "00": ("medium", "bold", "bold", "medium"), "10": ("medium", "light", "book", "medium"), "20": ("medium", "heavy", "bold", "medium")}
PLAIN = {"60": "geo", "70": "geo-bold", "80": "slant", "90": "bold", "00": "medium", "10": "light", "20": "heavy"}
PAPER = {"60": ((247, 240, 220), (24, 42, 58)), "70": (CREAM, (43, 33, 38)), "80": ((250, 248, 255), (32, 18, 84)), "90": ((250, 244, 226), (44, 24, 80)),
         "00": ((236, 245, 252), (16, 52, 98)), "10": (WHITE, (52, 73, 94)), "20": ((244, 243, 248), (20, 20, 34))}
NIGHTS = {"60": (20, 28, 44), "70": (30, 30, 52), "80": (14, 10, 38), "90": (26, 20, 46), "00": (8, 20, 44), "10": (33, 43, 54), "20": (16, 16, 28)}
STRIPES = {"60": "1f7a80 d94f2a f2b632", "70": "e99646 d66234 a83834", "80": "35c8d6 ec2a8c ffbe28", "90": "1e9e9a 6a3fa0 f2c230", "00": "0a8fd0 7fd0f7 6fbf3a", "10": "1abc9c 3498db 34495e", "20": "5b6cff ff7eb6 ffb199"}
ACCENT = {"60": "c8421f", "70": "a83834", "80": "d41f7c", "90": "6a3fa0", "00": "0066be", "10": "2c7fb8", "20": "4a40e0"}
TILES = {"60": "1f7a80 d94f2a b87a08 1d3f58", "90": "6a3fa0 1a807d c23f72 44246e", "00": "0070c8 0070c8 0070c8 0070c8", "10": "128a71 2478b0 c4600f 34495e"}
BACKS = {"60": (24, 42, 58), "70": (43, 33, 38), "80": (24, 14, 60), "90": (44, 24, 80), "00": (28, 72, 124), "10": (52, 73, 94), "20": (222, 220, 232)}
KIND = {"commercial": None, "private": (31, 122, 112), "military": (86, 100, 40), "police": (176, 48, 42)}
COAST = set("SAN MIA FLL PBI RSW TPA SRQ PIE MCO JAX EYW DAB MLB PNS VPS ECP MYR CHS SAV HHH ILM ORF LAX SNA LGB SBA OAK SFO HNL OGG KOA LIH ITO SJU STT STX CUN PUJ MBJ NAS AUA CUR GCM SJD PVR BDA ACK MVY HYA BGI UVF PLS POP CZM TQO SXM ANU LIR".split())
HILLS = set("SLC DEN COS ASE EGE JAC BZN MSO GPI BOI SUN HDN MTJ RNO GEG SEA PDX ANC FAI JNU AVL TYS CHA TRI GSP ROA BNA CRW BTV MHT PWM ALB CYS BIL GTF HLN IDA YVR YYC ZRH GVA INN KEF".split())
DRY = set("PHX LAS TUS ABQ ELP PSP AZA IWA SAF ROW MAF LBB AMA YUM FLG GJT SGU DXB DOH AUH RUH JED CAI RAK HMO CUU".split())


# ---------- what a poster says
def setting_for(place, seed):
    """Which scenery suits a city."""
    if not place:
        return ("mount", "city", "beach")[seed % 3]
    for kind, codes in (("beach", COAST), ("mount", HILLS), ("desert", DRY)):
        if place["code"] in codes:
            return kind
    lat, lon = place["lat"], place["lon"]
    if -118 < lon < -103 and 28 < lat < 37:
        return "desert"
    if -125 < lon < -104 and lat >= 37:
        return "mount"
    return "beach" if -98 < lon < -60 and 10 < lat < 30 else "city"


def clock(t, look):
    d = datetime.fromtimestamp(t)
    return d.strftime("%H:%M") if look["clock_hours"] == "24" else d.strftime("%I:%M %p").lstrip("0")


def signed(v):
    return f"{v:,}".replace("-", "−")


def height(feet, look):
    return (f"{round(feet):,}", "ft") if look["altitude_unit"] == "ft" else (f"{round(feet * .3048):,}", "m")


def pace(knots, look):
    unit = look["speed_unit"]
    return ("–" if knots is None else str(round(knots * {"kt": 1, "mph": 1.15078, "km/h": 1.852}[unit])), unit)


def far(miles, look):
    unit = look["distance_unit"]
    v = miles * {"mi": 1, "km": 1.609344, "nm": NM_PER_MI}[unit]
    return (f"{v:.1f}" if v < 100 else str(round(v)), unit)


def warmth(c, look):
    return f"{round(c)}°C" if look["temperature_unit"] == "C" else f"{round(c * 9 / 5 + 32)}°F"


def weather_words(p, look, place=True):
    w, r = p.get("weather"), p.get("route")
    if not w or not r or look["weather"] == "off":
        return ""
    return (r["destination"]["city"] + "  " if place else "") + f"{warmth(w['c'], look)}  {WORDS[w['sky']]}"


AIRPORT = {"to": "Landing at", "from": "Took off from"}   # a flight without a route, seen low at one of the owner's airports


def headline(p):
    """(small line, large line)."""
    r, way = p.get("route"), (p.get("journey") or {}).get("way")
    if r and p.get("homebound"):
        return "Homebound from", r["origin"]["city"]
    if r and way == "arriving":
        return "Arriving from", r["origin"]["city"]
    if r:
        return "Departing for" if way == "departing" else "Passing over to", r["destination"]["city"]
    if p.get("airport"):
        return AIRPORT[p["airport"]["way"]], p["airport"]["code"]
    names = {"private": "Private flight", "military": "Military flight", "police": "Police flight"}
    track = p.get("track")
    going = "Overhead" if track is None else "Heading " + ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")[round(track / 45) % 8]
    return going, names.get(p.get("kind")) or p.get("airline") or "Flight " + p["flight"]


def faces_right(p):
    """Arrivals face right and departures left. A plane with words on it turns only if they can be put right."""
    name = Path(p.get("picture") or "").stem
    if not name or name not in LETTERED and ("-" in name or p.get("kind") in ("military", "police")):
        return False
    r, way = p.get("route"), (p.get("journey") or {}).get("way")
    if way in ("arriving", "departing"):
        return way == "arriving"
    if r and "lon" in r["origin"] and "lon" in r["destination"]:   # the logbook keeps no positions
        return r["destination"]["lon"] > r["origin"]["lon"]
    return (p.get("track") or 0) % 360 < 180


def ends(p, look):
    """The two corners under the logo panel: (label, large, small, flag, the code to stress because it is the owner's airport)."""
    j, r, at = p.get("journey") or {}, p.get("route"), p.get("airport")
    if not r:
        first = j.get("first")
        left = ("Registration", p.get("registration") or "–", "Route not confirmed" if p.get("kind") not in ("private", "military", "police") else "No published route", None, None)
        right = ("First heard", clock(first, look) if first else "–", "", None, None)
        if at:
            spot = (AIRPORT[at["way"]], at["code"], at["name"], None, at["code"])
            return (left, spot) if at["way"] == "to" else (spot, right)
        return left, right
    a, b = r["origin"], r["destination"]
    left = ("Takeoff (est.)", clock(j["took_off"], look), f"{a['city']} {a['code']}") if j.get("took_off") else ("From", a["code"], a["city"])
    right = ("Landing (est.)", clock(j["lands"], look), f"{b['city']} {b['code']}") if j.get("lands") else ("To", b["code"], b["city"])
    return tuple((*words, end.get("flag"), end["code"] if end.get("home") else None) for words, end in ((left, a), (right, b)))


def stats(p, look):
    look = units(look, p.get("turned"))
    rate, track = p.get("rate") or 0, p.get("track")
    return ((far(p["distance"], look), "Nearest" if p.get("nearest") else "Farthest" if p.get("farthest") else "From us"), (height(p["altitude"], look), "Climbing" if rate > 300 else "Descending" if rate < -300 else "Level"),
            (("–", "") if track is None else (f"{round(track) % 360:03d}°", POINTS[round(track / 45) % 8]), "Heading"),
            (pace(p.get("speed"), look), "Fastest" if p.get("fastest") else "Slowest" if p.get("slowest") else "True airspeed" if p.get("speed_kind") == "airspeed" else "Ground speed"))


def small_print(p, look):
    if look["signal_line"] == "off":
        return ""
    m, j = p.get("more") or {}, p.get("journey") or {}
    parts = [("Heard just now" if m["age"] < 3 else f"Heard {m['age']:.0f} s ago") if m.get("age") is not None else None, f"signal {signed(round(p['signal'], 1))} dB" if p.get("signal") is not None else None,
             f"{j['messages']:,} messages" if j.get("messages") else None, p.get("registration")]
    return "  ·  ".join(x for x in parts if x)


def details(p, look):
    """The twelve extra readings of the dense mode. What a plane does not send shows a dash."""
    look = units(look, p.get("turned"))
    m = p.get("more") or {}
    get = lambda k, f=lambda v: str(v): "–" if m.get(k) is None else f(m[k])
    rate = p.get("rate")
    return (("Climb rate", "–" if rate is None else f"{signed(round(rate))} ft/min"), ("Closest so far", " ".join(far(m["closest"], look)) if m.get("closest") is not None else "–"),
            ("Selected altitude", get("selected", lambda v: " ".join(height(v, look)))), ("Indicated airspeed", get("ias", lambda v: " ".join(pace(v, look)))),
            ("Mach", get("mach", lambda v: f"{v:.2f}")), ("Wind", "–" if m.get("wind") is None or m.get("wind_from") is None else f"{round(m['wind_from'])}° {' '.join(pace(m['wind'], look))}"),
            ("Outside air", get("oat", lambda v: warmth(v, look).replace("-", "−"))), ("Squawk", get("squawk")), ("Aircraft ID", p["hex"]),
            ("Tail number", p.get("registration") or "–"), ("Built", str(p["year"]) if p.get("year") else "–"), ("Signal", "–" if p.get("signal") is None else f"{signed(round(p['signal'], 1))} dB"))


def gaze(p):
    """(compass bearing, how high above the horizon) in steps, so the dial is not redrawn for nothing."""
    up = math.degrees(math.atan2(p["altitude"] / 5280, max(.1, p["distance"])))
    return round((p.get("bearing") or 0) / 5) * 5 % 360, round(up / 3) * 3


# ---------- pieces
def figure(shape, w, h, color):
    """A simple drawing of an aircraft facing left, for types without a picture."""
    k = min(w / 300, h / 100)
    im = Image.new("RGBA", (round(300 * k * 2), round(100 * k * 2)), (*color, 0))
    d = ImageDraw.Draw(im)
    solid, soft = (*color, 255), (*color, 190)
    poly = lambda pts, c: d.polygon([(x * k * 2, y * k * 2) for x, y in pts], fill=c)
    box = lambda x, y, bw, bh, c: d.rounded_rectangle([v * k * 2 for v in (x, y, x + bw, y + bh)], bh * k * .8, fill=c)
    if shape == "helicopter":
        box(36, 20, 180, 5, soft); box(122, 22, 6, 14, solid); box(72, 88, 104, 5, soft)
        d.ellipse([v * k * 2 for v in (60, 34, 176, 78)], fill=solid)
        poly([(160, 46), (262, 44), (270, 26), (280, 26), (276, 54), (165, 64)], solid)
    elif shape == "light":
        box(40, 44, 90, 30, solid); box(96, 20, 88, 7, soft); box(33, 34, 5, 50, soft)
        poly([(90, 46), (112, 26), (158, 26), (184, 46), (250, 50), (262, 24), (278, 24), (276, 60), (120, 74), (80, 74)], solid)
    else:
        poly([(120, 66), (176, 66), (236, 96), (214, 96)], soft); box(128, 74, 36, 16, soft)
        box(14, 48, 266, 28, solid); poly([(232, 50), (262, 14), (284, 14), (272, 56)], solid)
    return im.resize((max(1, round(300 * k)), max(1, round(100 * k))), Image.Resampling.LANCZOS)


@lru_cache(maxsize=300)
def outline(picture, right):
    """(width, height, where an antenna can stand: across and down, as shares) of an aircraft's picture."""
    with Image.open(picture) as im:
        im = im.convert("RGBA")
    a = im.getchannel("A").resize((100, max(1, round(100 * im.height / im.width))))
    x = 40
    top = next((y for y in range(a.height) if a.getpixel((x, y)) > 128), 0)
    return im.width, im.height, (1 - x / 100 if right else x / 100), (top + 1) / a.height


def plane(p, web, wide_, tall):
    """The aircraft's picture in screen dots, or a simple drawing."""
    try:
        with Image.open(Path(web) / (p.get("picture") or "none")) as im:
            im = im.convert("RGBA")
    except OSError:
        im = figure(p.get("shape"), wide_ * .9, tall, (122, 136, 158))   # shows on white, on night paper and on every sky
        return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if faces_right(p) else im
    if faces_right(p):
        im = turned(im, Path(p["picture"]).stem)
    k = min(wide_ / im.width, tall / im.height)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS)


def mark(name, w, h, k):
    """A logo in its own colors, or None."""
    try:
        with Image.open(LOGOS / f"{name}.png") as im:
            im = im.convert("RGBA")
    except (OSError, TypeError):
        return None
    im = im.crop(im.getbbox())
    q = min(w / im.width, h / im.height) * k
    return im.resize((max(1, round(im.width * q)), max(1, round(im.height * q))), Image.Resampling.LANCZOS)


def glow(im, k, words, blur, color):
    """Soft shade behind words, given as (x, y, text, face, size, anchor)."""
    m = Image.new("L", im.size)
    q = Pen(m, k)
    for x, y, t, face, px, a in words:
        q.text(x, y, t, face, px, 170, a, stroke=3)
    im.paste(color, (0, 0), m.filter(ImageFilter.GaussianBlur(blur * k)))


def chrome(im, k, t, x, y, px, anchor):
    m = Image.new("L", im.size)
    Pen(m, k).text(x, y, t, "slant", px, 255, anchor)
    pen, b = Pen(im, k), m.getbbox()
    if not b:
        return
    for o in range(6, 0, -1):
        pen.text(x + o, y + o, t, "slant", px, (255, 60, 150) if o > 1 else (30, 12, 80), anchor)
    im.paste(gradient(b[2] - b[0], b[3] - b[1], [WHITE, (190, 235, 255), (90, 130, 220), WHITE, (255, 214, 240)]), b[:2], m.crop(b))


class Style:
    """The colors and lettering of one look."""

    def __init__(self, look, night):
        self.look, self.night = look, night
        st = self.st = ERAS[look["style"]]
        self.n = int(look["palette"]) - 1
        self.shift = SHIFTS[st][self.n] if st in SHIFTS else (0, 1)
        self.casual, self.dense = look["mode"] == "casual", look["mode"] == "dense"
        self.tag, self.big, self.num, self.small = FACE[st] if self.casual else ("book", PLAIN[st], PLAIN[st], "book")
        t = self.tint
        if self.casual:
            self.paper, self.ink = PAPER[st] if not night else (NIGHTS[st], (246, 240, 226))
            self.panel, self.panel_ink = {"60": (255, 251, 238), "90": (255, 252, 242), "70": (251, 246, 233)}.get(st, WHITE), PAPER[st][1]
        else:
            self.paper, self.ink = ((29, 31, 38), (238, 235, 226)) if night else ((253, 252, 248), INK)
            self.panel, self.panel_ink = ((253, 252, 248) if night else WHITE), INK
        self.sub = mix(self.ink, self.paper, .32)
        self.panel_sub = mix(self.panel_ink, self.panel, .32)
        self.accent = SEVENTIES[self.n]["mount"][1][2] if st == "70" else t(rgb(ACCENT[st]))
        self.stripes = SEVENTIES[self.n]["mount"][1] if st == "70" else [t(rgb(x)) for x in STRIPES[st].split()]
        self.lift = mix(self.accent, WHITE, .4) if night else self.accent     # the accent where it sits on dark paper
        self.tiles = [t(rgb(x)) for x in TILES[st].split()] if self.casual and st in TILES else [mix(self.paper, self.ink, .1) if night else WHITE] * 4 if self.casual and st == "20" else None
        if self.tiles and night and st != "20":
            self.tiles = [mix(q, DARK, .35) for q in self.tiles]
        self.back = plain((8, 9, 16) if night else t(BACKS[st]) if self.casual else (222, 219, 214))
        dark = sum(self.paper) < 380
        # How strong shadows and bright edges are: white edges glare on dark paper, and shadows barely show there.
        self.shade, self.shine = (.6, .17) if dark else (.2, .75)
        self.well = mix(self.paper, BLACK if dark else self.ink, .34 if dark else .035)
        self.back_ink = WHITE if sum(self.back) < 380 else (30, 30, 40)

    def tint(self, c):
        return shifted(c, self.shift)

    def case(self, words, small=False):
        """Each decade's way with capitals."""
        if not self.casual:
            return words
        if self.st == "60":
            return words.lower()
        return words.upper() if self.st in ("70", "80") or self.st == "10" and small else words


def plain(c):
    """The nearest color that a 16-bit screen can show, so that cards and the gaps between them match there."""
    return tuple(round(round(v * n / 255) * 255 / n) for v, n in zip(c, (31, 63, 31)))


def new_pill(pen, x, y, s, h=26, right=True):
    """Marks an aircraft on its first visit, in the shapes of the decade. Returns its width."""
    st, S, face = s.st, 3, s.num if s.casual else "bold"
    words = {"60": "new", "90": "new!", "70": "NEW", "80": "NEW", "10": "NEW"}.get(st, "New") if s.casual else "New"
    k = pen.k * S
    px = h * (.5 if st == "70" and s.casual else .62)
    w, P = wide(face, words) * px + h * .95, h * .35 if s.casual and st in ("60", "90") else 2
    o = Image.new("RGBA", (round((w + 2 * P) * k), round((h + 2 * P) * k)))
    q = Pen(o, k)
    cx, cy, color = P + w / 2, P + h / 2, WHITE
    if not s.casual:
        color = s.accent
        q.box(P, P, w, h, None, h / 2, color, 2)
    elif st == "60":
        q.poly([(cx + (w / 2 + (P if i % 2 == 0 else 0)) * math.cos(math.pi * i / 14), cy + (h / 2 + (P if i % 2 == 0 else 0)) * math.sin(math.pi * i / 14)) for i in range(28)], s.tint((217, 79, 42)))
    elif st == "70":
        for i, c in enumerate(reversed(s.stripes)):
            g = i * h * .085
            q.box(P + g, P + g, w - 2 * g, h - 2 * g, c, h / 2 - g)
        q.box(P + h * .24, P + h * .17, w - h * .48, h * .66, (250, 238, 208), h * .33)
        color = (110, 36, 34)
    elif st == "80":
        pts = [(P + h * .3, P), (P + w, P), (P + w - h * .3, P + h), (P, P + h)]
        q.poly(pts, (24, 10, 60))
        q.line(pts + pts[:2], (53, 232, 240), 3)
        color = (255, 120, 190)
    elif st == "90":
        r = random.Random(9)
        for dx, dy, c in ((2.3, 2.7, s.tint((106, 63, 160))), (0, 0, (242, 194, 48))):
            pts = []
            for i in range(26):
                a = math.tau * i / 26
                pts.append((cx + dx + (w / 2 + r.uniform(-1, 4)) * math.copysign(abs(math.cos(a)) ** .6, math.cos(a)), cy + dy + (h / 2 + r.uniform(-1, 4)) * math.copysign(abs(math.sin(a)) ** .6, math.sin(a))))
            q.poly(pts, c)
        color = (44, 24, 80)
    elif st == "00":
        q.box(P, P, w, h, (66, 140, 24), h / 2)
        q.box(P + h * .2, P + h * .08, w - h * .4, h * .36, (150, 205, 110), h * .18)
    elif st == "10":
        q.box(P, P, w, h, (200, 52, 38))
        q.poly([(P + w, P), (P + w, P + h), (P + w - h * .3, cy)], (0, 0, 0, 0))
        cx -= h * .12
    else:
        q.box(P, P, w, h, s.accent, h / 2)
    q.text(cx, cy, words, face, px, color, "mm")
    o = o.resize((round(o.width / S), round(o.height / S)), Image.Resampling.LANCZOS)
    pen.paste(o, x - w - P if right else x - P, y - P)
    return w


def kind_pill(pen, x, y, kind, s, px=13):
    """Commercial, private, military or police. Commercial is only an outline, so the rarer ones stand out."""
    fill, words = KIND[kind], kind.capitalize()
    w = wide("bold", words) * px + px * 1.4
    pen.box(x, y, w, px * 1.6, fill, px * .8, None if fill else s.panel_sub, 1.4)
    pen.text(x + w / 2, y + px * 1.18, words, "bold", px, WHITE if fill else s.panel_sub, "ms")
    return w


def badge(pen, x, y, p, s, h=28, right=False):
    """Marks a flight that can be followed because one of the owner's airports is an end of it. Going there: a little house and the code. Come from
    there: an open badge with a plane's way up. Returns its width, 0 if it is neither."""
    code, home = p.get("homebound") or p.get("outbound"), bool(p.get("homebound"))
    if not code:
        return 0
    face, px, full = s.num if s.casual and s.st != "90" else "bold", h * .66, s.casual and home
    w = badge_width(p, s, h)
    x = x - w if right else x
    fill, ink = (s.accent, WHITE) if full else (s.paper, s.lift if not s.casual or s.night else s.accent)
    r = {"60": 0, "80": 0, "10": 2, "00": 8}.get(s.st, h / 2) if s.casual else h / 2
    if s.casual:
        depth.shadow(pen.im, [v * pen.k for v in (x, y, w, h)], r * pen.k, 2 * pen.k, 3 * pen.k, .3)
    pen.box(x, y, w, h, fill, r, ink if not full else s.stripes[2] if s.st in ("70", "80", "90") else None, 1.6)
    a, b, q = x + h * .72, y + h * .5, h * .3
    if home:
        pen.poly([(a - q * 1.15, b - q * .05), (a, b - q * 1.05), (a + q * 1.15, b - q * .05), (a + q * .75, b - q * .05), (a + q * .75, b + q), (a + q * .24, b + q), (a + q * .24, b + q * .3), (a - q * .24, b + q * .3), (a - q * .24, b + q), (a - q * .75, b + q), (a - q * .75, b - q * .05)], ink)
    else:   # an arrow up from the ground
        pen.poly([(a - q * 1.1, b + q * .35), (a + q * .3, b - q * .42), (a + q * .02, b - q * .95), (a + q * 1.15, b - q * .85), (a + q * .72, b + q * .3), (a + q * .5, b - q * .06), (a - q * .9, b + q * .7)], ink)
        pen.box(a - q * 1.1, b + q * .84, q * 2.2, q * .2, ink)
    pen.text(x + h * 1.2, y + h * .5 + px * .36, code, face, px, ink)
    return w


def badge_width(p, s, h=28):
    code = p.get("homebound") or p.get("outbound")
    return wide(s.num if s.casual and s.st != "90" else "bold", code) * h * .66 + h * 1.75 if code else 0


def panel(pen, p, x, y, w, s, r=0):
    """Airline, flight number, maker and model. The same boxes in every look, always on light paper so no logo is recolored."""
    look, name = s.look, p.get("airline") or {"military": "Military", "police": "Police"}.get(p.get("kind"), "Private")
    box = [v * pen.k for v in (x, y, w, 143)]
    if s.casual:
        depth.shadow(pen.im, box, r * pen.k, 3 * pen.k, 5 * pen.k, .22)
        pen.box(x, y, w, 143, s.panel, r)
        depth.bevel(pen.im, box, r * pen.k, .5, .12, pen.k)
    else:
        depth.raised(pen.im, box, r * pen.k, s.panel, pen.k, max(.2, s.shade * .9))
    marks, code, left, right = MARKS[s.st], (p.get("callsign") or "")[:3], x + 14, x + w - 14
    size = pen.fit(p["flight"], s.num, 46, w * .52)
    used = wide(s.num, p["flight"]) * size
    art = mark(marks.get(code), min(196, w - 46 - used), 54 if look["kind_pill"] == "on" else 68, pen.k) if p.get("kind") == "commercial" else None
    pen.text(right, y + 77, p["flight"], s.num, size, s.accent, "rs")
    if art:
        pen.paste(art, left, y + 9)
        pen.text(right, y + 30, name, "medium", 19, s.panel_ink, "rs", w * .5)
        if look["kind_pill"] == "on":
            kind_pill(pen, left, y + 68, p["kind"], s, 11)
    else:
        pen.text(left, y + 34, name, "bold", 25, s.panel_ink, "ls", w - 28)
        if look["kind_pill"] == "on" and p.get("kind"):
            kind_pill(pen, left, y + 54, p["kind"], s, 14)
    depth.groove(pen.im, left * pen.k, right * pen.k, (y + 91) * pen.k, pen.k, .2, 0 if s.casual else .8)
    maker = {"Boeing": "BOE", "Airbus": "AIR"}.get(p["type_name"].split(" ")[0])
    tag = 74 if p.get("new") and look["new_pill"] == "on" else 0
    size = pen.fit(p["type_name"], s.num, 28, w - 28 - tag, 14)
    words = pen.cut(p["type_name"], s.num, size, w - 28 - tag)
    room = w - 28 - tag - wide(s.num, words) * size - 14
    art = maker and room > 40 and mark(marks.get(maker), min(room, 165), 34 if marks.get(maker) in ("AIR70", "AIR86", "BOEc") else 26, pen.k)
    if art:
        pen.paste(art, left, y + 117 - art.height / pen.k / 2)
        pen.text(right, y + 127, words, s.num, size, s.panel_ink, "rs")
        edge = right - wide(s.num, words) * size - 10
        if tag:
            new_pill(pen, edge, y + 104, s)
    else:
        pen.text(left, y + 127, words, s.num, size, s.panel_ink)
        if tag:
            new_pill(pen, right, y + 104, s)


def number(pen, x, y, v, face, px, room, fill):
    """A number with its unit right beside it, all at one size that also fits the longest reading. The degree sign is drawn,
    because its spacing differs between fonts."""
    n, unit = v
    deg, n = n.endswith("°"), n.rstrip("°")
    need = max(wide(face, a) + .14 + b + wide(face, c) * .5 for a, b, c in ((n, .26 if deg else 0, unit), ("37,000", 0, "ft")))
    px = min(px, room / need)
    pen.text(x, y, n, face, px, fill)
    x += wide(face, n) * px
    if deg:
        r = px * .11 * pen.k   # drawn larger and shrunk, or so small a ring looks rough
        n = max(5, math.ceil(2 * r) + 2)
        dot = Image.new("L", (n * 6, n * 6))
        ImageDraw.Draw(dot).ellipse([(n / 2 - r) * 6, (n / 2 - r) * 6, (n / 2 + r) * 6, (n / 2 + r) * 6], outline=255, width=max(5, round(px * .052 * pen.k * 6)))
        pen.im.paste(fill, (round((x + px * .145) * pen.k - n / 2), round((y - px * .62) * pen.k - n / 2)), dot.reduce(6))
        x += px * .2
    pen.text(x + px * .14, y, unit, face, px * .5, fill)


def label(pen, x, y, words, s, room, middle=False):
    """Where the weather is, how warm, and what it is, always in words."""
    if not words:
        return
    px = pen.fit(words, "medium", 19, room - 24, 12)
    words = pen.cut(words, "medium", px, room - 24)
    w = wide("medium", words) * px + 24
    x = x - w / 2 if middle else x
    pen.box(x, y, w, 32, (20, 24, 40), 0 if s.st in ("60", "70", "90") else 16)
    pen.text(x + 12, y + 22, words, "medium", px, WHITE)


BEST = {"nearest": None, "farthest": None, "fastest": "rabbit", "slowest": "turtle"}


def named(pen, x, y, name, face, px, s, fill, room=None, on=None):
    """The small words under a reading. The nearest, farthest, fastest and slowest flight of all get a mark there instead. on: the color of the tile behind it."""
    if name.lower() not in BEST:
        return pen.text(x, y, name, face, px, fill, room=room)
    w, art, color = wide("bold", name) * px + px * 1.1, BEST[name.lower()], on or (DARK if s.night else WHITE)
    if art:   # a rabbit or a turtle in front of the word
        art = signs.animal(art, max(8, round(px * 1.12 * pen.k)), tuple(color))
        gap = art.width / pen.k + px * .3
        pen.box(x - 1, y - px * 1.02, w + gap, px * 1.38, WHITE if on else s.lift, px * .69)
        pen.paste(art, x + px * .5, y - px * .88)
        return pen.text(x - 1 + px * .55 + gap, y, name, "bold", px, color)
    pen.box(x - 1, y - px * 1.02, w, px * 1.38, WHITE if on else s.lift, px * .69)
    pen.text(x - 1 + w / 2, y, name, "bold", px, on or (DARK if s.night else WHITE), "ms")


def dial(pen, cx, cy, R, p, s):
    """Where to look: a small compass with the plane on it."""
    brg, up = gaze(p)
    pen.ring(cx, cy, R, None, s.sub, 2)
    pen.ring(cx, cy, R / 2, None, mix(s.paper, s.ink, .2), 1)
    pen.text(cx, cy - R - 6, "N", "book", 15, s.sub, "ms")
    a, r = math.radians(brg), R * min(1, p["distance"] / 12) ** .6
    x, y = cx + r * math.sin(a), cy - r * math.cos(a)
    pen.line([(cx, cy), (x, y)], s.lift, 2)
    pen.ring(x, y, 6, s.lift)
    pen.text(cx, cy + R + 20, f"Look {POINTS[round(brg / 45) % 8]}, {up}° up", "book", 15, s.ink, "ms")


def chart(pen, x, y, w, name, values, s, tall=68):
    pen.text(x, y + 16, name, "book", 14, s.sub)
    pen.line([(x, y + tall), (x + w, y + tall)], mix(s.paper, s.ink, .2), 1)
    known = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(known) < 2:
        return
    low, high = min(v for _, v in known), max(v for _, v in known)
    mid, span = (low + high) / 2, max(high - low, abs(high) * .06, 1)
    pen.line([(x + w * i / (len(values) - 1), y + 22 + (tall - 22) * (.5 - .8 * (v - mid) / span)) for i, v in known], s.lift, 3)


# ---------- the two layouts
def free(p, art, k, x, y, left, right, top):
    """Where a landmark can be seen behind a plane that is drawn at x, y: (left, right, top, upper edge of the body), all in design units.
    That is over the front of the plane, because its tail stands high. All pictures have about the same shape."""
    if not art:
        return left, right, top, top + (right - left) * .5
    room = (right - left) * .78
    return (right - room, right, top, y + .43 * art.height / k) if faces_right(p) else (left, left + room, top, y + .43 * art.height / k)


def beyond(p):
    """The end of the route whose land a card shows: where an arrival comes from, or where any other flight goes. None without a route."""
    return p.get("route") and p["route"]["origin" if (p.get("journey") or {}).get("way") == "arriving" else "destination"]


def background(p, s, w, h, k, S, spot):
    """The scene of a flight. spot is the place for a landmark, from free()."""
    seed = int(p["hex"].encode().hex(), 16) % 9973
    place = beyond(p)
    mark, kind = landmarks.find(place) or (None, None)
    kind = kind or setting_for(place, seed)
    if kind == "city" and mark and mark.startswith("small"):   # a small town has no towers behind it
        kind = "mount"
    wx = p.get("weather") if s.look["weather"] == "on" and p.get("route") else None
    return scene(s.st, kind, (round(w * k), round(h * k)), s.n, wx and wx["sky"], wx and wx["wind"], s.night, seed, S,
                 mark, (spot[0] / w, spot[1] / w, spot[2] / h, spot[3] / h))


class Poster:
    """Upright, for landscape screens."""
    DESIGN = 460

    def __init__(self, s, size, web, S=2):
        self.s, self.size, self.web, self.S = s, size, web, S
        self.k = k = min(size[0] / 460, size[1] / (1000 if s.dense else 860))
        self.w, self.h = size[0] / k, size[1] / k
        self.top = self.h - {"60": 498, "70": 520, "80": 512}.get(s.st, 502) if s.casual else 280 if s.dense else self.h - 572
        self.live_top = self.top + (157 if s.casual else 152)
        self.low = int(self.live_top * k)   # everything that changes every second is below this

    def still(self, p):
        s, w, h, k = self.s, self.w, self.h, self.k
        im = Image.new("RGB", self.size, s.paper)
        pen = Pen(im, k)
        self._casual(im, pen, p) if s.casual else self._plain(im, pen, p)
        return im

    def _casual(self, im, pen, p):
        s, w, st, top = self.s, self.w, self.s.st, self.top
        m = {"70": 14, "80": 10, "00": 10, "20": 10}.get(st, 0)
        art = plane(p, self.web, *(v * self.k for v in self._art()))
        x, y = (w - art.width / self.k) / 2 if art else 0, top * .36
        left, right, high, low = free(p, art, self.k, x, y, 14, w - 14, 134)
        bg = background(p, s, w - 2 * m, top - m, self.k, self.S, (left - m, right - m, high - m, low - m))
        if st in ("00", "20"):
            mask = Image.new("L", bg.size)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, bg.width - 1, bg.height - 1], (26 if st == "20" else 14) * self.k, fill=255)
            im.paste(bg, (round(m * self.k),) * 2, mask)
        else:
            pen.paste(bg, m, m)
        if st == "80":
            pen.box(m, m, w - 2 * m, top - m, None, 0, WHITE, 3)
        if art:
            if st in ("00", "20"):
                shade = Image.new("RGBA", art.size, (10, 20, 60, 0))
                shade.putalpha(art.getchannel("A").point(lambda v: round(v * .32)))
                pen.paste(shade.filter(ImageFilter.GaussianBlur(9 * self.k)), x + 4, y + 18)
            else:
                depth.under(im, art, x * self.k, y * self.k, 10 * self.k, 7 * self.k, .26)
            pen.paste(art, x, y)
        self._head(im, pen, p)
        badge(pen, w - 14, 12, p, s, right=True)
        label(pen, w / 2, top - 44, weather_words(p, s.look), s, w - 40, True)
        px = {"70": 14, "80": 10, "00": 10, "20": 10}.get(st, 0)
        if st == "70":
            pen.box(px, top, w - 2 * px, 8, s.accent)
        panel(pen, p, px, top + 6, w - 2 * px, s, {"00": 14, "20": 22}.get(st, 0))
        if s.tiles:
            for x, y, tw, th, c in self._tiles():
                if st == "00":
                    g = gradient(round(tw * self.k), round(th * self.k), [mix(c, WHITE, .3), c, mix(c, (0, 60, 120), .25), c])
                    mask = Image.new("L", g.size)
                    ImageDraw.Draw(mask).rounded_rectangle([0, 0, g.width - 1, g.height - 1], 16 * self.k, fill=255)
                    im.paste(g, (round(x * self.k), round(y * self.k)), mask)
                else:
                    pen.box(x, y, tw, th, c, 22 if st == "20" else 0)
                depth.bevel(im, [v * self.k for v in (x, y, tw, th)], {"00": 16, "20": 22}.get(st, 0) * self.k, .3, .16, 1.5 * self.k)

    def _art(self):
        """The room for the plane, in design units: (width, height)."""
        s = self.s
        return (min(self.w - 16, 476), self.top * .56) if s.casual else (min(300 if s.dense else self.w - 44, 440), 140 if s.dense else self.top - 150)

    def spots(self, p):
        """Where the signs of the radio go: [(kind, left, top, height)] in design units."""
        return [("bars", self.w - 68, self.h - 38, 30)]

    def _tiles(self):
        gap = {"90": 8, "00": 8, "20": 10}.get(self.s.st, 0)
        y, tw, th = self.live_top + 98, (self.w - 3 * gap) / 2, (206 - gap) / 2
        return [(gap + (i % 2) * (tw + gap), y + (i // 2) * (th + gap), tw, th, c) for i, c in enumerate(self.s.tiles)]

    def _head(self, im, pen, p):
        s, w, st = self.s, self.w, self.s.st
        tag, big = headline(p)
        tag, big = s.case(tag, True), s.case(big)
        on = {"60": (247, 240, 220), "70": (246, 234, 206) if s.night else s.ink, "20": WHITE if s.night else s.ink}.get(st, WHITE)
        if st == "60":
            size = pen.fit(big, s.big, 88, w - 48, 30)
            glow(im, self.k, [(24, 44, tag, s.tag, 26, "ls"), (22, 46 + size * .95, pen.cut(big, s.big, size, w - 44), s.big, size, "ls")], 7, (16, 52, 60))   # a pale cloud may be behind it
            pen.text(24, 44, tag, s.tag, 26, on)
            pen.text(22, 46 + size * .95, big, s.big, size, on, room=w - 44)
        elif st == "90":
            pen.text(26, 42, tag, s.tag, 22, WHITE, stroke=4, edge=(44, 24, 80))
            size = pen.fit(big, s.big, 60, w - 60, 26)
            big = pen.cut(big, s.big, size, w - 50)
            for o, c in ((6, mix(s.accent, (20, 10, 50), .4)), (3, (242, 194, 48))):
                pen.text(24 + o, 108 + o, big, s.big, size, c)
            pen.text(24, 108, big, s.big, size, WHITE, stroke=1, edge=(44, 24, 80))
        elif st == "20":
            pen.text(32, 54, tag, s.tag, 23, on, room=w - 60)
            pen.text(30, 112, big, s.big, 62, on, room=w - 60)
        else:
            y1, y2, px, face = {"70": (50, 112, 64, 22), "80": (48, 114, 72, 25), "00": (50, 108, 62, 25), "10": (46, 108, 62, 20)}[st]
            size = pen.fit(big, s.big, px, w - 56, 26)
            big = pen.cut(big, s.big, size, w - 50)
            if st in ("00", "10"):
                glow(im, self.k, [(w / 2, y1, tag, s.tag, face, "ms"), (w / 2, y2, big, s.big, size, "ms")], 8, (0, 50, 110) if st == "00" else (30, 44, 58))
            pen.text(w / 2, y1, tag, s.tag, face, on, "ms", stroke=1 if st == "80" else 0, edge=(50, 20, 90))
            if st == "80":
                chrome(im, self.k, big, w / 2, y2, size, "ms")
            else:
                pen.text(w / 2, y2, big, s.big, size, on, "ms")

    def _plain(self, im, pen, p):
        s, w, top, m = self.s, self.w, self.top, 22
        for i, c in enumerate(s.stripes):
            pen.box(m + i * 38, 24, 37, 6, c)
        tag, big = headline(p)
        pen.text(m, 64, tag, "book", 20, s.sub)
        words = weather_words(p, s.look, False)
        if words:
            taken = wide("book", tag) * 20 + badge_width(p, s, 24) + 16
            pen.text(w - m, 64, words, "book", pen.fit(words, "book", 18, w - 2 * m - taken, 12), s.sub, "rs")
            icon(pen.d, p["weather"]["sky"], (w - m - 26) * self.k, 26 * self.k, 17 * self.k, s.ink, s.lift, max(2, round(2.5 * self.k)))
        badge(pen, m + wide("book", tag) * 20 + 9, 46, p, s, 24)
        pen.text(m - 2, 118, big, s.big, 56, s.ink, room=w - 2 * m)
        room = (300 if s.dense else w - 2 * m, 140 if s.dense else top - 150)
        art = plane(p, self.web, *(v * self.k for v in self._art()))
        if art:
            ph, pw = art.height / self.k, art.width / self.k
            x, y = m if s.dense else (w - pw) / 2, 130 + (room[1] - ph) / 2
            depth.under(im, art, x * self.k, y * self.k, 13 * self.k, 9 * self.k, s.shade * 1.2)
            pen.paste(art, x, y)
        panel(pen, p, m - 8, top - 4, w - 2 * m + 16, s, 12)
        self._wells(im)

    def _wells(self, im):
        """The recessed places for the readings, which are written into them every second."""
        s, w, k, y = self.s, self.w, self.k, self.live_top + 98
        sink = lambda x, top, wide_, tall, r=9, deep=3.4: depth.sunk(im, [v * k for v in (x, top, wide_, tall)], r * k, k, s.well, s.shade, s.shine, deep)
        row = 74 if s.dense else 112
        for i in range(4):
            x = 22 + (i % 2) * w * .47
            sink(x - 10, y + 4 + (i // 2) * row, (w * .47 - 8) if i % 2 == 0 else w - x - 2, row - 6)
        if not s.dense:
            return
        sink(w - 76 - 50, 200 - 50, 100, 100, 50, 5)
        y, cw = y + 152, (w - 44) / 3
        for i in range(12):
            sink(14 + (i % 3) * cw, y + 8 + (i // 3) * 46, cw - 4 if i % 3 < 2 else w - 28 - 2 * cw, 43, 6, 2.4)
        y += 192
        if self.h - y > 96:
            gw, tall = (w - 64) / 2, self.h - y - 44
            for x in (22, 42 + gw):
                sink(x - 8, y + 2, gw + 16, tall + 5, 7, 3)

    def top_live(self, p):
        """What changes in the upper part. While it stays the same, only the lower part is sent to the screen."""
        return (gaze(p), round(p["distance"])) if self.s.dense else None

    def live(self, im, p):
        s, w, look = self.s, self.w, self.s.look
        pen, st, y = Pen(im, self.k), s.st, self.live_top
        up = s.casual and st in ("70", "80", "10")
        head = s.lift if st == "80" and s.casual else s.sub
        for i, (a, b, c, code, mine) in enumerate(ends(p, look)):
            anchor, x = ("rs", w - 22) if i else ("ls", 22)
            pen.text(x, y + 22, a.upper() if up else a.lower() if s.casual and st == "60" else a, s.small if s.casual else "book", 17, head, anchor)
            px = pen.text(x, y + 57, b, s.num, 34, s.ink, anchor, w / 2 - 30)
            pen.mark(x, y + 57, b, mine, s.num, px, s.lift, anchor)
            pen.place(x, y + 83, c, "medium", 20, s.ink, anchor, w / 2 - 30, code, mine if mine != b else None, s.lift)
        y += 98
        if s.casual:
            if st == "70":
                pen.line([(14, y), (w - 14, y)], s.stripes[1], 4)
            elif st == "80":
                for i, c in enumerate(s.stripes):
                    pen.box(10, y + i * 4, w - 20, 3, c)
            spots = [(x + 16, ty, tw, th) for x, ty, tw, th, _ in self._tiles()] if s.tiles else [(22 + (i % 2) * (w * .47), y + 4 + (i // 2) * 98, w * .5, 98) for i in range(4)]
            for i, ((v, name), (x, ty, tw, th)) in enumerate(zip(stats(p, look), spots)):
                ink = s.ink if not s.tiles or st == "20" else WHITE
                number(pen, x, ty + 58, v, s.num, 54, tw - 30, ink)
                named(pen, x, ty + 82, name.upper() if up else name.lower() if st == "60" else name, s.small, 17, s, head if not s.tiles else s.sub if st == "20" else WHITE, tw - 26, s.tiles[i] if ink == WHITE else None)
        else:
            row, big = (74, 44) if s.dense else (112, 60)
            for i, (v, name) in enumerate(stats(p, look)):
                x, ty = 22 + (i % 2) * w * .47, y + row * .62 + (i // 2) * row
                number(pen, x, ty, v, s.num, big, w * .415, s.ink)
                named(pen, x, ty + (21 if s.dense else 26), name, "book", 16 if s.dense else 18, s, s.sub)
        if s.dense:
            dial(pen, w - 76, 200, 48, p, s)
            y += 152
            cw = (w - 44) / 3
            for i, (name, v) in enumerate(details(p, look)):
                x, ty = 22 + (i % 3) * cw, y + 30 + (i // 3) * 46
                pen.text(x, ty, v, s.num, 22, s.ink, room=cw - 16)
                pen.text(x, ty + 16, name, "book", 13.5, s.sub, room=cw - 4)
            y += 192
            pts = (p.get("journey") or {}).get("points") or []
            if self.h - y > 96:
                gw, tall = (w - 64) / 2, self.h - y - 44
                chart(pen, 22, y, gw, "Altitude, last 5 min", [a for _, a, _ in pts], s, tall)
                chart(pen, 42 + gw, y, gw, "Signal, last 5 min", [b for _, _, b in pts], s, tall)
        mid = s.casual and not p.get("bars")   # the gauge has the right end
        words, room = small_print(p, look), w - 102 if p.get("bars") else w - 44
        while "  ·  " in words and wide("italic", words) * max(13.5, 7 / self.k) > room:   # rather less than too small to read
            words = words.rpartition("  ·  ")[0]
        pen.text(w / 2 if mid else 22, self.h - 13, words, "italic", 17, s.sub, "ms" if mid else "ls", room)


class Lane:
    """Full width, for portrait screens. The plane is always on the left with the headline beside it.

    Casual lanes are small posters: the scene fills the left side from top to bottom and runs on behind the headline.
    """
    LEFT, PANEL = 384, 326
    phone = False

    def __init__(self, s, size, web, S=2):
        self.s, self.size, self.web, self.S = s, size, web, S
        self.k = k = min(size[0] / 1080, size[1] / (420 if s.dense else 340))
        self.w, self.h = size[0] / k, size[1] / k
        self.top = self.h - (328 if s.dense else 240)
        self.live_top = self.top
        self.low = int(self.top * k)
        self.ends = self.LEFT + self.PANEL + 24 if s.casual else 474   # where takeoff and landing begin

    def _art(self):
        """The room for the plane, in design units: (width, height, how much of the lane it has from top to bottom)."""
        split = self.s.casual or self.phone      # the plane has the left side for itself, from top to bottom
        tall = self.top + (108 if self.phone else 131) if split else self.top
        return self.LEFT - 16 if self.phone else self.LEFT - 24 if split else 480, tall - 12, tall

    def spots(self, p):
        size = 25 if self.s.casual else 20
        return [] if self.phone else [("bars", self.w - 26 - size * 1.6, self.h - size - 3, size)]

    def still(self, p):
        s, w, k, top, st = self.s, self.w, self.k, self.top, self.s.st
        im = Image.new("RGB", self.size, s.paper)
        pen, m = Pen(im, k), 30
        split = s.casual or self.phone      # the plane has the left side for itself, from top to bottom
        wide_, high, tall = self._art()
        art = plane(p, self.web, wide_ * k, high * k)
        pw = art.width / k if art else 120
        x, y = ((self.LEFT - pw) / 2 if split else m - 10), (tall - art.height / k if art else 0) / 2 + 4
        if s.casual:
            pen.paste(background(p, s, w, self.h if self.phone else top + 143, k, self.S, free(p, art, k, x, y, 8, self.LEFT - 8, 9)), 0, 0)
        if art:
            depth.under(im, art, x * k, y * k, 7 * k, 6 * k, .26 if s.casual else s.shade * 1.2)
            pen.paste(art, x, y)
        x, room = m + pw + 14, w - 2 * m - pw - (170 if s.dense else 10)
        if split:
            x, room = self.LEFT + 14, w - self.LEFT - (14 if self.phone else m) - 14   # in line with the words on the panel
        tag, big = headline(p)
        tag, big = s.case(tag, True), s.case(big)
        size = pen.fit(big, s.big, 78 if s.casual else 58 if s.dense else 80, room, 30)
        low, words = top < 170, "" if self.phone else weather_words(p, s.look)      # a low lane puts the weather beside the small line
        if s.casual and low:
            size = min(size, (top - 62) / .95)
        big = pen.cut(big, s.big, size, room)
        if s.casual:
            small, ty, on = 19 if self.phone else 25, 30 if self.phone else 42, {"60": (247, 240, 220), "70": (246, 234, 206) if s.night else s.ink, "20": WHITE if s.night else s.ink}.get(st, WHITE)
            by = ty + 6 + size * .95
            if self.phone:
                size, by = pen.fit(big, s.big, 48, room, 24), top - 15
                big = pen.cut(s.case(headline(p)[1]), s.big, size, room)
            if st in ("00", "80", "10", "60"):
                glow(im, k, [(x, ty, tag, s.tag, small, "ls"), (x, by, big, s.big, size, "ls")], 7, mix(s.accent, (0, 0, 40), .7))
            edge = {"stroke": 4, "edge": (44, 24, 80)} if st == "90" else {}
            pen.text(x, ty, tag, s.tag, small, on, room=room, **edge)
            mark = badge(pen, x + min(room - 70, wide(s.tag, tag) * small) + 12, ty - small * .36 - (12 if self.phone else 14), p, s, 24 if self.phone else 28) + 12
            if st == "80":
                chrome(im, k, big, x, by, size, "ls")
            else:
                if st == "90":
                    pen.text(x + 5, by + 5, big, s.big, size, (242, 194, 48), stroke=2, edge=(44, 24, 80))
                pen.text(x, by, big, s.big, size, on)
            if low and words:
                q = min(w - x - m - wide(s.tag, tag) * 25 - 20 - mark, wide("medium", words) * 19 + 24)
                label(pen, w - m - q, 14, words, s, q)
            else:
                label(pen, x, top - 42, words, s, w - x - m)
        else:
            for i, c in enumerate(s.stripes):
                pen.box(x + i * 38, 9 if self.phone else 14, 37, 6, c)
            edge = w - m - (150 if s.dense else 0)
            pen.text(x, 35 if self.phone else 48, tag, "book", 18 if self.phone else 25, s.sub)
            mark = badge(pen, x + wide("book", tag) * (18 if self.phone else 25) + 12, 17 if self.phone else 26, p, s, 23 if self.phone else 28)
            if words:
                q = pen.fit(words, "book", 20, edge - x - 250 - mark, 13)
                pen.text(edge, 48, words, "book", q, s.sub, "rs")
                icon(pen.d, p["weather"]["sky"], (edge - wide("book", words) * q - 34) * k, 40 * k, 24 * k, s.ink, s.lift, max(2, round(2.5 * k)))
            size = min(size, max(28, (top - 70) / .74))   # a low lane has little room under the small line
            if self.phone:
                size = pen.fit(headline(p)[1], s.big, 44, room, 24)
            big = pen.cut(headline(p)[1], s.big, size, room)
            pen.text(x - 2, top - 14 if self.phone else min(top - 18, 54 + size * .98), big, s.big, size, s.ink)
        if p.get("homebound"):
            pen.box(0, 0, 7, self.h, s.accent)
        if self.phone:   # the page writes the rest under this
            r, gap = {"00": (14, 6), "20": (20, 6)}.get(st, (0, 0)) if s.casual else (10, 6)
            panel(pen, p, self.LEFT, top, w - self.LEFT - gap, s, r)
            if s.casual:
                label(pen, 8, self.h - 40, weather_words(p, s.look), s, self.LEFT - 16)
            else:
                pen.text(12, self.h - 14, weather_words(p, s.look), "book", 17, s.sub, room=self.LEFT - 24)
            return im
        if s.casual:
            r, gap = {"00": (14, 10), "20": (22, 12)}.get(st, (0, 0))
            depth.shadow(im, [v * k for v in (self.LEFT, top, w - self.LEFT - gap, 143)], r * k, 2 * k, 5 * k, .25)
            pen.box(self.LEFT, top, w - self.LEFT - gap, 143, s.paper, r)
            panel(pen, p, self.LEFT, top, self.PANEL, s, r)
            pen.box(0, top + 143, w, self.h - top - 143, s.paper)
            if p.get("homebound"):
                pen.box(0, top, 7, self.h - top, s.accent)
            if not r:
                pen.box(self.LEFT, top, w - self.LEFT, 4, s.accent)
        else:
            pen.box(0, top, w, self.h - top, s.paper)
            panel(pen, p, 0, top, 440, s)
            pen.box(0, top, w, 1, mix(s.paper, s.ink, .2))
        if s.tiles:
            for i, c in enumerate(s.tiles):
                pen.box(i * w / 4, top + 143, w / 4 + 1, 74, c)
                depth.bevel(im, [v * k for v in (i * w / 4, top + 143, w / 4, 74)], 0, .3, .16, 1.5 * k)
        if not s.casual:
            self._wells(im)
        # Lanes run from edge to edge, so each is a flat bar: light along its upper edge, shaded along the lower one.
        depth.groove(im, 0, im.width, im.height - 2 * max(1, round(k)), k, .3, 0)
        for i in range(4):
            im.paste(BLACK, (0, im.height - round((5 - i) * k), im.width, im.height), Image.new("L", (im.width, round((5 - i) * k)), 16))
        im.paste(WHITE, (0, 0, im.width, max(1, round(1.5 * k))), Image.new("L", (im.width, max(1, round(1.5 * k))), round(255 * s.shine * .5)))
        return im

    def _wells(self, im):
        s, w, k, m, y = self.s, self.w, self.k, 30, self.top + 143
        sink = lambda x, top, wide_, tall, r=8, deep=3: depth.sunk(im, [v * k for v in (x, top, wide_, tall)], r * k, k, s.well, s.shade, s.shine, deep)
        for i in range(4):
            x = 14 if i == 0 else i * w / 4 + 6
            sink(x, y + 7, (i + 1) * w / 4 - (14 if i == 3 else 4) - x, 66)
        if s.dense:
            cw = (w - m) / 6
            for i in range(12):
                sink(m + (i % 6) * cw - 8, y + 80 + (i // 6) * 40, cw - 6, 37, 5, 2.2)
            R = min(48, self.top / 2 - 34)
            sink(w - m - 62 - R - 2, self.top / 2 - 4 - R, 2 * R + 4, 2 * R + 4, R + 2, 4)

    def top_live(self, p):
        return (gaze(p), round(p["distance"])) if self.s.dense else None

    def live(self, im, p):
        s, w, look, m = self.s, self.w, self.s.look, 30
        pen, st, top = Pen(im, self.k), s.st, self.top
        up = s.casual and st in ("70", "80", "10")
        for i, (a, b, c, code, mine) in enumerate(ends(p, look)):
            anchor, x = ("rs", w - m) if i else ("ls", self.ends)
            room = min(280, (w - m - self.ends) / 2 - 12)
            pen.text(x, top + 40, a.upper() if up else a, "medium", 19, s.sub, anchor, room)
            px = pen.text(x, top + 84, b, s.num, 37 if s.casual else 42, s.ink, anchor, room)
            pen.mark(x, top + 84, b, mine, s.num, px, s.lift, anchor)
            pen.place(x, top + 116, c, "medium", 22, s.ink, anchor, room, code, mine if mine != b else None, s.lift)
        y, cw = top + 143, w / 4
        for i, (v, name) in enumerate(stats(p, look)):
            x, ink = i * cw + (m if i == 0 else 21), WHITE if s.tiles and st != "20" else s.ink
            number(pen, x, y + 46, v, s.num, 50, cw - 32, ink)
            named(pen, x, y + 67, name.upper() if up else name, "medium", 16, s, ink if ink == WHITE else s.sub, None, s.tiles[i] if ink == WHITE else None)
        y += 74
        if s.dense:
            cw = (w - m) / 6
            for i, (name, v) in enumerate(details(p, look)):
                x, ty = m + (i % 6) * cw, y + 26 + (i // 6) * 40
                pen.text(x, ty, v, s.num, 21, s.ink, room=cw - 10)
                pen.text(x, ty + 15, name, "book", 13.5, s.sub)
            dial(pen, w - m - 62, top / 2 - 2, min(48, top / 2 - 34), p, s)
        pen.text(m, self.h - 6, small_print(p, look), "italic", 15.5, s.sub, room=w - 2 * m - 60)


class PhoneLane(Lane):
    """The upper part of a lane for a phone held upright: the plane on the left, the headline and the panel beside it."""
    LEFT, WIDE, phone = 240, 560, True

    def __init__(self, s, wide_, web, S=2):
        self.s, self.web, self.S, self.k = s, web, S, wide_ / self.WIDE
        self.w, self.top, self.h = self.WIDE, 88, 88 + 143 + (6 if s.st in ("00", "20") or not s.casual else 0)
        self.size = wide_, round(self.h * self.k)


class Card:
    """A poster as a card with rounded corners, lying on the background with a soft shadow around it."""
    ROUND = {"60": 6, "70": 12, "80": 5, "90": 12, "00": 18, "10": 5, "20": 30}

    def __init__(self, s, size, web, S=2):
        self.s, self.size = s, size
        x = max(1, round(size[0] * .021))
        self.edge = x, 2 * x, size[0] - x, size[1] - 2 * x
        self.inner = Poster(s, (size[0] - 2 * x, size[1] - 4 * x), web, S)
        self.k, self.low, self.top_live = self.inner.k, 2 * x + self.inner.low, self.inner.top_live

    def still(self, p):
        s, k, (x, y, right, bottom) = self.s, self.k, self.edge
        im, box = Image.new("RGB", self.size, s.back), (x, y, right - x, bottom - y)
        r = (self.ROUND[s.st] if s.casual else 14) * k
        depth.shadow(im, box, r, 5 * k, 6 * k, .45)
        depth.shadow(im, box, r, k, 1.5 * k, .3)
        im.paste(self.inner.still(p), (x, y), depth.shape(*box[2:], r))
        depth.bevel(im, box, r, .28 if s.casual or s.shine < .5 else .9, .2, 1.3 * k)
        if p.get("homebound"):   # a frame in the accent color
            ImageDraw.Draw(im).rounded_rectangle([x, y, right - 1, bottom - 1], r, outline=s.lift if s.night or not s.casual else mix(s.accent, WHITE, .12), width=max(3, round(4.5 * k)))
        return im

    def spots(self, p):
        x, y = (v / self.k for v in self.edge[:2])
        return [(kind, a + x, b + y, h) for kind, a, b, h in self.inner.spots(p)]

    def live(self, im, p):
        inner = im.crop(self.edge)
        self.inner.live(inner, p)
        im.paste(inner, self.edge[:2])


def alarm(im, plan, bright, words="Emergency 7700"):
    """The finished picture of a flight that reports an emergency, in red. It alternates between bright and dark."""
    s, k, lane = plan.s, plan.k, isinstance(plan, Lane)
    left, top, right, low = getattr(plan, "edge", (0, 0, *im.size))
    red = signs.RED if bright else signs.DARK_RED
    im = im.copy()
    r = ((Card.ROUND[s.st] if s.casual else 14) if not lane else 0) * k
    if bright:
        im.paste(red, (left, top), depth.part(depth.shape(right - left, low - top, r), .34))
    d, pen = ImageDraw.Draw(im), Pen(im, k)
    d.rounded_rectangle([left, top, right - 1, low - 1], r, outline=red, width=max(4, round(9 * k)))
    inner = getattr(plan, "inner", plan)
    x, h = left / k + (plan.LEFT if lane and s.casual else 0), 50 if not lane else 44
    y, w = top / k + inner.top - h - (4 if s.casual else 8), right / k - x
    pen.box(x, y, w, h, red)
    if s.casual and s.st in ("70", "80", "90"):
        for i, c in enumerate(s.stripes):
            pen.box(x, y - 9 + 3 * i, w, 3, c)
    face = s.big if s.casual else "bold"
    words = s.case(words) if s.casual else words
    px = pen.fit(words, face, h * .72, w - 40)
    pen.text(x + w / 2, y + h / 2 + px * .35, words, face, px, WHITE, "ms")
    return im


PHONE = 800     # how wide a phone's lane is drawn


def phone_lane(look, night, web=None):
    return PhoneLane(Style(look, night), PHONE, web)


def phone_words(p, look):
    """The changing numbers of a phone's lane, worded as on the display."""
    return {"ends": ends(p, look), "stats": stats(p, look), "small": small_print(p, look), "best": [n for n in BEST if p.get(n)], "details": details(p, look) if look["mode"] == "dense" else ()}


def phone_theme(look, night):
    """Colors and lettering for what the page writes, so it matches the picture."""
    s = Style(look, night)
    css = lambda c: "#%02x%02x%02x" % tuple(c)
    face = lambda n: [FACES[n][0].split(".")[0], FACES[n][1] or 400]
    white = s.tiles and s.st != "20"
    return {"paper": css(s.paper), "ink": css(s.ink), "sub": css(s.sub), "accent": css(s.lift), "back": css(s.back), "back_ink": css(s.back_ink), "well": css(s.well),
            "tiles": [css(c) for c in s.tiles] if s.tiles else None, "tile_ink": css(WHITE if white else s.ink), "tile_sub": css(WHITE if white else s.sub), "stripes": [css(c) for c in s.stripes],
            "num": face(s.num), "small": face(s.small),
            "art": "%d / %d" % phone_lane(look, night).size, "case": "uppercase" if s.casual and s.st in ("70", "80", "10") else "lowercase" if s.casual and s.st == "60" else "none", "plain": not s.casual}


def layout(look, night, size, web, S=2):
    """The card or lane that suits a space of this size."""
    return (Lane if size[0] > size[1] * 1.4 else Card)(Style(look, night), size, web, S)
