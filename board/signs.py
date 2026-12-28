"""The small signs that come straight from the radio: how strong a signal is, and the moment a transmission comes in.

Every view and every style has the same gauge, five bars as on a phone, in its own colors. It lights up with each transmission.
Signs are made once for each size and kept, so a flash only puts a small picture on the screen.
"""
import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

FADES = 0, .14, .27, .4, .52, .6    # how much of an aircraft is gone, for each step of being quiet
BRIGHT_S = .16         # how long the gauge stays lit for one transmission
RED, DARK_RED = (232, 38, 32), (128, 12, 16)
WHITE = (255, 255, 255)
S = 4
KINDS = "bars", "lamp", "alarm", "rabbit", "turtle"
SCOPE = {"1960s": (170, 255, 170), "1970s": (255, 200, 100), "1980s": (255, 92, 200), "1990s": (255, 236, 90), "2000s": (120, 255, 130), "2010s": (120, 210, 255), "2020s": (170, 190, 255)}
WIDE = 1.6    # how wide the gauge is for its height


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class Ink:
    """Draws in shares of the sign's height, four times as large."""

    def __init__(self, w, h):
        self.h = h * S
        self.im = Image.new("RGBA", (max(1, round(w * S)), h * S))
        self.d = ImageDraw.Draw(self.im)

    def p(self, pts):
        return [(x * self.h, y * self.h) for x, y in pts]

    def line(self, pts, c, w):
        w *= self.h
        pts = self.p(pts)
        self.d.line(pts, fill=c, width=max(1, round(w)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=c)

    def dot(self, x, y, r, c, edge=None, w=.05):
        x, y, r = x * self.h, y * self.h, r * self.h
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=c, outline=edge, width=max(1, round(w * self.h)) if edge else 0)

    def poly(self, pts, c, edge=None, w=.05):
        self.d.polygon(self.p(pts), fill=c)
        if edge:
            self.line([*pts, pts[0]], edge, w)

    def arc(self, x, y, r, a, b, c, w):
        n = 14
        self.line([(x + r * math.cos(math.radians(a + (b - a) * i / n)), y + r * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)], c, w)

    def done(self):
        return self.im.reduce(S)


def readable(c, back, least=3.0):
    """c, moved toward black or white until it stands out from what is behind it."""
    def light(v):
        r, g, b = ((x / 255 / 12.92) if x <= 10 else ((x / 255 + .055) / 1.055) ** 2.4 for x in v)
        return .2126 * r + .7152 * g + .0722 * b + .05
    far, out = (0, 0, 0) if light(back) > .23 else WHITE, c
    for i in range(1, 11):
        if max(light(out), light(back)) / min(light(out), light(back)) >= least:
            break
        out = mix(c, far, i / 10)
    return out


@lru_cache(maxsize=200)
def bars(level, h):
    """The shape of the gauge, h high: (what is lit, what is not), as masks."""
    out = []
    for some in (range(level), range(level, 5)):
        im = Image.new("L", (round(h * WIDE) * S, h * S))
        d = ImageDraw.Draw(im)
        for i in some:
            x, tall = .12 + i * .285, .22 + i * .145
            d.rounded_rectangle([v * h * S for v in (x, .93 - tall, x + .215, .93)], .065 * h * S, fill=255)
        out.append(im.reduce(S))
    return tuple(out)


@lru_cache(maxsize=600)
def gauge(level, beat, h, color, back, over=False):
    """The gauge in one color. beat: a transmission has just come in, and it lights up. back: what is behind it.
    over: it goes on top of the same gauge at rest, so only what is lit is needed."""
    lit, empty = bars(level, h)
    color = readable(color, back)
    dark = sum(back) < 380
    im = Image.new("RGBA", lit.size)
    if not over:
        im.paste((*mix(WHITE if dark else (0, 0, 0), back, .8), 255), (0, 0), empty)
    if beat:
        glow = lit.filter(ImageFilter.GaussianBlur(h * .075)).point(lambda v: min(255, round(v * 1.1)))
        light = Image.new("RGBA", lit.size, (*color, 0))
        light.putalpha(glow)
        im = Image.alpha_composite(light, im)
    top = Image.new("RGBA", lit.size, (*(mix(color, WHITE, .45 if dark else 0) if beat else mix(color, back, .3)), 0))
    top.putalpha(lit)
    return Image.alpha_composite(im, top)


@lru_cache(maxsize=60)
def alarm(era, h):
    """A red mark around an aircraft in an emergency."""
    q, w = Ink(h, h), 2.6 / 40
    if era == "1960s":   # drawn on the glass with a grease pencil
        q.arc(.5, .5, .42, 20, 390, RED, w * 1.3)
        q.arc(.51, .49, .37, 200, 520, RED, w * .8)
    elif era in ("1980s", "2010s"):
        q.line([(.5, .06), (.94, .5), (.5, .94), (.06, .5), (.5, .06)], RED, w * 1.2)
    elif era in ("1970s", "1990s"):
        q.d.rectangle([v * q.h for v in (.08, .08, .92, .92)], outline=RED, width=round(w * 1.4 * q.h))
    else:
        q.dot(.5, .5, .44, (*RED, 50), RED, w * 1.3)
    if era in ("1960s", "1980s", "2020s"):
        q.im = Image.alpha_composite(q.im.filter(ImageFilter.GaussianBlur(.05 * q.h)), q.im)
    return q.done()


def rest(d, x, y, level, h, color, back):
    """The gauge at rest, on a picture that is being drawn. x, y: its upper left corner."""
    lit, empty = bars(level, h)
    d.bitmap((x, y), empty, fill=mix(WHITE if sum(back) < 380 else (0, 0, 0), back, .8))
    d.bitmap((x, y), lit, fill=mix(readable(color, back), back, .3))


# ---- the same signs for a web page
def named(kind, look, night, level=0, beat=False, h=48, color=WHITE, back=(0, 0, 0)):
    """The address of a sign for the page that shows it. color and back: only for a lamp, the lit gauge on a scope."""
    more = "&color=%02x%02x%02x&back=%02x%02x%02x" % (*color, *back) if kind == "lamp" else ""
    return f"sign.png?v=2&kind={kind}&style={look['style']}&mode={look['mode']}&palette={look['palette']}&night={int(night)}&level={level or 0}&beat={int(beat)}&h={h}{more}"


def png(ask):
    """A sign as a PNG, or None if there is no such thing."""
    from . import look as looks
    from .poster import Style
    try:
        kind, h, level = ask["kind"], int(ask.get("h", 48)), int(ask.get("level", 0))
        look = {**looks.DEFAULTS, **{k: ask[k] for k in ("style", "mode", "palette") if k in ask}}
        if kind not in KINDS or not 8 <= h <= 200 or not 0 <= level <= 5 or looks.tidy(look) != look:
            return None
        color, back = (bytes.fromhex(ask.get(k, "000000")) for k in ("color", "back"))
        if len(color) != 3 or len(back) != 3:
            return None
    except (KeyError, ValueError):
        return None
    beat, night = ask.get("beat") == "1", ask.get("night") == "1"
    if kind in ("rabbit", "turtle"):
        im = animal(kind, h, WHITE)
    elif kind == "alarm":
        im = alarm(look["style"] if look["style"] in SCOPE else "1960s", h)
    elif kind == "lamp":
        im = gauge(level, True, h, tuple(color), tuple(back), True)
    else:
        im = drawn(None if look["style"] == "classic" else Style(look, night), level, beat, h)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def drawn(s, level, beat, h):
    """The gauge for the flight list. s: the poster's style, or None for Classic."""
    return gauge(level, beat, h, *(((255, 211, 77), (40, 80, 130)) if s is None else (s.lift, s.paper)))


@lru_cache(maxsize=80)
def animal(which, h, color):
    """A running rabbit for the fastest flight, or a turtle for the slowest, facing left like the planes."""
    q = Ink(h * 1.45, h)
    oval = lambda x, y, rx, ry, turn=0: q.poly([(x + rx * math.cos(a) * math.cos(turn) - ry * math.sin(a) * math.sin(turn), y + rx * math.cos(a) * math.sin(turn) + ry * math.sin(a) * math.cos(turn))
                                                for a in (math.tau * i / 28 for i in range(28))], color)
    if which == "rabbit":
        oval(.82, .56, .37, .23, -.12)
        oval(1.06, .56, .25, .27)
        oval(.36, .44, .19, .15, .15)
        oval(.58, .18, .25, .066, -.5)
        oval(.68, .27, .23, .06, -.25)
        oval(1.34, .4, .085, .085)
        q.line([(.58, .66), (.26, .84), (.12, .82)], color, .1)
        q.line([(1.1, .76), (1.3, .92), (1.4, .9)], color, .12)
    else:
        q.d.pieslice([v * q.h for v in (.4, .14, 1.26, 1.2)], 180, 360, fill=color)
        q.d.rectangle([v * q.h for v in (.36, .68, 1.3, .76)], fill=color)
        oval(.2, .54, .165, .135)
        q.line([(.25, .6), (.46, .72)], color, .12)
        q.line([(.56, .74), (.5, .92)], color, .15)
        q.line([(1.1, .74), (1.16, .92)], color, .15)
    return q.done()
