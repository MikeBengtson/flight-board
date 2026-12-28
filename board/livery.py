"""Turns a picture of an aircraft to face right, with the words on it still readable.

The pictures all face left. web/art/lettering.json says where each one has words: the middle of the words, half their
length along the line they are written on, and half their height, all as x and y in the picture's own dots.
"""
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ART = Path(__file__).resolve().parent.parent / "web" / "art"
LETTERED = json.loads((ART / "lettering.json").read_text())


def nose_low(name):
    """How far the nose is drawn below level, as a part of the length. The first words on an aircraft run along its body."""
    if not LETTERED.get(name):
        return .05   # about the middle of all those that were measured
    ex, ey = LETTERED[name][0][2:4]
    return max(-.12, min(.12, -ey / ex))


def turned(im, name):
    """The picture facing right. Those with words were prepared by tools/turn-pictures.py."""
    if name in LETTERED:
        try:
            with Image.open(ART / "right" / f"{name}.webp") as made:
                return made.convert("RGBA")
        except OSError:
            pass
    return patched(im, LETTERED.get(name, ()))


def patched(im, places):
    """Turns each patch of words around as a whole, then mirrors the picture."""
    im = im.convert("RGBA")
    source = im.copy()
    for cx, cy, ex, ey, fx, fy in places:
        # Swaps the start and the end of the words but leaves top and bottom alone, so mirroring the picture puts them right.
        area = ex * fy - ey * fx
        a, b = -(ex * fy + ey * fx) / area, 2 * ex * fx / area
        c, d = -2 * ey * fy / area, (ex * fy + ey * fx) / area
        words = source.transform(im.size, Image.Transform.AFFINE, (a, b, cx + .5 - a * (cx + .5) - b * (cy + .5), c, d, cy + .5 - c * (cx + .5) - d * (cy + .5)), Image.Resampling.BICUBIC)
        mask = Image.new("L", im.size)
        ImageDraw.Draw(mask).polygon([(cx + i * ex + j * fx, cy + i * ey + j * fy) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], fill=255)
        # Soft edges hide the seam, and nothing may spill past the aircraft's outline.
        mask = ImageChops.darker(mask.filter(ImageFilter.GaussianBlur(.7)), ImageChops.darker(words.getchannel("A"), source.getchannel("A")))
        im.paste(words, (0, 0), mask)
        im.putalpha(source.getchannel("A"))
    return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
