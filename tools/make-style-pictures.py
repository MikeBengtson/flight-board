#!/usr/bin/env python3
"""Draws the small style pictures on the admin page's Display tab:  python3 tools/make-style-pictures.py

Run it again after changing how a style looks. The pictures hold invented flights and no company logos.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from board import demo, direct, look, poster, scope  # noqa: E402

poster.LOGOS = Path("/nonexistent")
OUT = ROOT / "web/admin/styles"


def save(name, style, mode="casual", palette="1"):
    wear = look.tidy({"style": style, "mode": mode, "palette": palette})
    if style == "classic":
        rows, size = demo.samples()[:4], (640, 860)
        painter = direct.Painter(size, ROOT / "web", {**wear, "status_panel": "off"})
        im = Image.new("RGB", size, painter.bg)
        for i, p in enumerate(rows):
            im.paste(painter.row(p, 215), (0, i * 215))
        im = im.crop((0, 0, 460, 860))
    else:
        plan = poster.layout(wear, False, (460, 860 if mode != "dense" else 1000), ROOT / "web")
        p = demo.samples()[0]
        im = plan.still(p)
        plan.live(im, p)
        im = im.crop((0, 0, 460, 860))
    im.resize((184, 344), Image.Resampling.LANCZOS).save(OUT / f"{name}.webp", quality=80, method=6)


OUT.mkdir(parents=True, exist_ok=True)
for style, palettes in look.PALETTES.items():
    for i in range(len(palettes)):
        save(f"{style}-{i + 1}", style, palette=str(i + 1))
    if style != "classic":
        for mode in ("elegant", "dense"):
            save(f"{style}-{mode}", style, mode)
for style, palettes in look.PALETTES.items():
    for i in range(len(palettes)):
        wear = look.tidy({"style": style, "palette": str(i + 1), "status_panel": "off"})
        im = direct.Painter((1000, 600), ROOT / "web", wear, view="stats").stats(demo.day(1766768400))
        im.crop((0, 0, 605, 520)).resize((220, 189), Image.Resampling.LANCZOS).save(OUT / f"stats-{style}-{i + 1}.webp", quality=80, method=6)
for era in scope.SKINS:
    for kind in ("radar", "airspace"):
        wear = look.tidy({"radar_style": era, "radar_range": "25", "radar_labels": "brief"})
        view = scope.Live(kind, 1000, 600, wear)
        view.take(demo.radar().report(wear, 6, 0), 0)
        im = view.whole(1)
        im = im.crop((0, 0, 600, 600) if kind == "radar" else (150, 0, 850, 600)).resize((220, 220 if kind == "radar" else 189), Image.Resampling.LANCZOS)
        im.save(OUT / f"{kind}-{era}.webp", quality=80, method=6)
print(sum(f.stat().st_size for f in OUT.glob("*.webp")) // 1024, "KB")
