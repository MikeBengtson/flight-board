"""Convert the flight-board aircraft pack (MIT) into this board's art folder.

Usage: python3 -I tools/import_art.py <pack folder> <output folder>    (needs Pillow; not needed on the Pi)

Each source picture has the model name baked in at a small size. This cuts that bar off so the
board can print the name itself, large enough to read across a room.
"""
import json
import sys
from pathlib import Path

from PIL import Image


def strip_label(pic):
    solid = pic.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    box = solid.getbbox()
    if not box:
        return pic
    bottom = box[3] - 1
    span = solid.crop((0, bottom - 12, pic.width, bottom - 6)).getbbox()
    if not span or bottom < 30:
        return pic
    left, right, top = span[0], span[2], bottom - 6
    while top > 0 and solid.crop((left + 10, top - 1, right - 10, top)).getextrema()[0] == 255:
        top -= 1
    if not 12 <= bottom - top <= 45:
        return pic
    out = pic.copy()
    out.paste((0, 0, 0, 0), (max(0, left - 5), max(0, top - 4), min(pic.width, right + 5), pic.height))
    keep = out.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    return out.crop(keep or (0, 0, *out.size))


def main(src, dst):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    m = json.loads((src / "manifest.json").read_text())
    names, models = {}, {}
    for a in m["assets"]:
        name = Path(a["path"]).stem + ".webp"
        with Image.open(src / a["path"]) as im:
            strip_label(im.convert("RGBA")).save(dst / name, quality=90, method=6)
        names[a["path"]] = name
        models.setdefault(a["type"], a["model"])
    index = {
        "registration": {k: {"type": v["type"], "file": names[v["path"]]} for k, v in m["registration_overrides"].items()},
        "airline": {k.rsplit("|", 1)[0]: names[v] for k, v in m["airline_by_type_and_brand"].items()},
        "type": {k: names[v] for k, v in m["type_default"].items()},
        "model": models,
    }
    (dst / "index.json").write_text(json.dumps(index, indent=1, sort_keys=True))
    print(len(names), "pictures")


if __name__ == "__main__":
    main(*sys.argv[1:3])
