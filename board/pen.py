"""Drawing in design units: one design fits every screen size. Also the lettering of each decade."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parent.parent / "web" / "fonts"
# name: (file, weight for files that hold many weights)
FACES = {"plain": ("b612-400.ttf", None), "strong": ("b612-700.ttf", None),
         "geo": ("jost.ttf", 500), "geo-bold": ("jost.ttf", 700), "geo-black": ("jost.ttf", 900), "slant": ("kanit.ttf", None), "chunky": ("bowlby.ttf", None),
         "light": ("nunito.ttf", 300), "book": ("nunito.ttf", 500), "medium": ("nunito.ttf", 600), "bold": ("nunito.ttf", 750), "heavy": ("nunito.ttf", 900), "italic": ("nunito-i.ttf", 500)}


@lru_cache(maxsize=400)
def load(face, px):
    name, weight = FACES[face]
    f = ImageFont.truetype(str(FONTS / name), px)
    if weight:
        axes = [a.get("default", weight) for a in f.get_variation_axes()]
        if len(axes) == 1:
            axes = [weight]
        else:
            for i, a in enumerate(f.get_variation_axes()):
                if a["maximum"] >= 900:
                    axes[i] = weight
        f.set_variation_by_axes(axes)
    return f


@lru_cache(maxsize=4000)
def wide(face, words):
    """How wide words are at size 100. Other sizes follow from it, so fitting text needs no trial and error."""
    return load(face, 100).getlength(words) / 100


@lru_cache(maxsize=80)
def flag(code, tall):
    """A small national flag with a hairline edge, so that white ones show on white. None when there is no picture."""
    if not code:
        return None
    try:
        with Image.open(FONTS.parent / "flags" / f"{code}.png") as im:
            im = im.convert("RGBA")
    except OSError:
        return None
    k = min(tall / im.height, tall * 1.6 / im.width)
    im = im.resize((max(3, round(im.width * k)), max(3, round(im.height * k))), Image.Resampling.LANCZOS)
    if im.getpixel((im.width - 1, im.height - 1))[3] > 200:   # not the one flag that is no rectangle
        ImageDraw.Draw(im).rectangle([0, 0, im.width - 1, im.height - 1], outline=(110, 116, 128, 255))
    return im


class Pen:
    def __init__(self, im, k):
        self.im, self.k, self.d = im, k, ImageDraw.Draw(im)

    def s(self, box):
        k = self.k
        return [(x * k, y * k) for x, y in box] if box and isinstance(box[0], (tuple, list)) else [v * k for v in box]

    def length(self, words, face, px):
        return wide(face, words) * px

    def fit(self, words, face, px, room, least=9):
        """The largest size up to px at which words fit."""
        return max(least, min(px, room / max(.01, wide(face, words))))

    def cut(self, words, face, px, room):
        if wide(face, words) * px <= room:
            return words
        while words and wide(face, words + "…") * px > room:
            words = words[:-1]
        return words.rstrip() + "…"

    def text(self, x, y, words, face, px, fill, anchor="ls", room=None, stroke=0, edge=None):
        """Writes on a baseline. With room, the words get smaller first and are shortened last."""
        if room:
            px = self.fit(words, face, px, room, px * .55)
            words = self.cut(words, face, px, room + .5)
        self.d.text((round(x * self.k), round(y * self.k)), words, font=load(face, max(6, round(px * self.k))), fill=fill, anchor=anchor,
                    stroke_width=round(stroke * self.k), stroke_fill=edge)
        return px

    def mark(self, x, y, words, code, face, px, color, anchor="ls"):
        """Makes one of the owner's airports stand out in words that were just written: its color, and a line under it."""
        i = words.rfind(code) if code else -1
        if i < 0:
            return
        x += wide(face, words[:i]) * px - (wide(face, words) * px if anchor == "rs" else 0)
        self.text(x, y, code, face, px, color)
        self.box(x, y + px * .13, wide(face, code) * px, max(px * .09, 1.2 / self.k), color)

    def place(self, x, y, words, face, px, fill, anchor, room, code, mine=None, color=None):
        """The name of a place on a baseline, with a flag in front of it on international flights."""
        art = flag(code, max(6, round(px * .78 * self.k)))
        gap = art.width / self.k + px * .4 if art else 0
        size = self.text(x + (gap if anchor == "ls" else 0), y, words, face, px, fill, anchor, room - gap)
        if mine and wide(face, words) * size <= room - gap + .5:
            self.mark(x + (gap if anchor == "ls" else 0), y, words, mine, face, size, color, anchor)
        if art:
            wide_ = min(room - gap, wide(face, words) * size)
            self.paste(art, x if anchor == "ls" else x - wide_ - gap, y - size * .36 - art.height / self.k / 2)

    def line(self, pts, fill, width):
        self.d.line(self.s(pts), fill=fill, width=max(1, round(width * self.k)), joint="curve")

    def box(self, x, y, w, h, fill=None, r=0, outline=None, width=1):
        b = [round(x * self.k), round(y * self.k), round((x + w) * self.k) - 1, round((y + h) * self.k) - 1]
        if b[2] < b[0] or b[3] < b[1]:
            return
        pen = {"fill": fill, "outline": outline, "width": max(1, round(width * self.k))}
        self.d.rounded_rectangle(b, r * self.k, **pen) if r else self.d.rectangle(b, **pen)

    def ring(self, x, y, r, fill=None, outline=None, width=1):
        self.d.ellipse(self.s([x - r, y - r, x + r, y + r]), fill=fill, outline=outline, width=max(1, round(width * self.k)))

    def poly(self, pts, fill):
        self.d.polygon(self.s(pts), fill=fill)

    def paste(self, im, x, y):
        """im is already in screen dots; x, y is in design units."""
        self.im.paste(im, (round(x * self.k), round(y * self.k)), im if im.mode == "RGBA" else None)
