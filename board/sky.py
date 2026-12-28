"""The weather over the destination, drawn in each decade's own style.

back() goes behind the land; front() puts rain, snow, fog and lightning over it. Both draw at S times the final size.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter

WORDS = {"clear": "clear", "few": "few clouds", "broken": "mostly cloudy", "overcast": "overcast", "rain": "rain", "storm": "thunderstorm", "snow": "snow", "fog": "fog"}
DECK = ("overcast", "rain", "storm", "snow")
GREY = {"clear": 0, "few": .04, "broken": .16, "overcast": .42, "rain": .5, "storm": .68, "snow": .4, "fog": .46}
WHITE = (255, 255, 255)


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


# slate the sky turns toward; cloud front, middle, back; rain; snow; lightning
ST = {"60": ("5d7480", "f7f0dc 8fb8a8 f2b632", "f7f0dc", "f7f0dc", "f2b632"), "70": ("cbbf9f", "f4e3bd e8a856 c8553d", "5b7f8c", "fffaf0", "d9622b"),
      "80": ("3a2f7a", "8f7bea ff7ab8 35e0e6", "35e0e6", "ffffff", "ffe14d"), "90": ("8d8fa8", "6a3fa0 1e9e9a f2c230", "1e9e9a", "ffffff", "f2c230"),
      "00": ("6d8398", "ffffff dcebf6 a9c4da", "d5efff", "ffffff", "fff6b0"), "10": ("63788a", "ecf0f1 bdc9d1 8fa1ad", "aee0ff", "ffffff", "ffd35c"),
      "20": ("a9b2cf", "ffffff d9dcf5 b4b8e6", "5b6cff", "ffffff", "ffb347")}
SUNS = {"60": (242, 182, 50), "70": (250, 226, 160), "80": (255, 225, 120), "90": (255, 200, 58), "00": (255, 250, 225), "10": (255, 214, 92), "20": (255, 244, 214)}


def _shape(d, x, y, w, r, grow, fill):
    """One cloud with a flat base: x, y is the middle of the base."""
    for k, (a, b, q) in enumerate(((-.3, .1, .17), (-.08, .2, .24), (.17, .13, .2), (.34, .07, .12))):
        q = q * w * (1 + r[k] * .18) + grow
        X, Y = x + a * w, y - b * w
        d.ellipse([X - q, Y - q, X + q, Y + q], fill=fill)
    h = .13 * w + grow
    d.rounded_rectangle([x - .5 * w - grow, y - h * 1.5, x + .5 * w + grow, y + grow], h, fill=fill)


def _deck(W, H, yb, R, seed, grow=0):
    m = Image.new("L", (W, H))
    d, r, x = ImageDraw.Draw(m), random.Random(seed), -R
    d.rectangle([0, 0, W, yb + grow], fill=255)
    while x < W + R:
        q = R * r.uniform(.6, 1.15)
        d.ellipse([x - q, yb - q * .72, x + q, yb + q * .62 + grow], fill=255)
        x += q * 1.45
    return m


class Sky:
    """One sky: cond is a key of WORDS, or None when the weather is not known, which draws a plain one."""

    def __init__(self, st, cond, wind, night, seed, S):
        self.st, self.cond, self.wind, self.night, self.seed, self.S = st, cond, wind or 0, night, seed, S

    def tone(self, c):
        g = GREY.get(self.cond, 0)
        c = mix(c, rgb(ST[self.st][0]), g)
        if self.cond == "storm" and self.st not in ("70", "20"):
            c = mix(c, (16, 18, 34), .3)
        return mix(c, (12, 14, 30), .45) if self.night and g > .3 else c

    def blur(self, m, r):
        return m.filter(ImageFilter.GaussianBlur(r))

    def back(self, im):
        W, H = im.size
        st, cond, night, seed = self.st, self.cond, self.night, self.seed
        wide, r, d, s = W > H * 2, random.Random(seed * 31 + 7), ImageDraw.Draw(im), ST[st]
        U, k2 = (H * 1.25 if wide else min(W, H)) / 100, self.S / 2
        A, B, C = [rgb(x) for x in s[1].split()]
        if night:
            A, B, C = [mix(q, (18, 20, 44), t) for q, t in ((A, .62), (B, .66), (C, .6))]
        if night and cond in (None, "clear", "few", "broken"):
            for _ in range(110 if cond in (None, "clear") else 45):
                x, y, q = r.uniform(0, W), r.uniform(0, H * .62), r.choice((1.5, 2, 3)) * k2
                d.ellipse([x - q, y - q, x + q, y + q], fill=(240, 234, 214))
        if cond in ("clear", "few"):   # a small sun or moon, off to the side
            self._light(im, d, *((W * .055, H * .24, U * 8) if wide else (W * .86, H * .34, U * 8.5)), U, B, C)
        if cond in DECK:
            self._cover(im, r, U, wide, A, B, C)
        elif cond in ("few", "broken"):
            if wide:
                P = [(.13, .5, .24), (.4, .27, .17)] if cond == "few" else [(.1, .36, .26), (.33, .24, .22), (.42, .62, .28), (.97, .74, .2)]
            else:
                P = [(.16, .44, .4), (.93, .62, .34)] if cond == "few" else [(.08, .48, .4), (.5, .455, .34), (.93, .5, .42), (.12, .7, .42), (.9, .74, .4)]
            for k, (x, y, w) in enumerate(P):
                x, y, w = (x + r.uniform(-.03, .03)) * W, (y + r.uniform(-.02, .02)) * H, w * (H * 1.75 if wide else W)
                self._cloud(im, d, k, x, y, w, [r.uniform(-1, 1) for _ in range(4)], U, A, B, C)

    def _light(self, im, d, x, y, q, U, B, C):
        st, sun = self.st, SUNS[self.st]
        if self.night:
            m = Image.new("L", im.size)
            e = ImageDraw.Draw(m)
            e.ellipse([x - q, y - q, x + q, y + q], fill=255)
            e.ellipse([x - q * .35, y - q * 1.15, x + q * 1.4, y + q * .7], fill=0)
            im.paste((244, 238, 214), (0, 0), m)
            return
        if st in ("00", "20"):
            g = Image.new("L", im.size)
            ImageDraw.Draw(g).ellipse([x - q * 2, y - q * 2, x + q * 2, y + q * 2], fill=170)
            im.paste(sun, (0, 0), self.blur(g, q * .9))
        elif st == "70":
            for k, c in ((1.75, C), (1.38, B)):
                d.ellipse([x - q * k, y - q * k, x + q * k, y + q * k], fill=c)
        elif st in ("60", "90"):
            for k in range(12):
                a, far = k * math.pi / 6 + .2, q * (1.75 if k % 2 else 1.5)
                d.line([(x + q * 1.25 * math.cos(a), y + q * 1.25 * math.sin(a)), (x + far * math.cos(a), y + far * math.sin(a))], fill=sun, width=round(U * .9))
        d.ellipse([x - q, y - q, x + q, y + q], fill=sun)

    def _cover(self, im, r, U, wide, A, B, C):
        W, H = im.size
        st, seed = self.st, self.seed
        lv, R = (.66, .58, .49) if wide else (.49, .43, .365), U * 13
        top = mix(rgb(ST[st][0]), A, .35) if st in ("70", "20") else mix(self.tone(im.getpixel((W // 2, 4))), (16, 20, 40), .1)
        if self.night:
            top = mix(top, (14, 16, 36), .45)
        if self.cond == "storm":
            A, B, C = [mix(q, (30, 24, 48), .3 if st == "70" else .42) for q in (A, B, C)]
        soft = st in ("00", "20")
        for k, (y, c) in enumerate(zip(lv, (C, B, A))):
            m = _deck(W, H, H * y, R * (1 - .12 * k), seed * 5 + k)
            if soft:
                m = self.blur(m, U * (1.6 if st == "00" else 3))
            if st == "80":
                im.paste(c, (0, 0), _deck(W, H, H * y, R * (1 - .12 * k), seed * 5 + k, U * .9))
                c = mix(top, c, .12 * k)
            im.paste(mix(c, top, .25) if st == "90" else c, (0, 0), m)
        m = _deck(W, H, H * (lv[2] - (.05 if wide else .045)), R * .76, seed * 5 + 2)
        im.paste(top, (0, 0), self.blur(m, U * 3) if soft else m)   # one even color, so the headline stays easy to read
        if st == "90":
            d = ImageDraw.Draw(im)
            for k in range(26):
                y, x = H * lv[2] * r.uniform(.05, .8), r.uniform(-.1, .8) * W
                d.line([(x + i * U * 3, y + math.sin(i * .6 + k) * U * 1.2) for i in range(12)], fill=mix(top, B if k % 2 else A, .3), width=round(U * .8))

    def _cloud(self, im, d, k, x, y, w, q, U, A, B, C):
        W, H = im.size
        st, g = self.st, w * .035
        if st == "70":
            air = im.getpixel((min(W - 1, max(0, int(x))), int(H * .02)))   # no rings in the colors of the sun, or a cloud behind a landmark looks like a second sun
            _shape(d, x + w * .05, y + w * .05, w, q, 0, mix(air, rgb("5b4a5e"), .3))
            _shape(d, x, y, w, q, 0, mix(air, A if self.night else WHITE, .72))
        elif st == "60":
            _shape(d, x + w * .1, y + w * .05, w, q, 0, B)
            _shape(d, x, y, w, q, 0, A)
        elif st == "80":
            _shape(d, x, y, w, q, g * .7, C if k % 2 else B)
            _shape(d, x, y, w, q, 0, mix(A, (40, 20, 110), .45))
        elif st == "90":
            _shape(d, x + g * 2, y + g * 2, w, q, 0, (44, 24, 80))
            _shape(d, x, y, w, q, 0, A if self.night else mix(WHITE, B, .1))
            for j in range(3):
                d.arc([x - w * (.3 - .1 * j), y - w * .3, x + w * (.05 + .1 * j), y - w * .02], 200, 330, fill=C if j % 2 else B, width=round(U * .9))
        elif st == "10":
            _shape(d, x + w * .07, y + w * .07, w, q, 0, mix(im.getpixel((min(W - 1, max(0, int(x))), int(H * .02))), (0, 0, 0), .16))
            _shape(d, x, y, w, q, 0, A)
            m = Image.new("L", (W, H))
            e = ImageDraw.Draw(m)
            _shape(e, x, y, w, q, 0, 255)
            e.rectangle([0, 0, W, y - w * .1], fill=0)
            im.paste(B, (0, 0), m)
        else:
            m = Image.new("L", (W, H))
            _shape(ImageDraw.Draw(m), x, y, w, q, 0, 235)
            im.paste(A, (0, 0), self.blur(m, w * (.02 if st == "00" else .05)))
            m = Image.new("L", (W, H))
            e = ImageDraw.Draw(m)
            _shape(e, x + w * .03, y + w * .02, w * .8, q, -g, 150)
            e.rectangle([0, 0, W, y - w * .12], fill=0)
            im.paste(B, (0, 0), self.blur(m, w * .05))

    def front(self, im, size):
        """Shrinks the finished scene to size and puts falling weather over it."""
        im = im.resize(size, Image.Resampling.LANCZOS)
        cond, st, s = self.cond, self.st, ST[self.st]
        if cond not in ("rain", "storm", "snow", "fog"):
            return im
        W, H = size[0] * self.S, size[1] * self.S
        W, H = round(W), round(H)
        wide, r = W > H * 2, random.Random(self.seed * 17 + 3)
        U, L = (H * 1.25 if wide else min(W, H)) / 100, Image.new("RGBA", (W, H))
        d, y0, slant = ImageDraw.Draw(L), H * (.6 if wide else .47), .12 + min(self.wind, 35) / 70
        line = lambda p, c, q: d.line(p, fill=c, width=max(1, round(q)))
        if cond in ("rain", "storm"):
            c, al = rgb(s[2]), 150 if st == "20" else 235
            cols = {"70": [c, (232, 168, 86), (244, 227, 189)], "60": [c, (242, 182, 50), (143, 184, 168)], "90": [c, (106, 63, 160), WHITE]}.get(st, [c] * 3)
            for k in range(2 * int(W / U / (2.6 if cond == "storm" else 3.6))):
                x, y, t = r.uniform(-.05, 1.2) * W, y0 + r.uniform(-.02, .95) * (H - y0), U * r.uniform(5, 11)
                q, c, e = {"60": .7, "70": 1.1, "80": .55, "90": 1, "00": .5, "10": 1, "20": .4}[st] * U, cols[k % 3] + (al,), (x - slant * t, y + t)
                if st == "90":
                    line([(x - slant * t * i / 6 + math.sin(i * 2.1) * U * .7, y + t * i / 6) for i in range(7)], c, q)
                elif st == "00":
                    line([(x, y), e], c[:3] + (120,), q)
                    z = U * .8
                    d.ellipse([e[0] - z, e[1] - z * 1.2, e[0] + z, e[1] + z], fill=c[:3] + (190,))
                else:
                    line([(x, y), e], c, q)
                    if st in ("70", "10"):
                        for a, b in ((x, y), e):
                            d.ellipse([a - q / 2, b - q / 2, a + q / 2, b + q / 2], fill=c)
        elif cond == "snow":
            c = rgb(s[3])
            for k in range(int(W / U * (.8 if wide else 1.15))):
                x, y, q = r.uniform(0, W), y0 + r.uniform(-.05, 1) * (H - y0), U * r.choice((.5, .7, 1, 1.5))
                if st in ("60", "90") or st == "80" and q > U * .9:
                    for a in (0, 1.047, 2.094):
                        line([(x - q * 1.5 * math.cos(a), y - q * 1.5 * math.sin(a)), (x + q * 1.5 * math.cos(a), y + q * 1.5 * math.sin(a))], c + (240,), U * .3)
                else:
                    d.ellipse([x - q, y - q, x + q, y + q], fill=c + ({"00": 150, "20": 170}.get(st, 240),))
            if st in ("00", "20"):
                L = self.blur(L, U * .25)
        else:
            c = {"80": (214, 196, 255), "90": (240, 234, 220)}.get(st) or mix(rgb(s[1].split()[0]), rgb(s[0]), .15)
            al = 150 if st in ("00", "20") else 205
            if self.night:
                c = mix(c, (30, 34, 60), .55)
            for k in range(9):
                y, x = H * (.5 + .06 * k if wide else .36 + .075 * k), r.uniform(-.25, .45) * W
                t, q = r.uniform(.4, .85) * W, U * r.uniform(1.6, 3)
                if st == "80":
                    for j in range(3):
                        line([(x, y + j * U * 1.3), (x + t, y + j * U * 1.3)], c + (170,), U * .5)
                else:
                    d.rounded_rectangle([x, y - q, x + t, y + q], q, fill=(c if st != "70" or k % 3 else (232, 168, 86)) + (al,))
            if st in ("00", "20"):
                L = self.blur(L, U * 2.5)
        if cond == "storm":
            for x, k in ((.955, 1), (.43, .6)) if wide else ((.2, 1), (.83, .85)):
                y, T, x = H * (.5 if wide else .64), (H * .36 if wide else H * .27) * k, x * W
                q = [(x + a * T, y + b * T) for a, b in ((0, 0), (-.16, .42), (.02, .4), (-.12, 1), (.24, .3), (.06, .32), (.18, 0))]
                if st in ("80", "00", "20"):
                    m = Image.new("L", (W, H))
                    ImageDraw.Draw(m).polygon(q, fill=190)
                    glow = Image.new("RGBA", (W, H), rgb(s[4]) + (0,))
                    glow.putalpha(self.blur(m, U * 2.5))
                    L.alpha_composite(glow)
                ImageDraw.Draw(L).polygon(q, fill=rgb(s[4]) + (255,))
        if self.night:
            L.putalpha(L.getchannel("A").point(lambda v: round(v * .7)))
        L = L.resize(size, Image.Resampling.LANCZOS)
        im.paste(L, (0, 0), L)
        return im


def icon(d, cond, x, y, q, ink, acc, w=3):
    """A plain line drawing for the paper-white modes. x, y is the middle; q is half its height."""
    def cloud(oy):
        d.arc([x - q * 1.05, y - q * .35 + oy, x - q * .15, y + q * .45 + oy], 90, 285, fill=ink, width=w)
        d.arc([x - q * .6, y - q * .85 + oy, x + q * .45, y + q * .2 + oy], 185, 335, fill=ink, width=w)
        d.arc([x + q * .05, y - q * .4 + oy, x + q * .95, y + q * .45 + oy], 250, 90, fill=ink, width=w)
        d.line([(x - q * .6, y + q * .45 + oy), (x + q * .5, y + q * .45 + oy)], fill=ink, width=w)
    if cond in ("clear", "few"):
        a, b, z = (x, y, q * .45) if cond == "clear" else (x + q * .55, y - q * .55, q * .33)
        d.ellipse([a - z, b - z, a + z, b + z], outline=acc, width=w)
        for k in range(8):
            t = k * math.pi / 4
            d.line([(a + z * 1.4 * math.cos(t), b + z * 1.4 * math.sin(t)), (a + z * 1.95 * math.cos(t), b + z * 1.95 * math.sin(t))], fill=acc, width=w)
    if cond in ("few", "broken", "overcast"):
        cloud(q * .2)
    if cond in ("rain", "storm", "snow"):
        cloud(-q * .15)
        for k in range(3):
            a, b = x - q * .5 + k * q * .5, y + q * .55
            if cond == "snow":
                for dx, dy in ((0, .1), (q * .2, .32)):
                    d.ellipse([a + dx - 3, b + q * dy, a + dx + 3, b + q * dy + 6], fill=acc)
            elif cond == "storm" and k == 1:
                d.line([(a + q * .1, b - q * .1), (a - q * .12, b + q * .22), (a + q * .12, b + q * .2), (a - q * .08, b + q * .52)], fill=acc, width=w)
            else:
                d.line([(a + 4, b), (a - 4, b + q * .42)], fill=acc, width=w)
    if cond == "fog":
        for k in range(4):
            t = q * (.9 if k % 2 else .7)
            d.line([(x - t, y - q * .5 + k * q * .35), (x + t, y - q * .5 + k * q * .35)], fill=ink if k % 2 else acc, width=w)
