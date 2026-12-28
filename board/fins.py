"""Small airline marks for lists: the tail fin from the airline's own picture, or its two-letter code where there is none."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import airlines
from .aircraft import is_airline

ART = Path(__file__).resolve().parent.parent / "web" / "art"
BEST = "A21N", "B738", "B38M", "A20N"   # their fins stand clear of the rest of the aircraft


@lru_cache(maxsize=1)
def painted():
    """{airline's code: its picture} for every airline that has one."""
    out = {}
    for path in sorted(ART.glob("*-???.webp"), key=lambda p: (p.name[:4] not in BEST, BEST.index(p.name[:4]) if p.name[:4] in BEST else 0, p.name)):
        out.setdefault(path.stem[-3:], path)
    return out


def line(name, kind):
    """The code of the airline a callsign belongs to, or None for everybody else."""
    if kind not in (None, "commercial") or not is_airline(name) or name[:3] in airlines.PRIVATE_FLEETS:
        return None
    return name[:3] if kind or name[:3] in airlines.AIRLINES or name[:3] in painted() else None


@lru_cache(maxsize=200)
def fin(code, h, rim=None):
    """The airline's tail fin, h high, or None without a picture. rim: a thin edge in this color, so a dark fin shows on a dark list."""
    path = painted().get(code)
    if not path:
        return None
    with Image.open(path) as im:
        im = im.convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    w, tall = im.size
    top = im.getchannel("A").point(lambda a: 255 if a > 90 else 0).crop((round(w * .6), 0, w, round(tall * .2))).getbbox()   # the fin is what stands highest
    right = round(w * .6) + top[2] + round(w * .006)
    im = im.crop((right - round(w * .17), 0, right, round(tall * .415)))
    tall = max(4, h - 2)
    im = im.resize((max(1, round(im.width * tall / im.height)), tall), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (im.width + 2, h))
    if rim:
        edge = Image.new("L", out.size)
        edge.paste(im.getchannel("A"), (1, 1))
        out.paste((*rim, 255), (0, 0), edge.filter(ImageFilter.MaxFilter(3)))
    out.alpha_composite(im, (1, 1))
    return out


def mark(code, h, ink, back, load):
    """The fin, or the code on a small plate. load: gives a font for a name and a size."""
    art = fin(code, h, None if sum(back) > 420 else tuple(round(b + (i - b) * .55) for i, b in zip((235, 238, 245), back)))
    if art:
        return art
    k, words = 4, airlines.lookup(code)[1] or code
    w, soft = round(h * 1.02), lambda t: tuple(round(b + (i - b) * t) for i, b in zip(ink, back))
    im = Image.new("RGBA", (w * k, h * k))
    d = ImageDraw.Draw(im)
    top = h * k * .16
    d.rounded_rectangle([k, top, w * k - k, h * k - top], h * k * .14, fill=(*soft(.16), 255), outline=(*soft(.5), 255), width=max(1, round(h * k * .04)))
    px = h * k * (.46 if len(words) < 3 else .36)
    d.text((w * k / 2, h * k * .5), words, font=load("strong", round(px)), fill=(*soft(.95), 255), anchor="mm")
    return im.reduce(k)
