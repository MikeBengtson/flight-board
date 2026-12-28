"""The land under each sky: mountains, a coast, a city or a desert, drawn seven ways. Everything is drawn from code, with no stored pictures."""
import colorsys
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import landmarks
from .sky import Sky, mix, rgb

WHITE, DARK = (255, 255, 255), (16, 18, 38)
# How a second or third palette moves the first one's colors: degrees around the color wheel, strength of color.
SHIFTS = {"classic": [(0, 1), (-62, .8), (62, .85)], "60": [(0, 1), (24, .9), (128, .72)], "80": [(0, 1), (-58, 1), (48, .95)], "90": [(0, 1), (74, .9), (-120, .95)],
          "00": [(0, 1), (-78, .85), (58, .8)], "10": [(0, 1), (36, 1), (178, .95)], "20": [(0, 1), (88, .9), (-88, .8)]}


def shifted(c, by):
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c))
    return tuple(round(x * 255) for x in colorsys.hsv_to_rgb((h + by[0] / 360) % 1, min(1, s * by[1]), v))


def recolor(im, by):
    if by == (0, 1):
        return im
    h, s, v = im.convert("HSV").split()
    out = Image.merge("HSV", (h.point(lambda x: round(x + by[0] * 256 / 360) % 256), s.point(lambda x: min(255, round(x * by[1]))), v)).convert("RGB")
    warm = ImageChops.multiply(h.point(lambda x: 255 if 20 <= x <= 40 else 0), v.point(lambda x: 255 if x > 225 else 0))   # sunlight and lightning stay yellow
    out.paste(im, (0, 0), warm)
    return out


def _pal(**k):
    return {n: (rgb(v[0]), [rgb(x) for x in v[1:4]], rgb(v[4]), [rgb(x) for x in v[5:8]]) for n, v in ((n, v.split()) for n, v in k.items())}


# The 1970s palettes are chosen by hand: sky, three bands, sun, land from back to front.
SEVENTIES = [
    _pal(mount="f6c878 e99646 d66234 a83834 fae2a0 785c6e 52465c 303446", city="f0be96 e2845c c45254 783456 fcdc96 965462 623854 34243c",
         beach="96ccc4 f4ce78 ee984c d6583e fce8aa 388c92 246874 e8c88c", desert="fad68c f0a650 dc703c aa4236 fcecb4 c4684a 98463c 602e32"),
    _pal(mount="e9dca0 c9b458 97a044 5f7a3a f6ebbd 7d8a5a 55663f 34442f", beach="b9cfa6 e3c765 c79a3a 8a6a2c f7edc0 5b8f7c 3f6b60 e2cf94",
         city="e6d39a d2a53e a8742f 6a4a2a f7e9b6 8b8a4c 5f6638 353c28", desert="efe0a4 d9b54a b98534 7a5a2c f9efc6 a9904e 7a6b3a 4a4428"),
    _pal(mount="bfe0dc 7cc0bd 3f94a0 21607a fbeecb 5a8fa0 3a6a80 1f3f55", beach="c9e6dc f3b79a ec8570 d4574f fdf0cf 3c9aa0 24707e efd9a8",
         city="f6d3bd f0a288 dc6c62 8d3f5c fdeccb 6f86a0 48607e 263a55", desert="d5e9e0 f5c49c ee946e d0604c fdf1d0 c98a74 96606a 553a55"),
    _pal(mount="ffd9c7 ffa3b1 f26ca7 a24bb5 ffe98a 6b5fc7 4a3f9c 2b2467", beach="bdf0ec ffc2a1 ff8fa3 f0559b fff09a 1fb5b8 13808f ffdcb8",
         city="f8c8e4 ee82c3 b559c9 5b3fae ffe07a 8a56c0 55369a 281a5c", desert="ffe2b8 ffb07e ff7a86 c84a9d fff2a0 e0709a 98489a 4b2a72")]
C60 = {"mount": "2a7f86 f2b632 e4572e f7f0dc 174a5c 8fb8a8", "beach": "2a8fa0 f2b632 e4572e f7f0dc 14505e 6db5ae",
       "city": "e4572e f2b632 1d3f58 f7f0dc 2a7f86 f3a07a", "desert": "cf6a2c f6c445 7a2e3a f7f0dc 2a7f86 dd8a4a"}
C80 = {"mount": "2b1a78 b23ac7 ff7ab8 35e0e6", "beach": "1a6fb8 ff6fb0 ffc07a 22e6d4", "city": "1c1464 8a2fd0 ff5f9e ffe14d", "desert": "5a1a7a f0467c ffb14a 4df0c8"}
K = {"90": {"mount": "1e9e9a 6a3fa0 f2c230 e8588c", "beach": "22a8b8 7a48b0 ffb52e f0567c", "city": "6a3fa0 1e9e9a e8588c ffc83a", "desert": "e8743a 7a3f8f 24a39a ffd04a"},
     "00": {"mount": "1c74c8 7fd0f7 6fbf3a 2f8a2a", "beach": "0a8fd0 8fe3f5 f7dc9a 27b7c0", "city": "2a62b8 a8d4f5 7a93b0 3d5878", "desert": "2f8fd6 bfe6f7 f0a63c d0702a"},
     "10": {"mount": "2ec4a6 34495e 5d7a92 ffffff", "beach": "3498db 1f78b4 f7dc8c f39c12", "city": "e74c3c 34495e 5b2c4a ffd35c", "desert": "f39c12 c0392b 8e2f22 ffe9b8"},
     "20": {"mount": "b8a4ff 5b6cff ff9fb2 17204a", "beach": "7fd8ff ffb199 ff7eb6 143a5c", "city": "ff9a8b a16bff 5a5cff 1d1440", "desert": "ffc48a ff7a7a c06bff 3a1838"}}


def gradient(w, h, stops):
    im = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        im.putpixel((0, y), mix(stops[i], stops[i + 1], t - i))
    return im.resize((w, h))


def curve(a, m, b, n=10):
    return [((1 - u) ** 2 * a[0] + 2 * u * (1 - u) * m[0] + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * u * (1 - u) * m[1] + u * u * b[1]) for u in [i / n for i in range(n + 1)]]


def palm(d, x, y, tall, lean, leaf, thick, color):
    trunk = [(x + lean * (i / 12) ** 2 * tall, y - i / 12 * tall) for i in range(13)]
    d.line(trunk, fill=color, width=max(1, round(thick)), joint="curve")
    tx, ty = trunk[-1]
    for deg in (-168, -130, -92, -50, -14, 18, 168):
        a = math.radians(deg)
        top = curve((tx, ty), (tx + leaf * .55 * math.cos(a), ty + leaf * .6 * math.sin(a) - leaf * .12), (tx + leaf * math.cos(a), ty + leaf * .5 * math.sin(a) + leaf * .4))
        d.polygon(top + [(px, py + math.sin(i / 10 * math.pi) * thick * 1.3) for i, (px, py) in enumerate(top)][::-1], fill=color)


def scene60(im, kind, sky, rnd, z, stand=None):
    W, H = im.size
    c = [rgb(x) for x in C60[kind].split()]
    if sky.night:
        c = [mix(c[0], DARK, .75), mix(c[1], DARK, .1), mix(c[2], DARK, .45), c[3], mix(c[4], DARK, .5), mix(c[5], DARK, .55)]
    c[0] = sky.tone(c[0])
    im.paste(c[0], (0, 0, W, H))
    d = ImageDraw.Draw(im, "RGBA")
    d.polygon([(0, 0), (W * .62, 0), (W * .18, H), (0, H)], fill=c[5] + (150,))
    d.polygon([(W, H * .28), (W, H), (W * .32, H)], fill=c[1] + (110,))
    n = max(1, round(W / H / 1.05))
    sky.back(im)
    if stand:
        stand.ground(im)
    if kind == "mount":
        for i in range(n):
            for x, bw, t, col in ((.1, .5, .42, c[4]), (.42, .56, .5, c[2]), (.78, .5, .4, c[4]), (.98, .5, .3, c[2])):
                x, bw = (x + i) / n, bw / n
                p = (W * x, H - H * t)
                d.polygon([(W * (x - bw / 2), H), p, (W * (x + bw / 2), H)], fill=col + (215,))
                d.polygon([p, (W * (x + bw / 2), H), (W * (x + .03 / n), H)], fill=(20, 30, 46, 60))
                d.polygon([p, (W * (x - bw * .11), H - H * t * .78), (W * x, H - H * t * .84), (W * (x + bw * .11), H - H * t * .78)], fill=c[3] + (255,))
    elif kind == "beach":
        for k, (y, col) in enumerate(((.68, c[4]), (.78, mix(c[4], c[0], .45)), (.89, c[1]))):
            d.polygon([(0, H)] + [(W * i / 40, H * y + math.sin(i * .75 + k * 1.7) * H * .014) for i in range(41)] + [(W, H)], fill=col + (235,))
        for x, t, col in ((.2, .34, c[2]), (.36, .22, c[3]), (.86, .26, c[3])) if n < 2 else ((.12, .2, c[3]), (.3, .2, c[2]), (.5, .3, c[2])):
            b, X, T = H * .8, W * x, H * t
            if stand and stand.near(X, T):
                continue
            d.polygon([(X, b - T), (X, b), (X + T * .42, b)], fill=col + (255,))
            d.polygon([(X - 6 * z, b - T * .85), (X - 6 * z, b), (X - T * .26, b)], fill=c[5] + (255,))
            d.polygon([(X - T * .32, b + 8 * z), (X + T * .46, b + 8 * z), (X + T * .3, b + H * .035), (X - T * .2, b + H * .035)], fill=c[2] + (255,))
    elif kind == "city":
        x = 0
        while x < W:
            bw, t, col = rnd.uniform(.07, .14) * W / n, rnd.uniform(.2, .46) * H, rnd.choice((c[2], c[4], c[1], c[3]))
            if stand:
                t, col = stand.low(x, x + bw, t), c[4] if col == c[3] else col
            d.rectangle([x, H - t, x + bw, H], fill=col + (225,))
            y = H - t + 16 * z
            while y < H - 10 * z:
                xx = x + 10 * z
                while xx < x + bw - 14 * z:
                    d.rectangle([xx, y, xx + 9 * z, y + 13 * z], fill=(c[0] if col == c[3] else c[3]) + (235 if sky.night else 150,))
                    xx += 20 * z
                y += 26 * z
            x += bw * .86
    else:
        d.polygon([(0, H * .82), (W * .3, H * .7), (W * .7, H * .8), (W, H * .68), (W, H), (0, H)], fill=c[2] + (235,))
        d.polygon([(0, H * .92), (W * .5, H * .82), (W, H * .93), (W, H), (0, H)], fill=c[4 if sky.night else 2] + (255,))
        cactus, Q = mix(c[4], (120, 190, 170), .35) if sky.night else c[4], min(W, H)
        for x, t in () if stand else ((.16, .4), (.84, .32)):
            for dx, tt in ((0, 1), (-.055, .55), (.055, .68)):
                X, k = W * x + Q * dx, Q * .02
                d.ellipse([X - k, H - H * t * tt - H * .04 - (k * 3 if dx else 0), X + k, H - H * .05 - (H * .09 if dx else 0)], fill=cactus + (255,))


def scene70(im, kind, sky, rnd, z, pal, stand=None):
    W, H = im.size
    land, sun, u = pal[3], pal[2], H / 100
    if sky.night:
        land, sun = [mix(c, DARK, .5) for c in land], (238, 226, 196)
    im.paste(sky.tone(mix(pal[0], DARK, .86) if sky.night else pal[0]), (0, 0, W, H))
    d = ImageDraw.Draw(im)
    sky.back(im)
    if stand:
        stand.ground(im)
    if kind == "mount":
        for lay, (base, amp, step) in enumerate(((66, 26, 30), (78, 18, 22), (90, 8, 14))):
            pts, x, up = [(0, H)], -10 * u, True
            while x < W + step * u:
                pts.append((x, (base - (amp * rnd.uniform(.6, 1) if up else 0)) * u))
                x, up = x + step * u * rnd.uniform(.7, 1.1), not up
            pts.append((W, H))
            d.polygon(pts, fill=land[lay])
            for a, b, c in zip(pts[1:], pts[2:], pts[3:]) if lay == 0 else ():
                if b[1] < a[1] and b[1] < c[1]:
                    l, q = ((b[0] + (e[0] - b[0]) * .32, b[1] + (e[1] - b[1]) * .32) for e in (a, c))
                    d.polygon([l, b, q, ((b[0] + q[0]) / 2, q[1] - 3 * u), (b[0], q[1] + 2 * u), ((b[0] + l[0]) / 2, l[1] - 3 * u)], fill=(250, 236, 206))
        for _ in range(int(W / (5 * u))):
            x, y, t = rnd.uniform(0, W), rnd.uniform(92, 100) * u, rnd.uniform(9, 15) * u
            for j in range(3):
                w = t * .2 * (1 + j * .35)
                d.polygon([(x - w, y - t * (.62 - .31 * j)), (x, y - t * (1.05 - .3 * j)), (x + w, y - t * (.62 - .31 * j))], fill=(30, 36, 48))
    elif kind == "city":
        for lay, (lo, hi) in enumerate(((24, 46), (14, 32))):
            x = -4 * u
            while x < W:
                bw, tall = rnd.uniform(6, 12) * u, rnd.uniform(lo, hi) * u
                tall = stand.low(x, x + bw, tall + 6 * u) - 6 * u if stand else tall
                top = H - 6 * u - tall
                d.rectangle([x, top, x + bw, H], fill=land[lay])
                if rnd.random() < .35:
                    d.polygon([(x, top), (x + bw / 2, top - 6 * u), (x + bw, top)], fill=land[lay])
                    d.line([(x + bw / 2, top - 13 * u), (x + bw / 2, top)], fill=land[lay], width=max(1, round(.7 * u)))
                for row in range(int((H - 12 * u - top) / (4 * u)) if lay else 0):
                    for col in range(int((bw - 3.4 * u) / (2.6 * u)) + 1):
                        if rnd.random() < .45:
                            wx, wy = x + (1.6 + 2.6 * col) * u, top + (3 + 4 * row) * u
                            d.rectangle([wx, wy, wx + 1.1 * u, wy + 1.8 * u], fill=(248, 200, 110))
                x += bw + rnd.uniform(-.5, 1.5) * u
        d.rectangle([0, H - 7 * u, W, H], fill=land[2])
    elif kind == "beach":
        d.rectangle([0, 68 * u, W, H], fill=land[0])
        for i in range(5):
            y = (71 + i * 3.4) * u
            d.rounded_rectangle([W / 2 - (26 - i * 4) * u, y, W / 2 + (26 - i * 4) * u, y + 1.2 * u], u * .6, fill=sun)
        d.rectangle([0, 80 * u, W, H], fill=land[1])
        d.ellipse([-W * .3, 84 * u, W * 1.1, 130 * u], fill=land[2])
        for x, y, t, lean in ((.13, 97, 44, .22), (.9, 99, 34, -.25)):
            if stand and stand.near(W * x, .42 * t * u):
                continue
            palm(d, W * x, y * u, t * u, lean, .42 * t * u, 2 * u, (44, 58, 54))
    else:
        for x, w, t, c in ((.2, 60, 40, land[0]), (.85, 46, 48, land[0]), (.55, 40, 28, land[1])):
            x, w, t = W * x, w * u, t * u
            d.polygon([(x - w * .65, H), (x - w * .4, H - t * .45), (x - w * .34, H - t), (x + w * .34, H - t), (x + w * .4, H - t * .45), (x + w * .65, H)], fill=c)
        d.ellipse([-W * .2, 84 * u, W * 1.3, 130 * u], fill=land[2])
        for x, t in () if stand else ((W * .14, 26 * u), (W * .88, 20 * u)):
            c, k, y = (58, 62, 48), 2.1 * u, 95 * u
            d.rounded_rectangle([x - k, y - t, x + k, y], k, fill=c)
            for a, up, low in ((-4.5, .8, .5), (2.9, .9, .62)):
                d.rounded_rectangle([x + a * k, y - t * up, x + (a + 1.6) * k, y - t * low + 1.6 * k], k * .8, fill=c)
                d.rounded_rectangle([min(x, x + a * k), y - t * low, max(x, x + (a + 1.6) * k), y - t * low + 1.6 * k], k * .8, fill=c)


def scene80(im, kind, sky, rnd, z, stand=None):
    W, H = im.size
    a, b, c, n = [rgb(x) for x in C80[kind].split()]
    a, b, c = (mix(a, (4, 4, 20), .75), mix(b, (6, 4, 26), .55), mix(c, (20, 8, 40), .45)) if sky.night else (mix(a, WHITE, .25), mix(b, WHITE, .2), mix(c, WHITE, .25))
    a, b, c = [sky.tone(q) for q in (a, b, c)]
    hz, asp, dark = int(H * .74), max(1, W / H / 1.05), (8, 6, 28) if sky.night else (26, 14, 66)
    im.paste(gradient(W, hz, [a, b, c]), (0, 0))
    sky.back(im)
    if stand:
        stand.ground(im)
    d, line = ImageDraw.Draw(im), lambda p, col, w: d.line(p, fill=col, width=max(1, round(w * z)))
    if kind == "mount":
        pts = [(W * i / 8, H * y) for i, y in enumerate((.62, .5, .63, .53, .66, .52, .64, .49, .6))]
        d.polygon([(0, hz)] + pts + [(W, hz)], fill=dark)
        line(pts, n, 5)
        for x, y in pts:
            line([(x, y), (x + rnd.uniform(-60, 60) * z, hz)], mix(n, dark, .55), 2)
    elif kind == "city":
        x = 0
        while x < W:
            bw, t = rnd.uniform(.06, .12) * W / asp, rnd.uniform(.1, .3) * H
            t = stand.low(x, x + bw, t, hz) if stand else t
            d.rectangle([x, hz - t, x + bw, hz], fill=dark, outline=mix(n, dark, .3), width=max(1, round(3 * z)))
            for row in range(int((t - 26 * z) / (24 * z)) + 1):
                for col in range(int((bw - 24 * z) / (18 * z)) + 1):
                    if rnd.random() < .5:
                        wx, wy = x + (12 + 18 * col) * z, hz - t + (14 + 24 * row) * z
                        d.rectangle([wx, wy, wx + 7 * z, wy + 10 * z], fill=rnd.choice((n, c, WHITE)))
            x += bw
    elif kind == "desert":
        for x, bw, t in ((.12, .3, .2), (.86, .34, .25), (.5, .2, .1)):
            p = [(W * (x - bw / 2), hz), (W * (x - bw * .3), hz - H * t), (W * (x + bw * .3), hz - H * t), (W * (x + bw / 2), hz)]
            d.polygon(p, fill=dark)
            line(p, n, 5)
    im.paste(gradient(W, H - hz, [mix(b, dark, .55), dark]), (0, hz))
    for k in range(-14, 15):
        line([(W / 2 + k * W * .045, hz), (W / 2 + k * W * .26, H)], n, 3)
    for k in range(1, 9):
        y = hz + (H - hz) * (k / 8) ** 1.9
        line([(0, y), (W, y)], n, 3)
    line([(0, hz), (W, hz)], WHITE, 5)
    for x, t, lean in (((.13, .62, .1), (.88, .54, -.11)) if W < H * 2 else ((.5, .55, .1),)) if kind == "beach" and not stand else ():
        palm(d, W * x, H * .99, H * t, lean, H * .2, 16 * z, dark)


def layers(kind, W, H, rnd, stand=None):
    """Outlines of the land from back to front, shared by the 1990s and later."""
    out, asp = [], max(1, W / H / 1.05)
    if kind == "mount":
        for l, (b, a, n) in enumerate(((.6, .2, round(4 * asp)), (.74, .16, round(6 * asp)), (.87, .08, round(8 * asp)))):
            out.append((l, [(0, H)] + [(W * i / (n * 2), H * (b - (a * rnd.uniform(.6, 1) if i % 2 else 0))) for i in range(n * 2 + 1)] + [(W, H)]))
    elif kind == "city":
        for l, (lo, hi) in enumerate(((.3, .46), (.2, .34), (.08, .18))):
            x = -.02 * W
            p = [(x, H)]
            while x < W:
                b, t = rnd.uniform(.06, .13) * W / asp, H * (1 - rnd.uniform(lo, hi))
                t = H - stand.low(x, x + b, H - t) if stand else t
                p += [(x, t), (x + b, t)]
                x += b
            out.append((l, p + [(x, H)]))
    elif kind == "beach":
        for l, b in enumerate((.66, .78, .88)):
            out.append((l, [(0, H)] + [(W * i / 50, H * b + math.sin(i * .42 + l * 2) * H * .012 * (l + 1)) for i in range(51)] + [(W, H)]))
    else:
        for x, b, t in ((.16, .4, .44), (.84, .44, .5)):
            out.append((0, [(W * (x - b / 2), H), (W * (x - b * .32), H * (1 - t)), (W * (x + b * .32), H * (1 - t)), (W * (x + b / 2), H)]))
        for l, b in ((1, .76), (2, .87)):
            out.append((l, [(0, H)] + [(W * i / 50, H * b - math.sin(i / 50 * math.pi * 1.4 + l) * H * .04) for i in range(51)] + [(W, H)]))
    return out


def land(im, points, colors):
    """A shape filled from its top to the bottom of the picture with a gradient."""
    W, H = im.size
    m = Image.new("L", (W, H))
    ImageDraw.Draw(m).polygon(points, fill=colors[1])
    y = max(0, int(min(p[1] for p in points)))
    if y < H:
        im.paste(gradient(W, H - y, colors[0]), (0, y), m.crop((0, y, W, H)))


def later(im, st, kind, sky, rnd, z, stand=None):
    W, H = im.size
    c, night = [rgb(x) for x in K[st][kind].split()], sky.night
    dim = lambda q, t=.6: mix(q, (8, 10, 28), t) if night else q
    if st == "90":     # torn paper on speckled card
        bg = sky.tone(dim((232, 150, 84) if kind == "desert" else (86, 178, 186), .8))
        im.paste(bg, (0, 0, W, H))
        d = ImageDraw.Draw(im)
        for _ in range(900):
            x, y, q = rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice((1, 2, 3)) * z
            d.ellipse([x - q, y - q, x + q, y + q], fill=mix(bg, dim(rnd.choice(c), .3), .35))
        sky.back(im)
        if stand:
            stand.ground(im)
        for l, p in layers(kind, W, H, rnd, stand):
            fine, edge = [], p[1:-1]
            for (x1, y1), (x2, y2) in zip(edge, edge[1:]):
                n = max(1, int(math.hypot(x2 - x1, y2 - y1) / (12 * z)))
                fine += [(x1 + (x2 - x1) * i / n + rnd.uniform(-4, 4) * z, y1 + (y2 - y1) * i / n + rnd.uniform(-5, 5) * z) for i in range(n)]
            fine.append(edge[-1])
            d.polygon([(0, H)] + [(x + rnd.uniform(-3, 3) * z, y - rnd.uniform(5, 13) * z) for x, y in fine] + [(W, H)], fill=dim((255, 250, 236), .45))
            d.polygon([(0, H)] + fine + [(W, H)], fill=dim([c[1], c[0], mix(c[1], (20, 10, 50), .45)][l], .45))
        if kind == "beach" and not stand:
            palm(d, W * .12, H * .97, H * .5, .12, H * .19, 16 * z, dim((30, 20, 60), .5))
    elif st == "00":   # glass and bubbles
        top, low = (mix(c[0], (2, 6, 30), .8), mix(c[0], (4, 20, 60), .45)) if night else (c[0], mix(c[1], WHITE, .55))
        im.paste(gradient(W, H, [sky.tone(q) for q in (top, mix(top, low, .5) if night else c[1], low)]), (0, 0))
        sky.back(im)
        cols = [c[0], c[3], c[2]] if kind == "beach" else [c[2], mix(c[2], c[3], .5), c[3]]
        for l, p in layers(kind, W, H, rnd, stand):
            q = dim(cols[l], .55)
            land(im, p, ([mix(q, WHITE, .25 if night else .55), q, mix(q, (0, 0, 0), .25)], 255))
        if kind == "beach" and not stand:
            palm(ImageDraw.Draw(im), W * .1, H * .97, H * .46, .1, H * .19, 16 * z, (6, 26, 30) if night else (24, 80, 50))
        d = ImageDraw.Draw(im, "RGBA")
        for x, y, q in ((.1, .42, 44), (.24, .55, 24), (.9, .62, 52), (.5, .46, 18), (.82, .72, 22), (.06, .7, 26)):
            X, Y, q = W * x, H * y, q * z
            d.ellipse([X - q, Y - q, X + q, Y + q], fill=(255, 255, 255, 38), outline=(255, 255, 255, 170), width=max(1, round(3 * z)))
            d.ellipse([X - q * .62, Y - q * .74, X + q * .1, Y - q * .2], fill=(255, 255, 255, 170))
        d.pieslice([-W * .5, -H * .62, W * 1.5, H * .3], 0, 180, fill=(255, 255, 255, 34))
    elif st == "10":   # flat color
        im.paste(sky.tone(dim(c[0], .72)), (0, 0, W, H))
        sky.back(im)
        if stand:
            stand.ground(im)
        d = ImageDraw.Draw(im)
        cols = [mix(c[1], WHITE, .12), c[1], c[2]] if kind == "beach" else [c[1], c[2], mix(c[1], (0, 0, 0), .25)]
        for l, p in layers(kind, W, H, rnd, stand):
            d.polygon(p, fill=dim(cols[l], .45))
            for a, b, e in zip(p[1:], p[2:], p[3:]) if kind == "mount" and l == 0 else ():
                if b[1] < a[1] and b[1] < e[1]:
                    d.polygon([b, e, (b[0] + (e[0] - b[0]) * .2, H)], fill=dim(mix(cols[0], (0, 0, 0), .14), .45))
                    d.polygon([b, (b[0] + (e[0] - b[0]) * .35, b[1] + (e[1] - b[1]) * .35), (b[0], b[1] + (e[1] - b[1]) * .24),
                               (b[0] + (a[0] - b[0]) * .35, b[1] + (a[1] - b[1]) * .35)], fill=dim(WHITE, .2))
        if kind == "beach" and not stand:
            palm(d, W * .13, H * .97, H * .44, .1, H * .19, 16 * z, dim((38, 70, 83), .4))
    else:              # soft light through haze
        c = [sky.tone(q) for q in c[:3]] + c[3:]
        w, h = W // 8, H // 8
        soft = Image.new("RGB", (w, h), dim(mix(c[0], WHITE, .25), .8))
        d = ImageDraw.Draw(soft)
        for x, y, q, k in ((.15, .1, .5, 0), (.9, .2, .5, 1), (.5, .55, .45, 2), (.05, .75, .4, 1), (.95, .85, .45, 2)):
            X, Y, Q = w * x, h * y, w * q
            d.ellipse([X - Q, Y - Q, X + Q, Y + Q], fill=dim(c[k], .62))
        im.paste(soft.filter(ImageFilter.GaussianBlur(16 * z)).resize((W, H), Image.Resampling.BICUBIC), (0, 0))
        sky.back(im)
        if stand:
            stand.ground(im)
        for l, p in layers(kind, W, H, rnd, stand):
            land(im, p, ([mix(c[1], (6, 6, 24), .45 + .2 * l) if night else mix(c[1], c[3], .3 * l + .05), (6, 8, 24) if night else c[3]], (120, 165, 225)[l]))
        if kind == "beach" and not stand:
            palm(ImageDraw.Draw(im), W * .1, H * .97, H * .42, .08, H * .19, 16 * z, mix(c[3], (0, 0, 0), .3))


def dress(st, kind, sky, pal):
    """The colors a landmark wears in this style: one for each part named in board/drawings.py, then the ground, the edge around it and that edge's width."""
    night, dark = sky.night, lambda q, t: mix(q, (8, 10, 28), t)
    if st == "70":
        land, sun, bands = pal[3], pal[2], pal[1]
        if night:   # lit up from below
            main = mix(sun, bands[0], .25)
            return {"m": main, "s": mix(main, land[2], .42), "a": bands[1], "l": bands[0], "k": dark(land[2], .45), "g": (255, 236, 170), "b": mix(land[1], DARK, .35), "w": (238, 226, 196), "n": (22, 26, 34)}, mix(land[1], DARK, .5), None, 0
        return {"o": mix(sun, bands[2], .62), "m": land[2], "s": mix(land[2], land[0], .45), "a": bands[2], "l": mix(sun, WHITE, .45) if kind in ("city", "mount") else mix(sun, bands[0], .35), "k": sun, "g": mix(sun, bands[0], .5), "b": mix(land[0], pal[0], .3), "w": (250, 236, 206), "n": (44, 58, 54) if kind == "beach" else mix(land[2], (0, 0, 0), .3)}, land[1], None, 0
    if st == "60":
        c = [rgb(x) for x in C60[kind].split()]
        a = {"mount": c[2], "city": c[4], "beach": c[2], "desert": c[2]}[kind]
        part = {"m": c[3], "s": mix(c[5], c[4], .3), "a": a, "l": c[1], "k": mix(c[4], DARK, .35), "g": c[1], "b": mix(c[5], c[0], .35), "w": c[3], "n": mix(c[4], DARK, .45)}
        if night:
            part = {n: q if n == "g" else dark(q, {"m": .1, "w": .1, "l": .1, "b": .6}.get(n, .28)) for n, q in part.items()}
        return part, dark(c[4], .5) if night else mix(c[4], c[0], .25), None if night else c[0], 3   # the edge has the color of the sky, and shows only before a cloud
    if st == "80":
        a, b, c, n = [rgb(x) for x in C80[kind].split()]
        base = (8, 6, 28) if night else (26, 14, 66)
        hot = c if kind != "city" else b if not night else mix(b, WHITE, .2)
        return {"o": mix(b, (255, 130, 60), .6), "m": n, "s": mix(n, base, .45), "a": mix(hot, (255, 90, 190), .25), "l": WHITE, "k": mix(n, base, .3), "g": n, "b": mix(n, base, .66), "w": WHITE, "n": mix(n, base, .3)}, base, base, 3
    c = [rgb(x) for x in K[st][kind].split()]
    if st == "90":
        part, ground = {"m": (255, 250, 236), "s": mix(c[1], WHITE, .35), "a": c[3], "l": c[2], "k": mix(c[1], (20, 10, 50), .6), "g": c[2], "b": mix(c[0], WHITE, .3), "w": (255, 250, 236), "n": mix(c[1], (20, 10, 50), .7)}, mix(c[0], c[1], .35)
        edge = (255, 250, 236)
        if night:
            part = {n: q if n == "g" else dark(q, {"m": .14, "w": .14, "l": .12}.get(n, .3)) for n, q in part.items()}
            ground, edge = dark(ground, .5), dark(edge, .4)
        part["m"] = mix(part["m"], part["l"], .32)
        return part, ground, edge, 5
    if st == "00":
        deep = mix(c[0], (4, 20, 60), .35)
        part = {"m": deep, "s": mix(deep, c[1], .42), "a": mix(c[2], (150, 40, 20), .25) if kind == "desert" else mix(c[3], deep, .15), "l": mix(c[1], WHITE, .5), "k": mix(c[1], WHITE, .75), "g": (255, 246, 200), "b": mix(c[1], c[0], .4), "w": WHITE, "n": mix(deep, (0, 0, 20), .5)}
        if night:
            part = {"m": mix(c[1], WHITE, .25), "s": mix(c[1], deep, .5), "a": mix(c[2], WHITE, .15), "l": WHITE, "k": dark(deep, .5), "g": (255, 240, 170), "b": dark(c[0], .45), "w": WHITE, "n": dark(deep, .6)}
        return part, dark(c[2], .5) if night else mix(c[2], c[0], .3), mix(deep, (0, 0, 0), .5) if night else WHITE, 2
    if st == "10":
        hot = {"mount": (241, 196, 15), "city": c[3], "beach": c[3], "desert": c[0]}[kind]
        part = {"m": mix(WHITE, c[0], .05), "s": mix(c[1], WHITE, .55), "a": mix(hot, c[1], .12) if kind != "city" else mix(c[3], c[0], .4), "l": hot, "k": mix(c[1], (0, 0, 0), .2), "g": hot, "b": mix(c[0], c[1], .35), "w": WHITE, "n": mix(c[1], (0, 0, 0), .35)}
        if night:
            part = {n: q if n == "g" else dark(q, {"m": .14, "w": .14, "l": .14, "b": .5}.get(n, .32)) for n, q in part.items()}
        return part, dark(c[1], .45) if night else mix(c[1], c[2], .4), None if night else c[0], 3
    deep = c[3]
    part = {"m": mix(deep, c[1], .22), "s": mix(deep, c[1], .55), "a": mix(c[2], deep, .3), "l": mix(c[0], WHITE, .4), "k": mix(c[0], WHITE, .7), "g": (255, 240, 205), "b": mix(c[1], c[0], .45), "w": mix(c[0], WHITE, .75), "n": mix(deep, (6, 6, 24), .4)}
    if night:
        part = {"m": mix(c[0], WHITE, .35), "s": mix(c[1], deep, .25), "a": mix(c[2], WHITE, .1), "l": mix(c[0], WHITE, .75), "k": mix(deep, (6, 6, 24), .6), "g": (255, 236, 180), "b": mix(c[1], (6, 6, 24), .62), "w": mix(c[0], WHITE, .8), "n": mix(deep, (6, 6, 24), .7)}
    return part, mix(c[1], (6, 6, 24), .6) if night else mix(c[1], c[3], .22), None, 0


class Stand:
    """The place where a landmark stands. spot is what the plane and the words leave free, in shares of the picture: left, right, top, and the upper edge of the plane."""
    SUNK = .24   # how much of the landmark may be behind the plane

    def __init__(self, name, spot, st, kind, sky, rnd, pal, size):
        (self.shapes, wide, tall), (W, H) = landmarks.shapes(name), size
        left, right, top, plane = spot[0] * W, spot[1] * W, spot[2] * H, spot[3] * H
        self.k = k = min((plane - top) / (1 - self.SUNK) / tall, (right - left) / wide)
        self.st, self.rnd, self.size, self.z = st, random.Random(rnd.random()), size, sky.S / 2
        self.x, self.y = (left + right) / 2, plane + self.SUNK * tall * k
        self.half, self.tall = wide * k / 2, tall * k
        self.part, self.soil, self.edge, self.rim = dress(st, kind, sky, pal)
        self.part.setdefault("o", self.part["l"])
        self.night = sky.night

    def low(self, x1, x2, tall, base=None):
        """The height of a plain building: low enough beside the landmark to leave it in the open."""
        return min(tall, max(0, (base or self.size[1]) - self.y + self.tall * .06)) if x2 > self.x - self.half * 1.06 and x1 < self.x + self.half * 1.06 else tall

    def near(self, x, reach):
        """True for a palm or a boat that would stand in front of the landmark."""
        return abs(x - self.x) < self.half + reach

    def ground(self, im):
        """A gentle rise under the landmark, for where the land itself is lower."""
        W, H = im.size
        pts = [(W * i / 24, self.y + self.tall * .035 * (((W * i / 24 - self.x) / (self.half or 1)) ** 2 - 1)) for i in range(25)]
        pts = [(x, min(H, max(y, self.y - self.tall * .035))) for x, y in pts]
        ImageDraw.Draw(im).polygon([(0, H)] + pts + [(W, H)], fill=self.soil)
        if self.st == "80":
            ImageDraw.Draw(im).line(pts, fill=self.part["s"], width=max(1, round(3 * self.z)))

    def draw(self, im):
        st, k, z, part, r = self.st, self.k, self.z, self.part, self.rnd
        pad = round(14 * z)
        x0, y0 = int(self.x - self.half) - pad, int(self.y - self.tall) - pad
        box = x0, y0, int(self.x + self.half) + pad, min(im.height, int(self.y) + pad)
        soft = st in ("00", "20")
        paper = im.crop(box) if soft else im
        d, dx, dy = ImageDraw.Draw(paper), self.x - (x0 if soft else 0), self.y - (y0 if soft else 0)
        rough = (lambda: r.uniform(-1.3, 1.3) * z) if st == "90" else (lambda: 0)
        put = [(p, [(dx + x * k + rough(), dy - y * k + rough()) for x, y in pts], w * k) for p, pts, w in self.shapes]
        if self.edge and st != "80":   # torn paper, or a rim of light
            for p, pts, w in put:
                if p != "b" and p != "g":
                    q = self.rim * z
                    d.line(pts if w else pts + pts[:2], fill=self.edge, width=max(1, round(w + 2 * q)), joint="curve")
        for p, pts, w in put:
            c = part[p]
            if st == "80":
                if w:
                    d.line(pts, fill=c, width=max(1, round(max(min(w, 4 * z), 1.8 * z))), joint="curve")
                elif p == "g":
                    d.polygon(pts, fill=c)
                else:
                    d.polygon(pts, fill=mix(self.edge, c, {"o": .6, "a": .3, "l": .28, "w": .28, "m": .1, "k": .02, "n": .02}.get(p, .05)))
                    d.line(pts + pts[:2], fill=c, width=max(1, round((3 if p in "malwo" else 2) * z)), joint="curve")
            elif w:
                d.line(pts, fill=c, width=max(1, round(w)), joint="curve")
            else:
                d.polygon(pts, fill=c)
        if soft:   # light from above, and haze or a reflection toward the ground
            before = im.crop(box)
            w, h = paper.size
            ramp = Image.new("L", (1, h))
            for y in range(h):
                t = max(0, min(1, (y - pad) / max(1, h - 2 * pad)))
                ramp.putpixel((0, y), round(255 * (1 - (.34 * t if st == "20" else .1 * t))))
            paper = Image.composite(paper, before, ramp.resize((w, h)))
            im.paste(paper, box[:2])


def scene(st, kind, size, palette, cond, wind, night, seed, S=2, landmark=None, spot=(.05, .75, .37, .66)):
    """A finished background. palette counts from 0. S is how much larger it is drawn before shrinking, which smooths the edges.
    landmark is the name of a drawing in board/drawings.py, and spot the place that is free for it (see Stand)."""
    w, h = size
    im, sky, rnd, z = Image.new("RGB", (round(w * S), round(h * S))), Sky(st, cond, wind, night, seed, S), random.Random(seed), S / 2
    pal = SEVENTIES[palette][kind] if st == "70" else None
    stand = Stand(landmark, spot, st, kind, sky, random.Random(seed), pal, im.size) if landmark else None
    if st == "60":
        scene60(im, kind, sky, rnd, z, stand)
    elif st == "70":
        scene70(im, kind, sky, rnd, z, pal, stand)
    elif st == "80":
        scene80(im, kind, sky, rnd, z, stand)
    else:
        later(im, st, kind, sky, rnd, z, stand)
    if stand:
        stand.draw(im)
    im = sky.front(im, (w, h))
    return recolor(im, SHIFTS[st][palette]) if st in SHIFTS else im
