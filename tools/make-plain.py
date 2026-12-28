#!/usr/bin/env python3
"""Paints the airline off a few aircraft pictures, for families that had no plain one:  python3 tools/make-plain.py

The results are the base pictures of the 747, 757, A330 and A340, shown when an airline's own paint is missing.
All places are x and y in the source picture's own dots. Look at the results up close after a change.
"""
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ART = Path(__file__).resolve().parent.parent / "web/art"
WHITE, SHADE, UNDER = (250, 250, 253), (222, 223, 232), (178, 181, 197)
# words: left, right, upper edge at both, lower edge at both. Filled from the colors just above and below.
# areas: a shape inside its black outline, and the colors at its left and right.
JOBS = {
    "B744": {"from": "B744-DLH", "words": [(110, 182, 93, 93, 111, 111), (83, 102, 95, 95, 114, 114)], "areas": [
        ([(351, 3), (370, 3), (354, 83), (356, 87), (333, 91), (330, 98), (326, 91), (318, 87), (302, 87), (308, 80)], WHITE, SHADE),
        ([(331, 101), (340, 104), (355, 102), (345, 109), (324, 119), (329, 110)], UNDER, UNDER),
        ([(16, 74), (24, 74), (22, 86), (14, 86)], (240, 240, 245), (236, 236, 242)), ([(424, 105), (433, 105), (432, 118), (422, 118)], (240, 240, 245), (236, 236, 242))]},
    "A343": {"from": "A343-SWR", "words": [(89, 154, 103, 100, 126, 120)], "areas": [
        ([(352, 3), (369, 3), (353, 79), (311, 75)], WHITE, SHADE),
        ([(425, 98), (432, 98), (425, 116), (414, 116)], WHITE, SHADE), ([(14, 67), (20, 67), (16, 83), (5, 83)], WHITE, SHADE)]},
    "A332": {"from": "A332-AFR", "words": [(100, 208, 99, 94, 114, 109), (66, 81, 114, 114, 133, 133)], "areas": [
        ([(353, 3), (370, 3), (357, 82), (311, 81)], WHITE, SHADE),
        ([(427, 90), (432, 90), (427, 120), (412, 120)], WHITE, SHADE), ([(25, 48), (30, 48), (22, 79), (7, 79)], WHITE, SHADE)]},
    "B752": {"from": "B752-DAL", "words": [(92, 154, 103, 101, 119, 115)], "slate": (0, 131), "areas": [
        ([(353, 3), (368, 3), (353, 87), (312, 85)], WHITE, SHADE),
        ([(431, 89), (436, 89), (430, 118), (424, 122), (418, 121)], WHITE, SHADE), ([(14, 63), (20, 63), (14, 94), (4, 93)], WHITE, SHADE)]},
}


def words(im, x0, x1, top0, top1, low0, low1):
    px = im.load()
    def light(x, y):
        """The body's gray there: the brightest nearby, past any window or door edge, evened out along the body."""
        each = [max(min(px[q, y][:3]) for q in range(c - 5, c + 6)) for c in range(x - 12, x + 13)]
        v = sum(each) / len(each)
        return v, v, min(255, v + 2)

    fills = {}
    for x in range(x0, x1 + 1):
        t = (x - x0) / (x1 - x0)
        top, low = round(top0 + (top1 - top0) * t), round(low0 + (low1 - low0) * t)
        a, b = light(x, top), light(x, low)
        for y in range(top, low + 1):
            u = (y - top) / (low - top)
            fills[x, y] = tuple(round(p + (q - p) * u) for p, q in zip(a, b))
    for (x, y), c in fills.items():
        px[x, y] = (*c, px[x, y][3])


def area(im, shape, left, right):
    k = 4
    m = Image.new("L", (im.width * k, im.height * k))
    ImageDraw.Draw(m).polygon([((x + .5) * k, (y + .5) * k) for x, y in shape], fill=255)
    m = ImageChops.multiply(m.reduce(k), im.getchannel("A"))
    fill, d = Image.new("RGBA", im.size), None
    d = ImageDraw.Draw(fill)
    for y in range(im.height):   # from the front edge to the back edge of every line, so the light follows the fin
        xs = [x for x in range(im.width) if m.getpixel((x, y))]
        for x in xs:
            u = (x - xs[0]) / max(1, xs[-1] - xs[0])
            d.point((x, y), (*(round(p + (q - p) * u) for p, q in zip(left, right)), 255))
    im.paste(fill.convert("RGB"), (0, 0), m)
    x0, y0, x1, y1 = m.point(lambda v: 255 if v else 0).getbbox()
    px = im.load()
    for y in range(max(0, y0 - 4), min(im.height, y1 + 4)):   # traces of the old color along the outline
        for x in range(max(0, x0 - 4), min(im.width, x1 + 4)):
            r, g, b, a = px[x, y]
            if max(r, g, b) - min(r, g, b) > 22:
                px[x, y] = (min(r, g, b),) * 3 + (a,)


def slate(im, x0, y0):
    """Navy bellies and engines become the gray of the other plain pictures. The cockpit glass above y0 stays."""
    px = im.load()
    for y in range(y0, im.height):
        for x in range(x0, im.width):
            r, g, b, a = px[x, y]
            if b - r > 6 and b > 20:
                much = min(1, (b - r - 6) / 20, (b - 20) / 25)
                v = (r + 2 * g + b) / 4
                px[x, y] = (*(round(p + (q - p) * much) for p, q in zip((r, g, b), (38 + v, 46 + v, 60 + v))), a)


index = json.loads((ART / "index.json").read_text())
for name, job in JOBS.items():
    im = Image.open(ART / f"{job['from']}.webp").convert("RGBA")
    for w in job["words"]:
        words(im, *w)
    for a in job["areas"]:
        area(im, *a)
    if "slate" in job:
        slate(im, *job["slate"])
    im.save(ART / f"{name}.webp", quality=92, method=6)
    index["type"][name] = f"{name}.webp"
(ART / "index.json").write_text(json.dumps(index, indent=1 if "\n" in (ART / "index.json").read_text() else None, sort_keys=False))
