"""Subtle depth: soft shadows, rounded raised cards, recessed wells and engraved lines. The light always comes from the upper left.

Boxes are (left, top, width, height) in screen dots. Everything here goes into pictures that are drawn once and kept.
"""
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

WHITE, BLACK = (255, 255, 255), (0, 0, 0)


def whole(box):
    x, y, w, h = box
    return round(x), round(y), max(1, round(x + w) - round(x)), max(1, round(y + h) - round(y))


@lru_cache(maxsize=60)
def shape(w, h, r):
    """A box with smoothly rounded corners, as a mask."""
    m = Image.new("L", (w * 3, h * 3))
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 3 - 1, h * 3 - 1], min(r, w / 2, h / 2) * 3, fill=255)
    return m.reduce(3)


def moved(m, dx, dy, empty=0):
    o = Image.new("L", m.size, empty)
    o.paste(m, (dx, dy))
    return o


def soft(m, blur):
    """Blurred. Wide blurs are done on a smaller copy, which looks the same and is much quicker on a small Pi."""
    n = max(1, int(blur / 2))
    if n == 1:
        return m.filter(ImageFilter.GaussianBlur(blur))
    small = m.resize((max(1, m.width // n), max(1, m.height // n)), Image.Resampling.BOX)
    return small.filter(ImageFilter.GaussianBlur(blur / n)).resize(m.size, Image.Resampling.BICUBIC)


def part(m, much):
    return m.point(lambda v: round(v * much))


def shadow(im, box, r, drop, blur, much=.3, color=BLACK):
    """A soft shadow under a box, on whatever is there."""
    x, y, w, h = whole(box)
    pad = int(blur * 2.5) + 1
    m = Image.new("L", (w + 2 * pad, h + 2 * pad))
    m.paste(shape(w, h, r), (pad, pad))
    im.paste(color, (x - pad, y - pad + round(drop)), part(soft(m, blur), much))


def under(im, art, x, y, drop, blur, much=.3, color=BLACK):
    """The soft shadow of a cut-out picture."""
    pad = int(blur * 2.5) + 1
    m = Image.new("L", (art.width + 2 * pad, art.height + 2 * pad))
    m.paste(art.getchannel("A"), (pad, pad))
    im.paste(color, (round(x) - pad, round(y) - pad + round(drop)), part(soft(m, blur), much))


def bevel(im, box, r, light=.5, dark=.2, thick=1):
    """A thin bright edge at the upper left and a thin dark one at the lower right."""
    x, y, w, h = whole(box)
    m, t = shape(w, h, r), max(1, round(thick))
    im.paste(WHITE, (x, y), part(ImageChops.subtract(m, moved(m, t, t)), light))
    im.paste(BLACK, (x, y), part(ImageChops.subtract(m, moved(m, -t, -t)), dark))


def raised(im, box, r, fill, k, much=.22, light=.5, dark=.14):
    """A card that lies on the surface. k is how many dots a design unit has."""
    shadow(im, box, r, 5 * k, 7 * k, much)
    shadow(im, box, r, 1.2 * k, 1.6 * k, much * .8)
    x, y, w, h = whole(box)
    im.paste(fill, (x, y), shape(w, h, r))
    bevel(im, box, r, light, dark, 1.2 * k)


def sunk(im, box, r, k, fill=None, much=.3, light=.6, deep=4):
    """A well let into the surface: shaded along the top and left inside, with a bright lip at the bottom."""
    x, y, w, h = whole(box)
    m = shape(w, h, r)
    lip = max(1, round(1.2 * k))
    lower = Image.new("L", (w + 2 * lip, h + 2 * lip))
    lower.paste(m, (lip, lip))
    im.paste(WHITE, (x - lip, y - lip), part(ImageChops.subtract(moved(lower, lip // 2, lip), lower), light))
    if fill:
        im.paste(fill, (x, y), m)
    pad = int(deep * k * 2) + 2
    outside = Image.new("L", (w + 2 * pad, h + 2 * pad), 255)
    outside.paste(0, (pad, pad), m)
    outside = moved(outside, round(deep * k * .4), round(deep * k * .7), 255)
    inner = soft(outside, max(.6, deep * k * .8)).crop((pad, pad, pad + w, pad + h))
    im.paste(BLACK, (x, y), part(ImageChops.multiply(inner, m), much))


def groove(im, x0, x1, y, k, much=.2, light=.6):
    """An engraved line: dark, with light caught just below it."""
    x, y, w, t = round(x0), round(y), max(1, round(x1 - x0)), max(1, round(k))
    im.paste(BLACK, (x, y), Image.new("L", (w, t), round(255 * much)))
    im.paste(WHITE, (x, y + t), Image.new("L", (w, t), round(255 * light)))
