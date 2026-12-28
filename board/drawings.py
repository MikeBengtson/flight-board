"""The drawings of the landmarks, named in board/landmarks.py. All are made from simple shapes in code; none is copied from a picture.

A drawing stands on the ground at 0 and is about 1 tall; its middle is at 0 and it may be up to 2 wide. It holds shapes, each with a part to play in place
of a color, because every style has its own colors (dress() in board/scenery.py):
m main, s its shaded side, a accent, l second accent, k opening or anything that must stand out from m, g window that is lit at night, b far behind,
w always light, as snow and smoke are, n always dark, as tires are, and o a warm color, as a peach has.
"""
import math


class Art:
    """Collects the shapes of one drawing: (part, points, width of the line or 0 for a filled shape). y points up."""

    def __init__(self):
        self.shapes = []

    def p(self, r, *v):
        """A filled shape through these points: x, y, x, y..."""
        self.shapes.append((r, list(zip(v[::2], v[1::2])), 0))

    def l(self, r, w, *v):
        """A line through these points."""
        self.shapes.append((r, list(zip(v[::2], v[1::2])), w))

    def b(self, r, x, y, w, h, top=None):
        """A block. x is its middle, y its lower edge, top its width at the top (0 makes a triangle)."""
        t = w if top is None else top
        self.p(r, x - w / 2, y, x - t / 2, y + h, *((x + t / 2, y + h) if t else ()), x + w / 2, y)

    def e(self, r, x, y, rx, ry=None, a=0, b=360, line=0):
        """An ellipse, or the part between two angles (0 is right, 90 up). With line, only its edge."""
        ry, n = rx if ry is None else ry, max(6, round(abs(b - a) / 15))
        pts = [(x + rx * math.cos(math.radians(a + (b - a) * i / n)), y + ry * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]
        self.shapes.append((r, pts, line))

    def g(self, x, y, w, h, nx, ny, r="g"):
        """A grid of windows, x is its middle."""
        for i in range(nx):
            for j in range(ny):
                self.b(r, x - w / 2 + w * (i + .5) / nx, y + h * (j + .2) / ny, w / nx * .5, h / ny * .55)

    def tower(self, r, x, w, h, nx=2, ny=5, y=0):
        self.b(r, x, y, w, h)
        self.g(x, y + h * .06, w * .86, h * .9, nx, ny)

    def two(self, draw):
        """Draws something and its mirror image."""
        n = len(self.shapes)
        draw()
        self.shapes += [(r, [(-x, y) for x, y in pts], w) for r, pts, w in self.shapes[n:]]

    def at(self, x, y, k, draw, flip=1):
        """Another drawing inside this one, k times as large."""
        n = len(self.shapes)
        draw(self)
        self.shapes[n:] = [(r, [(x + a * k * flip, y + b * k) for a, b in pts], w * k) for r, pts, w in self.shapes[n:]]

    def palm(self, x, y, h, lean=.15, r="m"):
        top = x + lean * h, y + h * .86
        self.l("s", .045 * h + .01, x, y, x + lean * h * .3, y + h * .5, *top)
        for way, far, up, down in ((-1, .46, .3, -.02), (1, .46, .3, -.02), (-1, .42, .12, -.26), (1, .42, .12, -.26), (-1, .2, .3, .2), (1, .22, .3, .2)):
            out, back = [], []
            for i in range(6):
                u = i / 5
                px, py = top[0] + way * far * h * u, top[1] + h * (2 * u * (1 - u) * up + u * u * down)
                q = h * .075 * math.sin(math.pi * min(1, u * .85 + .15)) + .003
                out.append((px, py + q * .5))
                back.append((px, py - q))
            self.p(r, *(v for point in out + back[::-1] for v in point))
        self.e("s", *top, h * .035)

    def pine(self, x, y, h, r="m"):
        self.b("s", x, y, h * .07, h * .2)
        for i in range(3):
            self.b(r, x, y + h * (.14 + .25 * i), h * (.5 - .12 * i), h * (.42 - .03 * i), 0)

    def dome(self, r, x, y, w, h, tip=.12):
        self.e(r, x, y, w / 2, h, 0, 180)
        self.l(r, .018, x, y + h, x, y + h + tip)

    def flag(self, r, x, y, h, w=.16):
        self.l("m", .015, x, y, x, y + h)
        self.p(r, x, y + h, x + w, y + h - .05, x, y + h - .11)

    def wheel(self, x, y, q, r="m", cabins=12):
        self.p("s", x - q * .5, y - q * 1.25, x, y, x + q * .5, y - q * 1.25, x + q * .4, y - q * 1.25, x, y - q * .2, x - q * .4, y - q * 1.25)
        self.e(r, x, y, q, line=q * .09)
        for i in range(cabins):
            a = math.tau * i / cabins
            u, v = x + q * math.cos(a), y + q * math.sin(a)
            if i < cabins / 2:
                self.l(r, q * .035, u, v, 2 * x - u, 2 * y - v)
            self.e("a" if i % 2 else "l", u, v, q * .12)

    def cables(self, r, w, x, top, low, span, n, y=0):
        """Straight cables from a tower to the deck on both sides."""
        for i in range(1, n + 1):
            for side in (-1, 1):
                self.l(r, w, x, top - (top - low) * (n - i) / n, x + side * span * i / n, y)

    def hang(self, r, w, x1, y1, x2, y2, low, deck, n=8):
        """A hanging cable between two towers, with ropes down to the deck."""
        pts = []
        for i in range(n + 1):
            u = i / n
            pts.append((x1 + (x2 - x1) * u, y1 + (y2 - y1) * u - (max(y1, y2) - low) * 4 * u * (1 - u) * .97))
        self.l(r, w, *(v for q in pts for v in q))
        for x, y in pts[1:-1]:
            self.l(r, w * .5, x, y, x, deck)


# ---------- the drawings: United States
def atlanta(a):
    a.tower("b", -.86, .16, .42, 2, 5)
    a.wheel(-.62, .3, .23)
    a.b("s", -.2, 0, .2, .6)                    # the round hotel tower
    a.e("s", -.2, .6, .1, .05, 0, 180)
    a.b("k", -.2, .53, .2, .03)
    a.g(-.2, .04, .17, .46, 3, 6)
    a.b("m", .1, 0, .25, .66)
    a.b("m", .1, .66, .19, .06)
    a.g(.1, .04, .21, .6, 3, 7)
    a.b("a", .1, .72, .18, .2, .02)             # its open pyramid of beams
    a.l("l", .022, .1, .9, .1, 1.02)
    for y in (.77, .82):
        a.b("k", .1, y, .13 - (y - .77), .014)
    a.e("o", .58, .26, .27, .25)                # the peach
    a.e("o", .7, .27, .22, .23)
    a.e("a", .6, .27, .17, .23, 80, 280, line=.022)
    a.l("s", .03, .62, .49, .66, .6)
    a.p("a", .65, .52, .74, .66, .97, .66, .86, .53)


def empire(a):
    for w, h in ((.34, .42), (.26, .6), (.18, .74), (.09, .82)):
        a.b("b", 0, 0, w, h)
    a.l("b", .025, 0, .8, 0, 1)
    a.g(0, .1, .16, .6, 3, 7)


def liberty(a):
    a.at(.52, 0, .92, empire)
    a.tower("b", .85, .2, .5, 2, 5)
    a.tower("b", -.62, .2, .46, 2, 5)
    a.tower("b", -.42, .15, .33, 2, 4)
    a.b("s", 0, 0, .5, .09)
    a.b("s", 0, .09, .3, .2, .24)
    a.b("a", 0, .27, .3, .03)
    a.p("m", -.13, .3, -.1, .55, -.085, .69, -.03, .72, .04, .72, .1, .66, .12, .52, .14, .3)
    a.p("m", -.085, .6, -.03, .71, -.095, .89, -.14, .88)
    a.b("a", -.12, .87, .1, .035, .13)
    a.p("l", -.16, .905, -.12, 1.03, -.08, .905)
    a.p("a", .06, .52, .13, .5, .18, .66, .11, .68)
    for x, y in ((-.045, .62), (.005, .6), (.055, .56)):
        a.l("s", .014, x, y, x - .02, .31)
    a.e("m", .005, .77, .045, .058)
    for d in (15, 43, 70, 97, 124, 152):
        c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
        a.p("l", .005 + .05 * c - .012 * s, .79 + .045 * s + .012 * c, .005 + .13 * c, .79 + .12 * s, .005 + .05 * c + .012 * s, .79 + .045 * s - .012 * c)


def zakim(a, x):
    a.p("m", x - .13, 0, x - .02, .72, x + .02, .72, x + .13, 0, x + .08, 0, x, .52, x - .08, 0)
    a.b("m", x, .7, .055, .18)
    a.b("l", x, .88, .055, .07, 0)


def boston(a):
    for x in (-.42, .42):
        a.cables("l", .009, x, .8, .5, .4, 8, .23)
        zakim(a, x)
    a.b("s", 0, .19, 1.9, .05)
    a.tower("b", 0, .2, .56, 2, 6)               # the old Custom House
    a.b("b", 0, .56, .14, .12)
    a.b("b", 0, .68, .14, .16, 0)
    a.e("g", 0, .62, .035)


def bell(a):
    a.b("s", 0, 0, 1.0, .07)
    a.two(lambda: a.b("s", -.42, .07, .09, .75))
    a.b("s", 0, .8, 1.1, .13, 1.02)
    a.b("k", 0, .74, .1, .08)
    a.p("a", -.33, .16, -.28, .22, -.22, .4, -.18, .6, -.12, .72, 0, .76, .12, .72, .18, .6, .22, .4, .28, .22, .33, .16)
    a.b("l", 0, .16, .68, .045)
    a.b("l", 0, .6, .36, .025)
    a.e("k", 0, .15, .05, .06)
    a.l("k", .022, .06, .17, .1, .27, .06, .33, .11, .44, .08, .52)


def mast(a, x, h, w, sails=3, r="m"):
    a.l("s", .022, x, .16, x, h)
    y = .3
    for i in range(sails):
        t, q = (h - .36) / sails, w * (1 - i * .24)
        a.p(r, x - q / 2, y, x - q * .4, y + t * .86, x + q * .4, y + t * .86, x + q / 2, y, x + q * .2, y + t * .16, x - q * .2, y + t * .16)
        y += t


def hull(a, r="s", w=1.3):
    a.p(r, -w / 2, .25, -w * .4, .02, w * .36, .02, w / 2, .28, w * .42, .2, -w * .4, .19)


def tallship(a, flag="a"):
    for x, h, w in ((-.36, .82, .34), (0, .98, .4), (.35, .84, .34)):
        mast(a, x, h, w)
        a.p(flag, x, h, x + .13, h - .03, x, h - .07)
    a.p("m", .4, .75, .82, .32, .52, .3)
    a.l("s", .02, .55, .25, .86, .34)
    hull(a)
    a.g(0, .1, .9, .07, 8, 1, "l")


def pirate(a):
    tallship(a, "n")
    a.b("n", 0, .48, .2, .2)
    a.e("w", 0, .6, .055, .05)
    a.b("w", 0, .53, .06, .05)
    a.l("w", .02, -.08, .5, .08, .56)
    a.l("w", .02, -.08, .56, .08, .5)
    a.two(lambda: a.e("n", -.022, .6, .014))


def capitol(a, dome="m"):
    a.b("s", 0, 0, 1.5, .05)
    a.b("m", 0, .05, 1.36, .22)
    a.two(lambda: a.b("m", -.55, .05, .3, .26))
    a.g(0, .07, 1.3, .15, 18, 1, "s")
    a.b("m", 0, .05, .42, .26)
    a.b("m", 0, .31, .46, .09, 0)
    a.g(0, .07, .38, .2, 6, 1, "k")
    a.b("s", 0, .38, .44, .05)
    a.b("m", 0, .4, .36, .14)
    a.g(0, .42, .34, .1, 8, 1, "k")
    a.b("s", 0, .54, .42, .03)
    a.e(dome, 0, .57, .19, .24, 0, 180)
    for x in (-.09, 0, .09):
        a.l("s", .012, x, .58, x * .45, .79)
    a.b("m", 0, .79, .08, .09)
    a.b(dome, 0, .88, .07, .05, 0)
    a.l(dome, .02, 0, .9, 0, .99)


def washington(a):
    a.b("m", .84, 0, .1, .88, .07)
    a.b("l", .84, .88, .07, .08, 0)
    a.at(-.14, 0, .92, capitol)


def dome(a):
    a.pine(-.86, 0, .4)
    a.pine(.86, 0, .4)
    capitol(a)


def goldendome(a):
    capitol(a, "l")
    a.two(lambda: a.dome("a", -.55, .31, .16, .12, .06))


def crown(a):
    for x, w, h in ((-.5, .2, .5), (.5, .22, .56), (.74, .18, .36), (-.74, .17, .38)):
        a.tower("s", x, w, h, 2, 5)
    a.b("m", 0, 0, .36, .5)
    a.b("m", 0, .5, .28, .1)
    a.g(0, .04, .32, .48, 4, 6)
    a.p("a", -.27, .6, -.37, .9, -.19, .76, -.13, .96, 0, .77, .13, .96, .19, .76, .37, .9, .27, .6)
    a.b("l", 0, .6, .56, .06)
    for x, y in ((-.37, .91), (-.13, .97), (.13, .97), (.37, .91)):
        a.e("l", x, y, .035)
    a.e("k", 0, .69, .035)


def crowns(a):
    a.p("s", -.12, 0, -.06, .16, -.08, .34, -.35, .5, -.3, .54, 0, .42, .3, .56, .35, .5, .09, .34, .07, .16, .14, 0)
    for x, y, q in ((-.5, .52, .24), (.5, .54, .24), (-.24, .7, .27), (.26, .7, .27), (0, .76, .24), (0, .56, .22)):
        a.e("a", x, y, q, q * .8)
    for x, y in ((-.55, .56), (-.22, .78), (.2, .72), (.52, .58), (-.02, .58), (-.36, .44), (.32, .46), (0, .88)):
        a.e("m", x, y, .1, .05, 20, 160, line=.02)


def oak(a):
    crowns(a)
    a.e("l", .76, .16, .1, .13)                  # an acorn
    a.e("s", .76, .24, .125, .07, 0, 180)
    a.b("s", .76, .22, .25, .035)
    a.l("s", .025, .76, .3, .79, .37)


def liveoak(a):
    crowns(a)
    for x, y, h in ((-.66, .4, .26), (-.5, .36, .3), (-.34, .46, .22), (.34, .46, .24), (.5, .38, .3), (.66, .42, .24)):
        for dx, part in ((-.045, .6), (-.015, 1), (.015, .75), (.045, .5)):      # moss hangs in thin threads
            a.l("s", .014, x + dx, y, x + dx * 1.3 + .012, y - h * part * .5, x + dx, y - h * part)


def pines(a):
    for x, h, r in ((-.62, .62, "s"), (.6, .7, "s"), (-.3, .86, "m"), (.28, .8, "m"), (0, 1, "a")):
        a.pine(x, 0, h, r)


def deco(a):
    a.two(lambda: a.b("m", -.3, 0, .3, .42))
    a.b("m", 0, 0, .34, .56)
    a.b("a", 0, 0, .1, .82)
    a.b("l", 0, .82, .06, .08)
    a.two(lambda: a.b("a", -.09, 0, .03, .66))
    for y in (.13, .25, .37):
        a.two(lambda: (a.b("a", -.32, y + .055, .3, .02), a.b("g", -.35, y - .02, .16, .06)))
    a.b("k", 0, 0, .12, .11)
    a.palm(-.72, 0, .82, .1, "a")
    a.palm(.62, 0, .68, .2, "a")
    a.palm(.84, 0, .5, -.1, "a")


def sail(a, x, k, r="m", r2="a"):
    a.at(x, 0, k, lambda a: (a.p(r, -.02, .16, -.02, .98, -.38, .16), a.p(r2, .03, .2, .03, .86, .3, .2), a.l("s", .02, 0, .1, 0, 1),
                             a.p("s", -.42, .12, .4, .12, .28, .0, -.32, .0)))


def yacht(a):
    a.palm(.62, 0, .72, .15)
    sail(a, -.35, .66, "l", "m")
    sail(a, .12, 1)


def umbrella(a):
    a.palm(-.6, 0, .8, .12)
    a.palm(-.8, 0, .55, -.1)
    a.l("s", .025, .22, 0, .3, .64)
    for i in range(5):
        x1, x2 = -.13 + i * .172, -.13 + (i + 1) * .172
        up = lambda x: .42 + .3 * math.sqrt(max(0, 1 - ((x - .3) / .43) ** 2)) + (.3 - x) * -.16
        a.p("am"[i % 2], x1, up(-.13) if i == 0 else .44 + (x1 - .3) * .16, *(v for j in range(5) for x in [x1 + (x2 - x1) * j / 4] for v in (x, up(x))), x2, .44 + (x2 - .3) * .16)
    a.p("l", .3, .1, .7, .1, .88, .3, .84, .32, .67, .15, .3, .15)
    a.l("s", .02, .38, .1, .34, 0)
    a.l("s", .02, .66, .1, .7, 0)


def coaster(a):
    pts = [(-.9, .1), (-.78, .5), (-.6, .82), (-.45, .78), (-.3, .35), (-.12, .1), (.1, .1)]
    for x, y in pts[1:5]:
        a.l("s", .016, x, 0, x, y)
    for x in (-.7, -.52, -.38):
        a.l("s", .012, x - .1, 0, x + .05, .6)
    a.l("a", .035, *(v for q in pts for v in q))
    a.e("a", .06, .36, .22, .27, -100, 262, line=.035)
    a.l("s", .016, .06, .63, .3, 0)
    a.l("s", .016, .06, .63, -.18, 0)
    a.l("a", .035, .06, .09, .36, .12, .9, .1)
    for i, (x, y) in enumerate(((-.68, .74), (-.6, .85), (-.5, .84))):
        a.e("l" if i % 2 else "m", x, y, .055)
    a.wheel(.64, .5, .36)


def moonrocket(a):
    a.b("m", 0, .06, .17, .34)
    a.b("m", 0, .4, .13, .28)
    a.p("m", -.065, .68, -.05, .8, 0, .87, .05, .8, .065, .68)
    a.l("m", .018, 0, .86, 0, 1)
    a.two(lambda: a.p("a", -.085, .06, -.17, .02, -.085, .2))
    for y in (.38, .55, .67):
        a.b("k", 0, y, .16 if y < .4 else .13, .03)
    a.b("a", -.04, .2, .05, .12)
    a.b("s", 0, 0, .15, .06, .1)


def rocket(a):
    a.b("s", 0, 0, 1.0, .05)
    a.b("a", -.3, 0, .15, .84)                    # the red service tower
    for i in range(6):
        y = .05 + .13 * i
        a.l("k", .014, -.37, y, -.23, y + .13)
        a.l("k", .014, -.23, y, -.37, y + .13)
    for y in (.36, .62):
        a.b("a", -.16, y, .2, .03)
    a.l("a", .018, -.3, .84, -.3, .96)
    moonrocket(a)
    a.palm(.5, 0, .4, .1)
    a.palm(.68, 0, .3, .1)


def houston(a):
    a.tower("s", -.5, .24, .6, 3, 6)
    a.tower("s", -.76, .2, .42, 2, 4)
    a.p("s", .26, 0, .26, .52, .5, .7, .5, 0)
    a.g(.38, .04, .2, .44, 3, 5)
    a.tower("s", .68, .22, .5, 3, 5)
    moonrocket(a)


def pelican(a):
    a.two(lambda: a.b("s", -.3, 0, .1, .3))
    a.b("s", 0, .2, .95, .05)
    a.p("s", -.03, .25, -.03, .36, .01, .36, .01, .25)
    a.p("w", -.45, .34, -.2, .33, .08, .33, .22, .44, .2, .56, .04, .62, -.14, .56)
    a.p("a", -.52, .3, -.18, .36, .1, .44, .02, .54, -.14, .5)
    a.l("w", .075, .16, .5, .24, .6, .17, .72, .2, .83)
    a.e("w", .2, .86, .075, .065)
    a.p("l", .23, .9, .64, .66, .6, .62, .42, .6, .26, .68, .2, .82)
    a.l("n", .012, .25, .86, .6, .65)
    a.e("n", .21, .875, .014)
    a.palm(-.78, 0, .72, .08)


def truss(a, r, x1, x2, y, h, n):
    a.l(r, .03, x1, y, x2, y)
    a.l(r, .025, x1, y + h, x2, y + h)
    for i in range(n):
        u, v = x1 + (x2 - x1) * i / n, x1 + (x2 - x1) * (i + 1) / n
        a.l(r, .014, *((u, y, v, y + h) if i % 2 else (u, y + h, v, y)))
        a.l(r, .014, v, y, v, y + h)


def liftbridge(a, r="a"):
    for x in (-.36, .36):
        a.l(r, .03, x - .07, 0, x - .06, .9)
        a.l(r, .03, x + .07, 0, x + .06, .9)
        for i in range(6):
            y = .02 + i * .145
            a.l(r, .012, x - .065, y, x + .065, y + .145)
            a.l(r, .012, x + .065, y, x - .065, y + .145)
        a.b(r, x, .88, .2, .07)
        a.e("l", x, .97, .03)
    truss(a, r, -.95, -.43, .17, .16, 4)
    truss(a, r, .43, .95, .17, .16, 4)
    truss(a, "m", -.3, .3, .34, .16, 5)
    a.two(lambda: a.b("s", -.36, 0, .24, .1))


def sacramento(a):
    a.two(lambda: (a.b("l", -.38, 0, .17, .86), a.b("s", -.38, .8, .22, .04), a.b("l", -.38, .86, .12, .08), a.b("k", -.38, .24, .07, .22), a.b("k", -.38, .56, .07, .16)))
    truss(a, "l", -.3, .3, .3, .14, 5)
    truss(a, "l", -.95, -.46, .15, .14, 4)
    truss(a, "l", .46, .95, .15, .14, 4)
    a.b("m", 0, .5, .6, .02)


def car(a, x=0, y=0, k=1):
    """A 1950s car with fins, facing left."""
    def one(a):
        a.p("a", -.5, .1, -.52, .2, -.46, .25, -.2, .27, -.1, .42, .16, .42, .28, .28, .54, .33, .5, .1)
        a.p("k", -.13, .28, -.06, .39, .02, .39, .02, .28)
        a.p("k", .05, .28, .05, .39, .14, .39, .21, .28)
        a.l("l", .022, -.48, .18, .5, .2)
        for x in (-.3, .3):
            a.e("n", x, .1, .1)
            a.e("w", x, .1, .055)
    a.at(x, y, k, one)


def racer(a):
    a.p("a", -.86, .1, -.84, .16, -.4, .2, -.16, .32, .1, .32, .3, .26, .62, .24, .62, .1)
    a.b("a", .68, .14, .05, .34)
    a.p("l", .5, .48, .86, .5, .86, .42, .5, .4)
    a.p("l", -.94, .06, -.94, .12, -.66, .13, -.66, .08)
    a.e("w", .02, .36, .085, .09)
    a.b("n", -.02, .34, .1, .04)
    a.b("w", -.16, .15, .26, .12)
    for x in (-.46, .44):
        a.e("n", x, .16, .17)
        a.e("l", x, .16, .08)
    checkered(a, -.35, .34)


def checkered(a, x, y):
    a.l("s", .022, x - .06, y, x + .06, 1)
    for i in range(6):
        for j in range(4):
            u, v = x + .06 + i * .075, .94 - j * .085 - .02 * math.sin(i * 1.1)
            a.p("wn"[(i + j) % 2], u - j * .012, v, u + .075 - j * .012, v - .012, u + .063 - j * .012, v - .092, u - .012 - j * .012, v - .085)


def stockcar(a):
    a.p("a", -.72, .12, -.72, .26, -.62, .3, -.3, .33, -.12, .5, .22, .5, .38, .34, .68, .34, .7, .12)
    a.b("l", .68, .34, .12, .08)
    a.p("k", -.2, .35, -.08, .46, .02, .46, .02, .35)
    a.p("k", .07, .35, .07, .46, .19, .46, .3, .35)
    a.e("w", .04, .22, .1)
    for x in (-.44, .44):
        a.e("n", x, .12, .13)
        a.e("w", x, .12, .06)
    checkered(a, -.3, .4)


def buoy(a):
    a.b("k", 0, 0, .56, .16)
    a.b("a", 0, .16, .62, .28)
    a.b("l", 0, .44, .62, .1)
    a.b("a", 0, .54, .62, .14)
    a.b("k", 0, .68, .62, .16, .24)
    a.b("k", 0, .84, .2, .08)
    a.l("m", .02, 0, .92, 0, 1)
    a.b("m", 0, .24, .4, .05)
    a.b("m", 0, .33, .28, .05)
    a.palm(-.62, 0, .8, .1)
    a.palm(.6, 0, .66, .15)


def guitar_body(a):
    a.b("s", 0, .5, .075, .4)
    a.p("s", -.06, .88, -.075, 1.02, .075, 1.02, .06, .88)
    for y in (.91, .96):
        a.two(lambda: a.e("l", -.09, y, .018))
    a.e("a", 0, .2, .245, .2)
    a.e("a", 0, .45, .185, .155)
    a.b("a", 0, .28, .33, .13)
    a.e("k", 0, .4, .07)
    a.b("k", 0, .16, .17, .035)
    for x in (-.018, .018):
        a.l("m", .009, x, .18, x, .9)


def guitar(a):
    a.b("m", -.46, 0, .36, .62)                  # the tower with two points
    a.g(-.46, .05, .3, .52, 4, 6)
    a.p("m", -.64, .62, -.64, .92, -.56, .7, -.36, .7, -.28, .92, -.28, .62)
    a.tower("s", -.78, .22, .4, 2, 4)
    a.tower("s", .66, .22, .46, 2, 5)
    a.tower("s", .86, .18, .32, 2, 3)
    a.at(.22, 0, .98, guitar_body)


def memphis(a):
    a.p("m", -.9, 0, -.44, .86, .02, 0)
    a.p("s", -.44, .86, .02, 0, -.26, 0)
    for y in (.2, .4, .6):
        a.l("k", .012, -.9 + y * .535, y, .02 - y * .535, y)
    for x in (.24, .7):
        a.e("l", x, .16, .23, .42, 0, 180, line=.04)
        for i in range(1, 6):
            u = -.23 + .46 * i / 6
            a.l("l", .01, x + u, .16, x + u, .16 + .42 * math.sqrt(1 - (u / .23) ** 2))
    a.b("s", .47, .12, .98, .05)
    for x in (.02, .47, .92):
        a.b("s", x, 0, .06, .14)


def steamboat(a):
    a.p("m", -.72, .1, -.8, .22, .6, .22, .6, .1)
    a.e("a", .7, .24, .23)
    a.e("k", .7, .24, .15)
    for i in range(4):
        c, s = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
        a.l("l", .025, .7 - .22 * c, .24 - .22 * s, .7 + .22 * c, .24 + .22 * s)
    for y, w in ((.22, 1.16), (.38, 1.0), (.53, .7)):
        a.b("m", -.08, y, w, .15)
        a.b("a", -.08, y + .135, w + .08, .025)
        a.g(-.08, y + .02, w * .96, .11, round(w * 11), 1)
    a.b("m", -.2, .7, .2, .11)
    a.b("a", -.2, .81, .24, .03)
    for x in (-.5, .02 - .36):
        a.b("n", x, .55, .055, .4)
        a.p("n", x - .05, .93, x - .07, 1, x + .07, 1, x + .05, .93)
    a.b("s", -.05, .04, 1.3, .06)


def cypress(a):
    for x, h in ((-.5, .9), (.56, .78), (-.12, .5)):
        a.p("s", x - .14, 0, x - .035, .22, x - .025, h * .9, x + .025, h * .9, x + .035, .22, x + .14, 0)
        for dx, y, q in ((-.16, .72, .18), (.16, .78, .18), (0, .94, .2), (.04, .7, .13)):
            a.e("a", x + dx * h, y * h, q * h, q * h * .5)
        for dx in (-.26, -.12, .1, .24):
            for off, low in ((-.022, .52), (0, .42), (.022, .5)):
                a.l("s", .012, x + dx * h + off, .7 * h, x + dx * h + off, low * h)


def arch(a):
    """The Gateway Arch: a weighted catenary, wide at the feet and slim at the top."""
    out, inn = [], []
    for i in range(29):
        x = -1 + i / 14
        y = 1 - (math.cosh(2.6 * abs(x)) - 1) / (math.cosh(2.6) - 1)
        t = .035 + .05 * abs(x) ** 1.5
        out.append((x * .5, y))
        inn.append((x * (.5 - t * 1.25), max(0, y - t * .9) if abs(x) < .98 else 0))
    for x, h, w in ((-.24, .3, .13), (.24, .34, .13), (.1, .24, .12), (-.08, .22, .13), (.78, .4, .18), (-.8, .36, .18), (.62, .28, .14), (-.64, .26, .14)):
        a.tower("s", x, w, h, 2, 3)
    a.dome("a", 0, .22, .16, .12, .06)
    a.b("a", 0, 0, .22, .22)
    a.p("m", *(v for q in out + inn[::-1] for v in q))
    a.p("l", *(v for q in out[14:] for v in q), *(v for (x, y), (u, w) in zip(out[14:][::-1], inn[14:][::-1]) for v in ((x + u) / 2, (y + w) / 2)))


def fountain(a):
    a.b("s", 0, 0, 1.5, .08)
    a.b("m", 0, .08, 1.3, .06, 1.4)
    a.b("s", 0, .1, .1, .3)
    a.b("m", 0, .38, .34, .06, .56)
    a.b("s", 0, .44, .06, .14)
    a.b("m", 0, .56, .14, .04, .26)
    for q, h, y in ((.12, .36, .6), (.24, .3, .6)):
        a.two(lambda: a.e("l", -q, y - .02, q, h, 0, 180, line=.03))
    a.two(lambda: a.e("l", -.42, .36, .2, .26, 10, 180, line=.028))
    for x, h in ((-.6, .42), (.6, .42), (-.44, .3), (.44, .3)):
        a.l("l", .03, x, .13, x, .13 + h)
        a.e("l", x, .13 + h, .035)
    a.l("l", .035, 0, .6, 0, .98)


def chicago(a):
    for x, w, h in ((-.27, .1, .62), (.03, .1, .5), (-.17, .1, .78), (-.07, .1, .78)):
        a.tower("m", x, w, h, 2, 9)
    for x in (-.17, -.07):
        a.b("k", x, .66, .1, .025)
        a.l("l", .02, x, .78, x, 1)
    a.b("s", -.62, 0, .27, .74, .17)             # the tapered tower with crossed braces
    for i in range(4):
        w1, w2, y = .27 - .025 * i, .245 - .025 * i, .185 * i
        a.l("k", .013, -.62 - w1 / 2, y, -.62 + w2 / 2, y + .185)
        a.l("k", .013, -.62 + w1 / 2, y, -.62 - w2 / 2, y + .185)
    for x in (-.66, -.58):
        a.l("s", .018, x, .74, x, .92)
    a.tower("s", .24, .17, .56, 2, 6)
    a.p("s", .15, .56, .24, .64, .33, .56)
    a.e("l", .62, .2, .32, .2)                   # the mirror bean
    a.e("s", .62, .02, .16, .12, 0, 180)
    a.e("m", .54, .28, .14, .06, 20, 170, line=.03)


def detroit(a):
    for x, h in ((-.26, .62), (.26, .62), (-.12, .58), (.12, .58)):
        a.tower("s", x, .15, h, 3, 6)
    a.tower("m", 0, .2, .9, 3, 9)
    a.b("a", 0, .84, .22, .06)
    a.l("m", .02, 0, .9, 0, 1)
    a.tower("b", -.6, .2, .5, 2, 5)
    a.tower("b", .62, .2, .44, 2, 4)
    car(a, .3, 0, 1.05)


def cleveland(a):
    a.tower("s", -.45, .3, .52, 4, 6)
    a.b("s", -.45, .52, .2, .16)
    a.b("s", -.45, .68, .15, .1)
    a.b("a", -.45, .78, .13, .14, .02)
    a.l("s", .02, -.45, .9, -.45, 1)
    a.tower("b", -.8, .2, .44, 2, 5)
    a.p("m", -.12, 0, .32, .68, .8, 0)
    a.p("l", .32, .68, .8, 0, .5, 0)
    for u in (.2, .4, .6, .8):
        a.l("k", .012, -.12 + .44 * u, .68 * u, .5 - .18 * u, .68 * u)
        a.l("k", .012, -.12 + .62 * u, 0, .32 + (.5 - .32) * 0, .68)
    a.b("s", .74, 0, .12, .5)


def arches(a):
    for x, h in ((-.72, .4), (-.5, .55), (.5, .62), (.74, .44), (0, .5)):
        a.tower("s", x, .2, h, 2, 5)
    for k, r in ((.55, "b"), (.75, "m"), (1, "a")):
        a.e(r, 0, 0, .78 * k, .86 * k, 0, 180, line=.05 * k)
        for i in range(1, 12):
            t = math.pi * i / 12
            a.e("g", .78 * k * math.cos(t), .86 * k * math.sin(t), .024 * k)


def biplane(a):
    for y, w in ((.66, 1.9), (.3, 1.7)):           # an early biplane from the front
        a.p("m", -w / 2, y, -w / 2, y + .06, -.1, y + .075, .1, y + .075, w / 2, y + .06, w / 2, y, .1, y - .01, -.1, y - .01)
    a.two(lambda: [a.l("s", .026, x, .33, x + .04, .68) for x in (.2, .46, .74)])
    a.two(lambda: [a.l("s", .01, *v) for v in ((.2, .34, .5, .68), (.46, .34, .24, .68), (.46, .34, .78, .68), (.74, .34, .5, .68))])
    a.two(lambda: (a.l("s", .035, .06, .24, .2, .1), a.e("k", .22, .09, .035, .09)))
    a.l("s", .02, -.2, .1, .2, .1)
    a.e("a", 0, .38, .16, .17)
    a.e("s", 0, .38, .08)
    for f in (-1, 1):                              # its propeller
        a.p("l", 0, .37, f * .1, .38 + f * .09, f * .3, .38 + f * .26, f * .32, .38 + f * .2, f * .12, .38 + f * .02, 0, .39)
    a.e("k", 0, .38, .03)
    a.e("m", 0, .61, .06, .065)
    a.b("k", 0, .6, .11, .03)


def suspension(a, r, stone, x=.5, top=.84, deck=.26, gate=True):
    a.hang(r, .03, -x, top, x, top, deck + .1, deck)
    a.two(lambda: a.hang(r, .03, -x * 1.96, deck, -x, top, deck + .22, deck, 5))
    a.b("s", 0, deck - .045, 1.96, .05)
    a.two(lambda: (a.b(stone, -x, 0, .16, top + .03), gate and (a.b("k", -x, deck + .02, .07, .26), a.e("k", -x, deck + .28, .035, .06, 0, 180))))


def cincinnati(a):
    a.tower("b", -.12, .2, .56, 2, 6)
    a.tower("b", .1, .18, .7, 2, 7)
    a.e("b", .1, .7, .09, .1, 0, 180)
    suspension(a, "a", "m", .48, .74, .24)
    a.two(lambda: [(a.b("m", x, .77, .05, .05), a.b("l", x, .82, .06, .08, 0)) for x in (-.53, -.43)])


def lighthouse_tower(a, bands="a", x=0, k=1):
    def one(a):
        a.b("m", 0, .08, .27, .66, .17)
        for i in (0, 2):
            y, w = .08 + .165 * (i + 1), .27 - .025 * (i + 1)
            a.b(bands, 0, y, w, .165, w - .025)
        a.b("s", 0, .74, .26, .035)
        a.b("g", 0, .775, .12, .11)
        a.b("s", 0, .775, .02, .11)
        a.e(bands, 0, .885, .085, .08, 0, 180)
        a.l(bands, .016, 0, .95, 0, 1)
        a.b("k", 0, .08, .07, .1)
        a.b("s", 0, 0, .42, .08)
    a.at(x, 0, k, one)


def lighthouse(a):
    a.p("s", -.9, 0, -.7, .14, -.3, .1, .1, .16, .5, .1, .8, 0)
    a.b("m", .42, .1, .36, .2)
    a.b("a", .42, .3, .44, .14, .3)
    a.b("g", .36, .15, .07, .09)
    a.b("g", .5, .15, .07, .09)
    a.b("s", .56, .4, .05, .1)
    lighthouse_tower(a, "a", 0, 1)
    a.two(lambda: a.p("g", -.1, .82, -.62, .93, -.62, .74))


def lakelight(a):
    a.b("s", 0, 0, 1.6, .08)
    a.b("a", .18, .08, .4, .3)
    a.b("s", .18, .38, .46, .13, .2)
    a.b("a", -.12, .08, .24, .62, .2)
    a.b("s", -.12, .7, .28, .04)
    a.b("g", -.12, .74, .13, .12)
    a.b("s", -.12, .86, .2, .1, 0)
    a.g(-.12, .2, .08, .4, 1, 3)
    a.g(.22, .15, .26, .14, 2, 1)
    sail(a, .72, .52)
    sail(a, -.7, .4, "l", "m")


def milwaukee(a):
    a.b("s", 0, 0, 1.5, .1)
    a.p("m", -.2, .1, 0, .46, .2, .1)
    a.l("s", .03, .02, .1, .2, .96)               # the leaning mast
    for i in range(12):
        t = i / 11
        x, y = .06 + .02 * t, .46 - .02 * i
        a.two(lambda: a.p("m", -.02, .5 - .02 * i, -.1, .52 - .022 * i, -(.95 - .5 * t ** 1.4), .86 - .62 * t, -(.88 - .5 * t ** 1.4), .84 - .62 * t))
    a.l("k", .014, 0, .1, 0, .44)
    a.l("k", .014, -.1, .1, 0, .44, .1, .1)


def loon(a):
    a.tower("b", .5, .2, .8, 3, 8)
    a.tower("b", .74, .2, .6, 2, 6)
    a.tower("b", .27, .18, .56, 2, 5)
    a.pine(-.86, .06, .5, "s")
    a.p("n", -.6, .12, -.48, .3, -.1, .34, .3, .28, .62, .2, .5, .08, -.4, .06)
    a.p("w", -.58, .13, -.46, .04, .4, .04, .52, .1, .3, .14, -.4, .16)
    a.l("n", .13, -.46, .22, -.42, .5)
    a.e("n", -.44, .6, .12, .1)
    a.p("n", -.52, .64, -.82, .56, -.52, .54)
    a.b("w", -.43, .38, .14, .06)
    a.e("a", -.48, .62, .022)
    for i in range(6):
        for j in range(2):
            a.b("w", -.25 + i * .1, .2 + j * .055, .04, .03)


def canoe(a):
    pines(a)
    a.p("a", -.85, .3, -.7, .07, -.5, .02, .5, .02, .7, .07, .85, .3, .62, .17, -.62, .17)
    a.l("l", .025, -.62, .16, .62, .16)


def reunion(a, x=0):
    for dx in (-.06, .06, 0):
        a.b("m", x + dx, 0, .035, .72)
    a.e("a", x, .8, .17)
    for i in range(-2, 3):
        for j in range(-2, 3):
            if i * i + j * j < 6:
                a.e("g", x + i * .06, .8 + j * .06, .014)
    a.l("m", .016, x, .95, x, 1.03)


def dallas(a):
    a.e("m", -.42, .14, .36, .66, 0, 180, line=.05)
    for i in range(1, 12):
        x = -.36 + .06 * i
        a.l("m", .009, -.42 + x * .55, .14 + .66 * math.sqrt(max(0, 1 - (x * .55 / .36) ** 2)), -.42 + x * 1.25, .14)
    a.b("s", -.42, .1, 1.04, .05)
    a.tower("s", .22, .2, .68, 3, 7)
    a.p("s", .12, .68, .22, .8, .32, .68)
    a.tower("s", .82, .2, .52, 2, 5)
    reunion(a, .54)


def bat(a, x, y, k):
    a.p("n", *(v for u, w in ((0, .1), (-.1, .16), (-.5, .3), (-1, .05), (-.7, .08), (-.45, -.12), (-.25, -.02), (0, -.25), (.25, -.02), (.45, -.12), (.7, .08), (1, .05), (.5, .3), (.1, .16)) for v in (x + u * k, y + w * k)))


def austin(a):
    a.at(0, 0, .95, capitol)
    a.e("l", 0, .95, .03)
    for x, y, k in ((-.72, .9, .1), (-.5, .7, .13), (-.8, .56, .11), (.52, .86, .13), (.78, .68, .12), (.42, .62, .09), (-.4, .97, .08)):
        bat(a, x, y, k)


def alamo(a):
    a.two(lambda: a.b("m", -.52, 0, .5, .46))
    a.p("m", -.34, 0, -.34, .58, -.24, .58, -.2, .64, -.16, .76, -.1, .84, 0, .88, .1, .84, .16, .76, .2, .64, .24, .58, .34, .58, .34, 0)
    a.b("s", 0, .5, .68, .035)
    a.b("k", 0, 0, .15, .3)
    a.e("k", 0, .3, .075, .08, 0, 180)
    a.two(lambda: (a.b("s", -.13, 0, .035, .48), a.b("s", -.26, 0, .035, .48), a.e("k", -.2, .33, .035, .07), a.b("k", -.54, .22, .09, .14)))
    a.b("k", 0, .56, .09, .12)
    a.l("a", .018, 0, .88, 0, 1.06)
    a.p("a", 0, 1.06, .2, 1.03, .2, .95, 0, .97)


def windpump_mill(a, x=0, k=1):
    def one(a):
        a.l("s", .022, -.16, 0, -.02, .74)
        a.l("s", .022, .16, 0, .02, .74)
        for y in (.18, .38, .56):
            w = .16 * (1 - y / .8)
            a.l("s", .014, -w, y, w, y)
            a.l("s", .01, -w, y, w * .7, y + .19)
        for i in range(14):
            t = math.tau * i / 14
            a.p("m", .03 * math.cos(t), .78 + .03 * math.sin(t), .21 * math.cos(t - .13), .78 + .21 * math.sin(t - .13), .21 * math.cos(t + .13), .78 + .21 * math.sin(t + .13))
        a.p("a", .03, .77, .3, .74, .4, .86, .4, .7, .3, .74)
        a.e("a", 0, .78, .035)
    a.at(x, 0, k, one)


def windpump(a):
    windpump_mill(a, -.05, 1)
    for i in range(17):
        x = -.88 + i * .11
        if abs(x + .05) > .17:
            h = .3 + .06 * (i * 7 % 4) / 3
            a.l("s", .014, x, 0, x + .02, h)
            for j in range(4):
                a.e("l", x + .02 + .02 * (-1) ** j, h - .02 + j * .035, .022, .032)


def boot(a):
    windpump_mill(a, .62, .86)
    a.p("a", -.5, .88, -.4, .96, -.27, .84, -.14, .96, -.04, .88, -.08, .5, -.02, .3, .3, .2, .36, .1, .34, .06, -.08, .06, -.14, .1, -.3, .1, -.44, .06, -.46, .3, -.44, .5)
    a.p("s", -.47, .1, -.44, 0, -.27, 0, -.26, .1)
    a.p("s", -.1, .06, -.08, .02, .36, .02, .36, .07)
    a.p("l", -.38, .8, -.27, .66, -.16, .8, -.27, .5)
    a.e("l", -.27, .38, .05)
    a.l("m", .02, -.42, .24, -.2, .28, -.05, .2)
    a.e("l", -.53, .17, .06)


def derrick(a):
    a.two(lambda: a.l("m", .035, -.27, 0, -.05, .84))
    for i in range(6):
        y, h = i * .14, .14
        w = lambda y: .27 - y * .262
        a.l("m", .016, -w(y), y, w(y + h), y + h)
        a.l("m", .016, w(y), y, -w(y + h), y + h)
        a.l("m", .02, -w(y + h), y + h, w(y + h), y + h)
    a.b("a", 0, .84, .17, .09)
    a.b("m", 0, .93, .07, .12, .04)
    a.l("l", .014, 0, 1.03, 0, 1.18)
    a.p("l", 0, 1.18, .17, 1.12, 0, 1.06)
    a.b("s", .62, 0, .1, .38, .06)                # a pump jack
    a.p("a", .32, .34, .92, .5, .92, .43, .32, .27)
    a.p("a", .26, .22, .26, .4, .36, .36, .36, .2)
    a.l("m", .014, .3, .2, .3, 0)
    a.e("s", .88, .2, .1)
    a.l("m", .02, .88, .2, .88, .46)
    a.tower("b", -.62, .2, .5, 2, 5)
    a.tower("b", -.42, .15, .36, 2, 3)


def peak(a, x, w, h, r="b", snow=True):
    a.p(r, x - w / 2, 0, x, h, x + w / 2, 0)
    a.p("s", x, h, x + w / 2, 0, x + w * .1, 0, x + w * .04, h * .5)
    if snow:
        a.p("w", x - w * .14, h * .72, x, h, x + w * .14, h * .72, x + w * .06, h * .78, x, h * .68, x - w * .06, h * .79)


def denver(a):
    peak(a, -.6, .8, .8)
    peak(a, .62, .8, .74)
    peak(a, 0, .9, .98)
    a.b("a", 0, 0, .28, .5)                       # the "cash register" tower
    a.e("a", 0, .5, .14, .13, 0, 180)
    a.b("a", -.07, .5, .14, .13)
    a.g(0, .04, .24, .48, 4, 6)
    a.tower("s", -.26, .18, .46, 2, 5)
    a.tower("s", .27, .17, .55, 2, 6)
    a.tower("s", .47, .16, .34, 2, 4)
    a.tower("s", -.45, .16, .3, 2, 3)


def redrocks(a):
    peak(a, .1, 1.5, .95)
    for x, h, w in ((-.6, .52, .3), (-.36, .66, .22), (.36, .6, .26), (.62, .46, .3)):
        a.p("a", x - w / 2, 0, x - w * .4, h * .7, x - w * .1, h, x + w * .15, h * .93, x + w * .3, h * .6, x + w / 2, 0)
        a.l("s", .02, x, h * .75, x + w * .1, .05)


def cabin_car(a, x, y, k):
    a.l("s", .03 * k, x, y + .2 * k, x, y + .33 * k)
    a.b("a", x, y - .1 * k, .4 * k, .3 * k)
    a.b("g", x - .1 * k, y + .02 * k, .15 * k, .13 * k)
    a.b("g", x + .1 * k, y + .02 * k, .15 * k, .13 * k)


def gondola(a):
    peak(a, -.4, 1.1, .9)
    peak(a, .5, 1.0, .72)
    a.l("s", .018, -.95, .46, .95, .98)
    cabin_car(a, -.3, .49, .75)
    cabin_car(a, .5, .78, .5)
    a.pine(-.78, 0, .36)
    a.pine(.12, 0, .4)
    a.pine(.76, 0, .34)


def cablecars(a):
    for x, y, q in ((-.6, 0, .5), (.6, 0, .55), (0, 0, .5)):
        a.e("b", x, y, q, q * .8, 0, 180)
    for i in range(17):
        x = -.88 + .11 * i
        h = .1 + .16 * abs(math.sin(i * 1.9))
        a.b("ams"[i % 3], x, h, .1, .13)
        a.b("g", x, h + .03, .035, .05)
    a.l("m", .03, .3, 0, .3, .8)
    a.b("m", .3, .8, .2, .03)
    a.l("s", .014, -.95, .62, .3, .83, .95, .74)
    cabin_car(a, -.5, .43, .75)
    cabin_car(a, .68, .57, .62)


def delicate(a):
    a.p("a", -.36, 0, -.3, .3, -.36, .5, -.3, .78, -.14, .93, .06, .95, .26, .84, .36, .62, .32, .44, .38, .24, .36, 0, .18, 0, .2, .24, .16, .42, .2, .6, .1, .74, -.04, .75, -.14, .66, -.17, .5, -.12, .3, -.15, 0)
    a.p("s", .06, .95, .26, .84, .36, .62, .32, .44, .38, .24, .36, 0, .28, 0, .3, .24, .25, .44, .28, .6, .2, .78)
    a.b("s", 0, -.03, 1.5, .08, 1.1)
    a.p("m", -.95, 0, -.9, .2, -.84, .3, -.62, .3, -.56, .18, -.5, 0)   # low red rocks, no peaks: an arch before mountains looks like a loop
    a.p("m", .52, 0, .58, .16, .66, .24, .9, .24, .96, 0)


def saltlake(a):
    for x, w, h in ((-.72, .8, .66), (.7, .84, .74), (-.12, .9, .58)):   # the Wasatch Range
        peak(a, x, w, h)
    a.b("w", 0, 0, .96, .4)                                    # the temple with its six spires
    a.b("s", 0, .4, .98, .035)
    for x in (-.17, -.06, .06, .17):
        for y in (.06, .23):
            a.b("k", x, y, .05, .09)
            a.e("k", x, y + .09, .025, a=0, b=180)
    for x, tall in ((-.38, 1), (.38, .88)):
        for u, h in ((-.1, .78), (.1, .78), (0, 1)):
            h *= tall
            a.b("w", x + u, 0, .1, h * .66)
            a.b("s", x + u, h * .66, .12, .025)
            a.b("a", x + u, h * .66 + .025, .1, h * .34, 0)
            a.b("k", x + u, h * .46, .035, .1)
        a.b("k", x, 0, .06, .12)
    a.e("l", -.38, 1.04, .022)                                 # the gold figure on the highest one
    a.l("l", .016, -.38, 1.02, -.38, 1.1)
    for x in (-.66, .66):
        a.e("s", x, .1, .11, .12)


def mesa(a):
    for x, w, h, r in ((-.52, .5, .74, "a"), (.5, .56, .82, "a"), (.02, .34, .54, "s")):
        a.p(r, x - w * .8, 0, x - w * .5, h * .4, x - w * .42, h * .42, x - w * .4, h, x + w * .34, h, x + w * .4, h * .42, x + w * .5, h * .4, x + w * .8, 0)
        for u in (-.2, 0, .18):
            a.l("s" if r == "a" else "k", .014, x + u * w, h * .94, x + u * w, h * .46)
        a.b("l", x - .03 * w, h * .9, w * .76, h * .06)


def cactus(a, x, h, r="m"):
    q = h * .15
    a.b(r, x, 0, q, h - q / 2)
    a.e(r, x, h - q / 2, q / 2)
    for side, y, up in ((-1, .34, .72), (1, .46, .84)):
        u = x + side * h * .24
        a.l(r, q * .8, x, y * h, u, y * h, u, up * h)
        a.e(r, u, up * h, q * .4)
        a.e(r, u, y * h, q * .4)
    for d in (-.2, .2):
        a.l("s", h * .012, x + d * q, .03, x + d * q, h * .9)


def saguaro(a):
    a.p("a", -.98, 0, -.8, .26, -.6, .3, -.42, .52, -.26, .56, -.1, .42, .12, .74, .36, .76, .6, .44, .8, .34, .98, 0)  # the camel's two humps
    a.p("s", .36, .76, .6, .44, .8, .34, .98, 0, .4, 0, .24, .4)
    cactus(a, -.12, 1)
    cactus(a, .66, .56)
    cactus(a, -.7, .44)


def mission(a):
    a.b("m", 0, 0, 1.0, .42)
    a.p("m", -.26, .42, -.2, .56, -.08, .66, .08, .66, .2, .56, .26, .42)
    a.two(lambda: (a.b("m", -.4, 0, .28, .66), a.b("s", -.4, .64, .32, .035), a.b("m", -.4, .67, .2, .13), a.b("k", -.4, .69, .08, .1), a.dome("a", -.4, .8, .2, .11, .08), a.b("k", -.4, .4, .08, .13)))
    a.b("a", 0, 0, .3, .54)
    a.b("k", 0, 0, .13, .24)
    a.e("k", 0, .24, .065, .06, 0, 180)
    a.e("k", 0, .43, .045)
    cactus(a, -.78, .46)
    cactus(a, .8, .36)


def vegas(a):
    a.p("s", -.96, 0, -.62, .46, -.28, 0)         # the dark pyramid
    a.l("l", .016, -.62, .46, -.62, 1)
    for i in range(3):                            # the tall tower
        a.l("m", .024, .62 + (i - 1) * .1, 0, .62 + (i - 1) * .02, .7)
    a.p("m", .52, .72, .56, .82, .68, .82, .72, .72, .66, .66, .58, .66)
    a.b("a", .62, .82, .07, .06)
    a.l("a", .018, .62, .86, .62, 1)
    a.two(lambda: a.b("s", -.17, 0, .035, .5))
    a.p("m", -.38, .56, 0, .84, .38, .56, 0, .28)
    a.p("a", -.3, .56, 0, .78, .3, .56, 0, .34)
    a.b("m", 0, .52, .36, .075)
    for i in range(4):
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            a.e("g", sx * (.05 + .09 * i), .56 + sy * (.25 - .066 * i), .018)
    star(a, "l", 0, .94, .11)
    a.b("w", .88, 0, .16, .16)
    for u, v in ((-.04, .04), (.04, .12), (0, .08)):
        a.e("n", .88 + u, v, .016)
    a.b("a", .84, .17, .14, .14)
    a.e("m", .84, .24, .018)


def star(a, r, x, y, q):
    a.p(r, *(v for i in range(10) for t in [math.pi / 2 + i * math.pi / 5] for v in (x + q * (1 if i % 2 == 0 else .42) * math.cos(t), y + q * (1 if i % 2 == 0 else .42) * math.sin(t))))


def slots(a):
    a.p("a", -.5, .06, -.5, .8, -.36, .98, .36, .98, .5, .8, .5, .06)
    a.b("s", 0, 0, 1.1, .08)
    a.b("w", 0, .34, .86, .36)
    for x in (-.27, 0, .27):
        a.l("n", .05, x - .08, .62, x + .07, .62, x - .02, .4)
    for x in (-.14, .14):
        a.l("s", .014, x, .34, x, .7)
    star(a, "l", 0, .84, .09)
    a.b("l", 0, .16, .5, .08)
    a.l("s", .03, .5, .4, .64, .4, .64, .74)
    a.e("l", .64, .78, .06)
    peak(a, -.78, .42, .5)


def hollywood(a):
    a.two(lambda: a.p("g", -.42, .3, -.94, 1.02, -.68, 1.08))      # searchlights
    a.p("s", -.98, 0, -.9, .22, -.7, .4, -.4, .36, -.2, .3, .2, .3, .5, .42, .8, .3, .98, 0)
    for i in range(6):                            # blank white boards on the hill
        a.b("w", -.8 + i * .09, .27 + .025 * (i % 2), .07, .11)
    a.two(lambda: a.l("n", .045, .02, .5, -.28, 0))
    a.l("n", .045, .02, .5, .02, 0)
    a.b("a", .04, .48, .54, .34)
    a.p("a", -.2, .59, -.4, .5, -.4, .8, -.2, .7)
    for x, y, q in ((-.09, .95, .16), (.21, .97, .19)):
        a.e("n", x, y, q)
        a.e("w", x, y, q * .8)
        a.e("n", x, y, q * .18)
        for i in range(5):
            t = math.tau * i / 5 + .3
            a.e("n", x + q * .47 * math.cos(t), y + q * .47 * math.sin(t), q * .17)
    star(a, "l", .06, .64, .15)
    a.palm(-.8, 0, .66, -.04, "a")
    a.palm(.62, 0, .84, .1, "a")


def coronado(a):
    a.b("m", .12, 0, 1.3, .32)
    a.p("a", -.5, .32, -.4, .48, .7, .48, .8, .32)
    for x in (.0, .24, .48):
        a.b("m", x, .33, .13, .1)
        a.b("a", x, .43, .19, .1, 0)
        a.b("g", x, .35, .05, .06)
    a.b("m", -.44, 0, .42, .42)
    a.b("a", -.44, .42, .5, .4, .08)
    a.b("m", -.44, .8, .1, .06)
    a.b("a", -.44, .86, .15, .1, 0)
    a.flag("l", -.44, .94, .12, .12)
    a.b("m", .66, .3, .2, .16)
    a.b("a", .66, .46, .28, .24, 0)
    a.g(-.44, .06, .34, .32, 4, 2)
    a.g(.26, .06, .84, .22, 9, 2)
    for x in (-.52, -.36):
        a.b("k", x, .5, .05, .06)
    a.palm(-.84, 0, .74, .05, "s")
    a.palm(.92, 0, .56, .03, "s")


def sombrero(a, x, y, k):
    a.at(x, y, k, lambda a: (a.p("l", -.5, .12, -.42, .02, 0, -.04, .42, .02, .5, .12, .3, .08, -.3, .08), a.p("l", -.19, .06, -.13, .34, -.05, .42, .05, .42, .13, .34, .19, .06),
                             a.b("a", 0, .07, .37, .07, .34)))


def tijuana(a):
    a.at(.1, 0, 1, guitar_body)
    sombrero(a, -.5, .1, .9)
    cactus(a, .66, .6)


def goldengate(a):
    a.p("b", .5, 0, .66, .3, .84, .36, 1, .22, 1, 0)
    a.p("b", -1, 0, -1, .2, -.84, .28, -.6, 0)
    a.hang("a", .028, -.46, .95, .46, .95, .3, .24, 14)
    a.two(lambda: a.hang("a", .028, -1, .32, -.46, .95, .52, .24, 6))
    a.b("a", 0, .19, 2, .05)
    a.two(lambda: (a.b("a", -.51, 0, .045, 1), a.b("a", -.41, 0, .045, 1), [a.b("a", -.46, y, .12, .045) for y in (.4, .58, .76, .93)], a.b("a", -.46, .04, .12, .03), a.b("s", -.46, 0, .24, .07)))


def chip(a):
    for i in range(6):
        u = -.3 + i * .12
        a.b("l", u, .06, .045, .9)
        a.b("l", 0, .47 + u, 1.1 - .2, .045)
    a.b("a", 0, .12, .74, .76)
    a.b("s", 0, .27, .44, .46)
    a.e("l", 0, .5, .06)
    for u, v in ((-.16, .62), (.16, .62), (-.16, .38), (.16, .38)):
        a.l("l", .018, 0, .5, u, .5, u, v)
        a.e("g", u, v, .028)
    a.e("k", -.3, .8, .03)
    a.palm(-.78, 0, .66, .08)
    a.palm(.76, 0, .56, .1)


def orange(a):
    for x, k in ((-.58, .72), (.6, .7), (0, .98)):
        a.b("k", x, 0, .09 * k, .34 * k)
        a.e("s", x, .6 * k, .34 * k, .32 * k)
        for i in range(8):
            t = i * 2.4
            q = .26 * k * math.sqrt((i + .6) / 8)
            a.e("a", x + q * math.cos(t), .6 * k + q * math.sin(t), .05 * k)


def montereycypress(a):
    a.p("s", -.78, 0, -.66, .2, -.4, .3, -.16, .38, .12, .36, .3, .22, .36, .08, .44, 0)
    a.p("k", -.2, .34, -.1, .36, .0, .52, .2, .66, .16, .7, -.04, .58, -.12, .8, -.16, .8, -.12, .54)
    a.l("k", .035, 0, .54, .34, .6)
    for x, y, w in ((-.22, .82, .24), (-.04, .92, .2), (.24, .78, .26), (.5, .7, .24), (.44, .6, .16), (-.34, .72, .13)):
        a.p("a", x - w, y - .01, x - w * .5, y + .07, x + w * .2, y + .09, x + w, y + .015, x + w * .5, y - .035, x - w * .4, y - .04)
    a.two(lambda: [a.e("w", x, 0, .1, .07, 0, 180) for x in (-.5, -.66, -.82)])


def turbine(a, x, h, turn=0):
    a.b("m", x, 0, .04 * h, h * .68, .022 * h)
    for i in range(3):
        t = math.radians(90 + 120 * i + turn)
        c, s, q = math.cos(t), math.sin(t), h * .36
        y = h * .68
        a.p("m", x - s * .012, y + c * .012, x + c * q * .3 - s * .035 * h, y + s * q * .3 + c * .035 * h, x + c * q, y + s * q, x + s * .012, y - c * .012)
    a.e("a", x, h * .68, .024 * h)


def windfarm(a):
    a.p("b", -1, 0, -.7, .3, -.4, .24, 0, .46, .4, .3, .7, .4, 1, 0)
    turbine(a, -.05, 1, 10)
    turbine(a, -.42, .72, 40)
    turbine(a, .3, .78, -20)
    a.palm(-.76, 0, .7, .06, "a")
    a.palm(.64, 0, .62, .1, "a")
    a.palm(.84, 0, .46, .05, "a")


def redwoods(a):
    for x, h, w in ((-.6, .92, .11), (-.3, 1.05, .14), (.08, .98, .13), (.42, 1.04, .13), (.7, .86, .1)):
        a.b("a", x, 0, w, h * .9, w * .4)
        a.l("s", .012, x, .02, x, h * .5)
        for i in range(4):
            y = h * (.46 + .13 * i)
            a.b("m", x, y, .32 - .05 * i, .16, 0)


def gothic(a, r, x, h):
    for u in (-.05, .05):
        a.b(r, x + u, 0, .034, h)
        a.b(r, x + u, h, .034, .1, 0)
    for y in (h * .42, h * .72, h * .92):
        a.b(r, x, y, .12, .03)
    a.p(r, x - .05, h * .56, x, h * .7, x + .05, h * .56, x + .05, h * .74, x - .05, h * .74)


def portland(a):
    peak(a, .05, 1.5, .98)
    a.hang("a", .022, -.45, .66, .45, .66, .26, .2, 10)
    a.two(lambda: a.hang("a", .022, -.98, .22, -.45, .66, .38, .2, 5))
    a.b("a", 0, .16, 1.96, .045)
    gothic(a, "a", -.45, .66)
    gothic(a, "a", .45, .66)
    a.pine(-.8, 0, .34, "s")
    a.pine(.76, 0, .38, "s")


def needle(a):
    a.p("m", -.13, 0, -.035, .46, -.06, .74, -.03, .74, 0, .46, .03, .74, .06, .74, .035, .46, .13, 0, .09, 0, 0, .34, -.09, 0)
    a.b("s", 0, .3, .1, .02)
    a.p("a", -.2, .77, -.1, .74, .1, .74, .2, .77, .1, .81, -.1, .81)
    a.b("g", 0, .8, .2, .025)
    a.b("m", 0, .82, .2, .06, .05)
    a.l("m", .02, 0, .87, 0, 1.03)


def seattle(a):
    peak(a, .42, 1.15, .72)
    a.tower("s", -.5, .18, .52, 2, 6)
    a.tower("s", -.7, .16, .38, 2, 4)
    a.tower("s", .4, .16, .36, 2, 4)
    a.tower("s", .6, .16, .28, 2, 3)
    needle(a)


def orca(a):
    a.p("n", -.7, .1, -.62, .36, -.4, .62, -.1, .76, .3, .76, .56, .62, .6, .5, .5, .44, .2, .36, -.05, .24, -.2, .06)
    a.p("n", -.06, .72, -.14, 1.02, .16, .76)
    a.p("w", .58, .49, .5, .44, .2, .36, -.05, .24, -.2, .06, -.32, .06, -.18, .3, .1, .46, .4, .52)
    a.e("w", .36, .64, .08, .035)
    a.p("n", .12, .42, .02, .18, .14, .2, .28, .42)
    for x in (-.8, -.5, -.2, .1, .4):
        a.e("w", x + .1, .02, .16, .09, 0, 180)


def lodge(a, smoke=True):
    a.pine(-.76, 0, .74, "s")
    a.pine(-.52, 0, .94, "s")
    a.pine(.6, 0, .86, "s")
    a.pine(.82, 0, .62, "s")
    a.b("a", .02, 0, .74, .34)
    for y in (.07, .14, .21, .28):
        a.l("s", .01, -.34, y, .38, y)
    a.b("s", .26, .4, .1, .34)
    a.p("m", -.46, .32, -.24, .62, .28, .62, .5, .32)
    a.b("g", -.17, .12, .15, .13)
    a.b("g", .24, .12, .15, .13)
    a.b("k", .03, 0, .13, .24)


def cabin(a):
    a.e("b", -.55, 0, .6, .62, 0, 180)
    a.e("b", .5, 0, .62, .74, 0, 180)
    a.at(.02, 0, .86, lodge)


def bison(a):
    a.p("s", -.62, .3, -.6, .52, -.4, .6, -.2, .68, .04, .88, .2, .9, .34, .8, .44, .62, .5, .3, .3, .22, 0, .3, -.3, .26)
    a.p("a", .0, .84, .2, .9, .34, .8, .5, .64, .66, .56, .7, .4, .62, .24, .5, .1, .42, .24, .26, .2, .1, .3, .02, .5)
    for x in (-.55, -.44, .1, .24):
        a.p("s", x, .34, x + .015, 0, x + .07, 0, x + .1, .34)
    a.l("s", .022, -.62, .5, -.7, .4, -.68, .22)
    a.e("l", .56, .6, .09, .13, -20, 110, line=.035)
    a.e("n", .58, .42, .018)
    for x in (-.86, .84):
        for d in (-.05, 0, .05):
            a.l("l", .016, x, 0, x + d * 1.4, .2)


def antlers(a):
    for k in (1, .86):
        a.e("m", 0, 0, .52 * k, .92 * k, 0, 180, line=.06)
    for i in range(1, 16):
        t = math.pi * i / 16
        c, s = math.cos(t), math.sin(t)
        for turn, q in ((.5, .16), (-.45, .13)):
            a.l("m", .026, .5 * c, .88 * s, .5 * c + q * math.cos(t + turn), .88 * s + q * math.sin(t + turn))
        a.l("m", .022, .46 * c, .8 * s, .46 * c - .12 * math.cos(t + .5), .8 * s - .12 * math.sin(t + .5))
    peak(a, -.74, .56, .7)
    peak(a, .76, .56, .62)
    a.pine(-.12, 0, .34, "s")
    a.pine(.12, 0, .28, "s")


def locomotive(a):
    """A steam locomotive, facing left."""
    a.p("a", -.86, 0, -.6, .2, -.52, .2, -.52, .04)
    a.b("s", .02, .16, 1.1, .08)
    a.b("m", -.18, .24, .7, .27)
    a.e("s", -.53, .375, .05, .15)
    for x in (-.36, -.12, .1):
        a.b("l", x, .24, .025, .27)
    a.b("a", .4, .2, .38, .5)
    a.b("k", .4, .7, .5, .05)
    a.b("g", .36, .44, .18, .16)
    a.p("n", -.45, .5, -.43, .64, -.5, .8, -.29, .8, -.36, .64, -.34, .5)
    a.dome("l", -.14, .5, .14, .12, .02)
    a.dome("l", .08, .5, .12, .1, .02)
    a.e("g", -.55, .56, .055)
    for x, y, q in ((-.36, .88, .09), (-.22, .95, .11), (-.03, 1.0, .12), (.18, 1.02, .1)):
        a.e("w", x, y, q, q * .7)
    for x, q in ((-.42, .09), (-.12, .14), (.17, .14), (.46, .14)):
        a.e("n", x, q, q)
        a.e("a", x, q, q * .7)
        a.e("n", x, q, q * .25)
    a.l("l", .025, -.12, .12, .46, .12)


def barn(a):
    a.p("a", -.52, 0, -.52, .42, -.4, .64, -.16, .8, .08, .64, .2, .42, .2, 0)
    a.l("m", .03, -.56, .4, -.41, .65, -.16, .82, .09, .65, .24, .4)
    a.b("m", -.16, 0, .3, .32)
    a.b("a", -.16, .02, .25, .28)
    a.l("m", .02, -.29, .02, -.03, .3)
    a.l("m", .02, -.29, .3, -.03, .02)
    a.b("g", -.16, .48, .13, .13)
    a.b("m", .44, 0, .27, .78)
    a.dome("s", .44, .78, .27, .13, .05)
    for y in (.15, .3, .45, .6):
        a.b("s", .44, y, .27, .016)
    a.b("m", .74, 0, .2, .54)
    a.dome("s", .74, .54, .2, .1, .04)
    for i in range(9):
        a.b("l", -.92 + i * .055, 0, .022, .16 + .03 * (i % 3), .008)


def grain(a):
    a.b("a", -.12, 0, .4, .7)
    a.p("a", -.32, .7, -.24, .84, 0, .84, .08, .7)
    a.b("a", -.12, .8, .2, .16)
    a.b("s", -.12, .96, .24, .06, 0)
    a.b("m", -.12, .5, .28, .08)
    a.p("a", .08, 0, .08, .36, .4, .24, .4, 0)
    a.b("k", .24, 0, .13, .14)
    a.b("m", .66, 0, .24, .5)
    a.dome("s", .66, .5, .24, .1, .04)
    for i in range(22):
        x = -.95 + i * .09
        h = .13 + .04 * (i * 5 % 3)
        a.l("l", .016, x, 0, x + .015, h)
        a.e("l", x + .015, h, .02, .045)


def ozarks(a):
    a.b("a", .12, .08, .6, .42)
    a.p("s", -.24, .48, .12, .78, .48, .48)
    a.g(.18, .16, .4, .26, 3, 2)
    a.e("m", -.26, .28, .27, line=.045)
    a.e("m", -.26, .28, .17, line=.025)
    for i in range(8):
        t = math.tau * i / 8
        a.l("m", .025, -.26, .28, -.26 + .3 * math.cos(t), .28 + .3 * math.sin(t))
    a.p("l", -.66, .56, -.3, .56, -.3, .61, -.66, .61)
    a.b("s", 0, 0, 1.3, .08)
    a.pine(.7, 0, .8)
    a.pine(-.74, 0, .7)


def sixbridge(a):
    for x in (-.66, 0, .66):
        a.e("a", x, .2, .33, .48, 0, 180, line=.045)
        for i in range(1, 7):
            u = -.33 + .66 * i / 7
            a.l("a", .014, x + u, .2, x + u, .2 + .48 * math.sqrt(1 - (u / .33) ** 2))
    a.b("m", 0, .16, 2, .05)
    for x in (-.99, -.33, .33, .99):
        a.b("s", x, 0, .07, .2)
    a.tower("b", -.3, .18, .9, 2, 8)
    a.tower("b", .1, .2, .8, 2, 7)
    a.tower("b", .4, .18, .7, 2, 6)


def moose(a):
    a.p("s", -.52, .34, -.5, .58, -.3, .64, 0, .64, .16, .74, .3, .72, .3, .5, .16, .36, -.2, .32)
    a.p("s", .2, .7, .34, .8, .46, .82, .7, .64, .7, .54, .6, .52, .44, .6, .34, .5)
    for x in (-.48, -.36, .06, .18):
        a.p("s", x, .4, x + .02, 0, x + .06, 0, x + .1, .4)
    a.p("s", .42, .56, .4, .4, .48, .55)
    a.p("a", .42, .82, .28, .84, .06, .8, -.04, .92, .05, .9, .06, 1.02, .16, .93, .2, 1.04, .28, .94, .36, 1.02, .42, .9)
    a.p("a", .48, .82, .58, .86, .74, .82, .86, .93, .78, .92, .78, 1.03, .69, .95, .65, 1.05, .59, .95, .52, 1.02, .48, .9)
    a.e("n", .48, .74, .014)
    a.pine(-.8, 0, .72)
    a.pine(.86, 0, .56)


def whale(a):
    a.p("s", -.16, 0, -.06, .3, -.05, .56, .05, .56, .06, .3, .16, 0)
    a.two(lambda: a.p("s", 0, .5, 0, .66, -.12, .76, -.36, .92, -.6, .93, -.5, .82, -.36, .66, -.16, .53))
    a.two(lambda: a.p("m", -.08, .6, -.26, .74, -.46, .85, -.33, .68, -.16, .57))
    for i in range(9):
        x = -.8 + .2 * i
        a.e("w", x, 0, .13, .1 if abs(x) > .25 else .2, 0, 180)
    a.two(lambda: [a.e("w", x, y, .025) for x, y in ((-.26, .3), (-.34, .2), (-.22, .42))])


def surfboard(a, x, h, r, tilt=.05):
    a.p(r, *(v for i in range(16) for t in [math.tau * i / 16] for v in (x + .085 * math.cos(t) * h * 1.2 + tilt * math.sin(t) * h, h / 2 + h / 2 * math.sin(t))))
    a.l("m", .016, x - tilt * h * .85, h * .08, x + tilt * h * .85, h * .92)


def diamondhead(a):
    a.p("s", -.95, 0, -.8, .16, -.5, .3, -.3, .46, -.1, .5, .1, .44, .3, .48, .5, .66, .6, .68, .72, .5, .85, .2, .98, 0)
    for x1, y1, x2 in ((.56, .64, .5), (.42, .56, .3), (.2, .43, .1), (-.02, .45, -.1), (-.2, .44, -.36), (.68, .5, .74)):
        a.l("b", .018, x1, y1, x2, .08)
    a.palm(-.62, 0, .94, .14)
    a.palm(-.4, 0, .66, .22)
    surfboard(a, .1, .62, "a")
    surfboard(a, .32, .54, "l", -.05)


def volcano(a, palms=True):
    a.p("s", -.95, 0, -.5, .28, -.24, .62, -.13, .74, .13, .74, .24, .62, .5, .28, .95, 0)
    a.p("a", -.13, .74, -.06, .68, 0, .72, .07, .67, .13, .74)
    a.p("a", -.05, .7, -.09, .52, -.02, .36, -.06, .2, .03, .36, -.01, .5, .04, .7)
    a.p("a", .06, .69, .12, .52, .22, .4, .13, .44, .06, .54)
    for x, y, q in ((0, .84, .1), (.12, .92, .12), (-.1, .94, .11), (.28, 1.0, .11)):
        a.e("w", x, y, q, q * .75)
    if palms:
        a.palm(-.74, 0, .56, .1)
        a.palm(.72, 0, .48, .12)


def azores(a):
    volcano(a, False)
    a.b("m", -.6, 0, .3, .16)
    a.b("a", -.6, .16, .36, .1, .1)
    a.b("m", -.38, 0, .12, .3)
    a.b("a", -.38, .3, .14, .1, 0)
    sail(a, .66, .46)


def napali(a):
    for x, w, h in ((-.7, .6, .66), (.68, .66, .74), (-.32, .6, .96), (.32, .6, .88)):
        a.p("s", x - w / 2, 0, x - w * .24, h * .5, x - w * .06, h * .92, x, h, x + w * .1, h * .8, x + w * .26, h * .46, x + w / 2, 0)
        a.p("b", x, h, x + w * .1, h * .8, x + w * .26, h * .46, x + w / 2, 0, x + w * .2, 0, x + w * .08, h * .5)
        a.p("b", x - w * .06, h * .9, x - w * .1, h * .4, x - w * .24, 0, x - w * .32, 0, x - w * .16, h * .46)
    a.p("s", -.24, 0, -.14, .52, .14, .52, .24, 0)
    a.p("w", -.035, .56, .035, .56, .06, .1, .16, .02, -.16, .02, -.06, .1)
    a.palm(-.66, 0, .56, .12, "a")
    a.palm(.58, 0, .5, .14, "a")


def balloon(a, x, y, q, c="alm"):
    for i, k in enumerate((1, .66, .3)):
        a.e(c[i], x, y, q * k, q)
        a.p(c[i], x - q * k * .97, y - q * .24, x - q * .16 * k, y - q * 1.25, x + q * .16 * k, y - q * 1.25, x + q * k * .97, y - q * .24)
    a.l("s", .012, x - q * .13, y - q * 1.25, x - q * .11, y - q * 1.5)
    a.l("s", .012, x + q * .13, y - q * 1.25, x + q * .11, y - q * 1.5)
    a.b("s", x, y - q * 1.72, q * .3, q * .24)


def balloons(a):
    a.p("b", -1, 0, -.9, .12, -.5, .16, -.2, .24, .2, .26, .6, .2, .9, .1, 1, 0)
    balloon(a, 0, .7, .3)
    balloon(a, -.62, .55, .2, "mal")
    balloon(a, .6, .52, .22, "lma")


def pueblo(a):
    for x, y, w, h, r in ((-.5, 0, .7, .3, "m"), (.44, 0, .84, .34, "m"), (-.24, .28, .66, .24, "a"), (.42, .32, .46, .22, "a"), (0, .5, .42, .22, "m")):
        a.b(r, x, y, w, h)
        a.b("s", x, y + h - .02, w, .025)
        n = max(2, round(w / .16))
        for i in range(n):
            a.b("k", x - w * .4 + w * .8 * i / (n - 1), y + h * .72, .03, .03)
    for x, y in ((-.7, .08), (-.36, .08), (.2, .08), (.66, .1), (-.4, .34), (.5, .37), (0, .54)):
        a.b("g", x, y, .09, .11)
    for x1, y1, x2, y2 in ((-.12, 0, -.02, .44), (.26, .28, .34, .64)):
        for d in (-.03, .03):
            a.l("l", .016, x1 + d, y1, x2 + d, y2)
        for i in range(1, 6):
            u = i / 6
            a.l("l", .012, x1 - .03 + (x2 - x1) * u, y1 + (y2 - y1) * u, x1 + .03 + (x2 - x1) * u, y1 + (y2 - y1) * u)
    cactus(a, -.94, .3)


def pittsburgh(a):
    a.tower("s", -.26, .22, .78, 3, 8)
    a.b("m", .1, 0, .28, .7)                      # the glass castle
    a.g(.1, .04, .24, .64, 4, 7)
    for x in (-.02, .06, .14, .22):
        a.b("l", x, .7, .06, .17 if .0 < x < .2 else .12, 0)
    a.tower("s", .42, .2, .5, 3, 5)
    a.hang("a", .035, -.52, .58, .52, .58, .22, .15, 10)
    a.two(lambda: a.hang("a", .035, -1, .2, -.52, .58, .32, .15, 5))
    a.b("a", 0, .1, 2, .06)
    a.two(lambda: (a.b("a", -.52, 0, .08, .62), a.b("s", -.52, 0, .16, .1)))


def coveredbridge(a):
    a.b("a", 0, .2, 1.1, .34)
    a.p("s", -.62, .52, -.5, .72, .5, .72, .62, .52)
    for i in range(8):
        a.b("k", -.46 + i * .13, .4, .08, .08)
    a.b("m", -.5, .2, .13, .34)
    a.b("s", 0, .15, 1.3, .06)
    for x in (-.56, 0, .56):
        a.b("m", x, 0, .13, .17, .1)
    a.pine(-.8, 0, .8)
    a.pine(.78, 0, .7)


def niagara(a):
    a.p("s", -.96, 0, -.96, .74, -.6, .78, -.5, .7, .5, .7, .62, .78, .96, .74, .96, 0)
    a.p("w", -.66, .06, -.66, .74, -.5, .68, -.3, .62, 0, .6, .3, .62, .5, .68, .66, .74, .66, .06)
    for i in range(13):
        x = -.6 + i * .1
        a.l("s", .008 + .007 * (i % 2), x, .7 - .1 * math.cos(x * 2.2), x, .16 + .13 * (i * 3 % 4))
    for i in range(7):
        a.e("w", -.72 + i * .24, .06, .17, .14 + .05 * (i % 2))
    a.pine(-.82, .72, .3)
    a.pine(.8, .72, .34)
    a.b("a", .05, .03, .26, .05, .32)             # the tour boat
    a.b("m", .05, .08, .18, .06)


def whitechurch(a):
    a.b("m", .16, 0, .6, .34)
    a.p("s", -.2, .34, -.02, .54, .46, .54, .56, .34)
    a.g(.22, .08, .42, .2, 4, 1)
    a.b("m", -.2, 0, .26, .58)
    a.b("m", -.2, .58, .19, .12)
    a.b("k", -.2, .6, .07, .08)
    a.b("a", -.2, .7, .19, .3, 0)
    a.l("l", .014, -.2, .96, -.2, 1.05)
    a.b("a", -.2, 0, .1, .18)
    a.e("g", -.2, .4, .05)
    for x, k, r in ((-.68, .8, "a"), (.7, .9, "a"), (.9, .6, "l"), (-.9, .55, "l")):
        a.b("s", x, 0, .05, .3 * k)
        a.e(r, x, .48 * k, .2 * k, .26 * k)


def anchor(a):
    a.l("a", .075, 0, .1, 0, .8)
    a.e("a", 0, .87, .075, line=.045)
    a.l("a", .06, -.22, .68, .22, .68)
    a.e("a", 0, .42, .37, .38, 195, 345, line=.075)
    a.two(lambda: a.p("a", -.46, .32, -.35, .5, -.25, .28))
    sail(a, -.72, .56)
    sail(a, .72, .66)


def monticello(a):
    a.b("m", 0, .06, 1.3, .32)
    a.b("s", 0, .37, 1.36, .035)
    a.g(0, .12, 1.22, .2, 10, 1)
    a.b("m", 0, .06, .5, .4)
    a.b("a", 0, .44, .58, .13, 0)
    for x in (-.2, -.07, .07, .2):
        a.b("l", x, .06, .045, .36)
    a.b("s", 0, 0, 1.44, .06)
    a.b("m", 0, .5, .36, .1)
    a.e("a", 0, .6, .22, .2, 0, 180)
    a.b("s", 0, .8, .06, .06)
    a.two(lambda: (a.b("s", -.74, 0, .05, .24), a.e("s", -.74, .4, .16, .22)))


def battleship(a):
    a.p("s", -.96, .22, -.84, .04, .76, .04, .9, .24, .4, .2, -.5, .2)
    a.b("m", .02, .2, .56, .14)
    a.b("m", .02, .34, .34, .12)
    a.b("m", -.02, .46, .16, .18)
    a.b("s", -.02, .64, .22, .04)
    a.l("s", .025, -.02, .68, -.02, .98)
    a.b("s", -.02, .8, .16, .02)
    a.b("a", .18, .44, .1, .2)
    for x, f in ((-.46, -1), (.46, 1), (-.27, -1)):
        y = .2 if x != -.27 else .3
        a.b("m", x, y, .16, .09, .12)
        a.l("m", .026, x, y + .06, x + f * .28, y + .13)
    a.g(.02, .37, .3, .06, 5, 1)
    a.flag("a", .86, .22, .26, .14)


def pier(a):
    a.b("s", 0, .16, 1.9, .045)
    for i in range(12):
        a.b("s", -.88 + i * .16, 0, .03, .18)
    a.wheel(.34, .64, .34)
    a.b("m", -.42, .2, .5, .16)
    a.p("a", -.72, .36, -.42, .54, -.12, .36)
    a.dome("l", -.42, .5, .16, .1, .08)
    a.g(-.42, .23, .44, .1, 5, 1)
    a.flag("a", -.8, .2, .34)


def twinspires(a):
    a.b("m", 0, .1, 1.7, .3)
    a.g(0, .14, 1.6, .18, 14, 1)
    a.p("s", -.88, .4, -.8, .5, .8, .5, .88, .4)
    a.two(lambda: (a.b("m", -.26, .4, .17, .2), a.b("k", -.26, .44, .07, .1), a.b("s", -.26, .59, .2, .025), a.b("a", -.26, .61, .17, .38, 0)))
    a.b("s", 0, 0, 1.8, .1)
    a.flag("a", 0, .6, .3, .14)
    a.b("m", 0, .4, .34, .14, .2)


def horse(a):
    a.p("a", -.3, 0, -.24, .3, -.1, .56, .02, .82, .14, .92, .3, .86, .5, .62, .62, .46, .6, .36, .52, .33, .34, .44, .2, .46, .22, .24, .3, 0)
    a.p("a", .08, .86, .1, 1.04, .2, .9)
    a.p("s", .1, .94, -.04, .88, -.16, .66, -.28, .42, -.4, .1, -.24, .2, -.12, .52, .02, .8)
    a.e("n", .27, .74, .022)
    a.e("n", .56, .43, .016)
    a.l("l", .022, .4, .7, .34, .46)
    a.l("l", .022, .36, .58, .18, .5, .12, .3)
    for y in (.12, .24):
        for x1, x2 in ((-.98, -.44), (.36, .98)):
            a.b("m", (x1 + x2) / 2, y, x2 - x1, .04)
    for x in (-.9, -.56, .5, .86):
        a.b("m", x, 0, .05, .34)


def sunsphere(a):
    a.two(lambda: a.l("m", .03, -.1, 0, -.05, .66))
    a.b("m", 0, 0, .06, .66)
    for y in (.2, .4, .6):
        a.b("m", 0, y, .2 - y * .14, .02)
    a.e("l", 0, .8, .2)
    a.e("a", 0, .8, .2, .2, -80, 80)
    for d in (-.1, 0, .1):
        a.l("s", .01, -math.sqrt(.04 - d * d), .8 + d, math.sqrt(.04 - d * d), .8 + d)
    a.b("a", 0, .59, .2, .04)
    a.e("b", -.6, 0, .4, .4, 0, 180)
    a.e("b", .6, 0, .4, .46, 0, 180)
    a.pine(-.44, 0, .4, "s")
    a.pine(.46, 0, .46, "s")


def millstar(a):
    a.p("s", -.95, 0, -.6, .34, -.2, .52, .2, .54, .6, .32, .95, 0)
    a.two(lambda: a.l("s", .02, -.1, .4, -.08, .7))
    star(a, "g", 0, .72, .32)
    star(a, "a", 0, .72, .24)
    star(a, "g", 0, .72, .14)
    for x, h in ((-.6, .34), (-.38, .3), (.4, .3), (.64, .36)):
        a.pine(x, 0, h)


def falls(a):
    a.p("s", -.9, 0, -.8, .3, -.5, .36, -.4, .2, .4, .2, .5, .36, .8, .32, .9, 0)
    a.p("w", -.42, 0, -.4, .2, -.24, .28, .1, .24, .4, .2, .44, 0)
    for i in range(7):
        a.l("s", .01, -.33 + i * .11, .2, -.35 + i * .115, .02 + .05 * (i * 3 % 4) / 2)
    a.l("a", .03, -.86, .34, 0, .42, .86, .34)
    a.hang("a", .02, -.62, .86, .62, .72, .48, .4, 9)
    a.l("a", .04, -.7, .32, -.62, .88)
    a.l("a", .04, .7, .32, .62, .74)
    for x, h in ((-.88, .7), (.88, .74), (-.36, .0)):
        h and a.pine(x, .1, h)


def palmetto(a):
    a.b("s", 0, 0, .11, .6, .08)
    for deg in range(-20, 201, 20):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        a.p("a", 0 - s * .05, .66 + c * .05, .3 * c - s * .05, .66 + .28 * s + c * .05, .4 * c, .62 + .36 * s, .3 * c + s * .05, .66 + .28 * s - c * .05, s * .05, .66 - c * .05)
    a.p("l", *(v for i in range(11) for t in [math.radians(70 + i * 22)] for v in (-.66 + .16 * math.cos(t), .8 + .16 * math.sin(t))), *(v for i in range(9) for t in [math.radians(275 - i * 23)] for v in (-.6 + .13 * math.cos(t), .83 + .13 * math.sin(t))))
    a.at(.66, 0, .5, capitol)


def ravenel(a):
    for x in (-.42, .42):
        a.cables("m", .009, x, .84, .4, .5, 9, .24)
        a.p("a", x - .09, 0, x - .13, .24, x, 1, x + .13, .24, x + .09, 0, x + .05, 0, x + .085, .24, x, .8, x - .085, .24, x - .05, 0)
    a.b("s", 0, .2, 1.98, .045)
    sail(a, 0, .22)


def golf(a):
    a.p("m", -.95, 0, -.6, .13, 0, .18, .5, .13, .95, 0)
    a.l("s", .022, .02, .14, .02, 1)
    a.p("a", .02, 1, .42, .87, .02, .74)
    a.e("k", .02, .14, .06, .02)
    a.e("l", -.26, .18, .05)
    a.e("l", .42, .06, .22, .04)
    for x, h in ((-.78, .72), (-.56, .54), (.8, .74), (.6, .5)):
        a.pine(x, .05, h, "s")
    for i in range(6):
        a.e("a", -.92 + i * .075, .08, .05)
        a.e("a", .56 + i * .075, .06, .05)


def ironworks(a):
    for x in (-.62, -.4):
        a.b("s", x, 0, .1, .92, .07)
        a.b("a", x, .86, .09, .03)
    a.b("m", .1, 0, .34, .34, .4)
    a.b("m", .1, .34, .4, .4, .2)
    a.b("s", .1, .74, .28, .05)
    a.b("a", .1, .06, .12, .13)
    a.e("g", .1, .06, .12, .05)
    a.l("s", .06, .2, .7, .5, .56, .5, 0)
    a.e("s", .66, .5, .12, .1, 0, 180)
    a.b("s", .66, 0, .24, .5)
    a.l("s", .03, -.24, 0, .02, .78)
    a.p("a", .02, .8, .0, .96, .08, .9, .12, 1.03, .16, .9, .22, .94, .18, .8)
    for x, y, q in ((-.6, .98, .08), (-.46, 1.02, .1), (-.3, 1.05, .09)):
        a.e("w", x, y, q, q * .7)


def columns(a):
    a.b("s", 0, 0, 1.24, .06)
    a.b("s", 0, .06, 1.06, .52)
    a.g(0, .1, .96, .42, 5, 2)
    for i in range(6):
        a.b("m", -.52 + i * .208, .06, .065, .54)
    a.b("m", 0, .58, 1.2, .07)
    a.b("a", 0, .65, 1.2, .22, 0)
    a.b("m", 0, .32, 1.06, .03)
    a.two(lambda: (a.b("s", -.82, 0, .06, .3), a.e("m", -.82, .46, .2, .25), [a.e("l", -.82 + u, .46 + v, .032) for u, v in ((-.08, .06), (.07, .1), (0, -.05), (-.1, -.1), (.1, -.08))]))


# ---------- Canada, Mexico, the Caribbean, Central and South America
def toronto(a):
    a.b("m", 0, 0, .15, .6, .05)
    a.p("a", -.1, .62, -.06, .58, .06, .58, .1, .62, .08, .67, -.08, .67)
    a.b("g", 0, .625, .17, .02)
    a.b("m", 0, .66, .04, .16)
    a.b("a", 0, .81, .06, .02)
    a.l("m", .018, 0, .82, 0, 1.06)
    for x, w, h in ((-.62, .2, .46), (-.4, .17, .58), (.62, .2, .54), (.82, .16, .4)):
        a.tower("s", x, w, h, 2, 6)
    a.b("m", .3, 0, .42, .15)
    a.e("m", .3, .15, .21, .13, 0, 180)
    for d in (-.1, .02):
        a.e("s", .3 + d, .15, .1, .12, 20, 170, line=.012)


def montreal(a):
    a.e("m", 0, .48, .5, .48, -65, 245)
    for i in range(-3, 4):
        y = .48 + i * .135
        w = .5 * math.sqrt(max(0, 1 - ((y - .48) / .48) ** 2))
        a.l("k", .012, -w, y, w, y)
        for j in range(-4, 5):
            u, v = (j + .5 * (i % 2)) / 4.5, (j + .5 + .5 * (i % 2)) / 4.5
            y2 = y + .135
            w2 = .5 * math.sqrt(max(0, 1 - ((y2 - .48) / .48) ** 2)) if y2 < .96 else 0
            if abs(v) < 1 and w2:
                a.l("k", .009, u * w, y, v * w2, y2)
                a.l("k", .009, (u + 1 / 4.5) * w, y, v * w2, y2)
    a.b("s", 0, 0, .7, .06)
    a.b("a", 0, .06, .26, .22)
    for x, k in ((-.74, .7), (.74, .8)):
        a.b("s", x, 0, .05, .3 * k)
        a.e("a", x, .5 * k, .2 * k, .26 * k)


def clocktower(a, x, w, h, roof, r="m", top="a"):
    a.b(r, x, 0, w, h)
    a.b("s", x, h, w * 1.16, .03)
    a.e("l", x, h - w * .62, w * .36)
    a.l("k", .014, x, h - w * .4, x, h - w * .62, x + w * .18, h - w * .62)
    a.b(top, x, h + .03, w, roof, 0)
    a.b("k", x, h * .3, w * .3, h * .26)


def ottawa(a):
    a.b("m", 0, 0, 1.6, .3)
    a.g(0, .06, 1.5, .18, 15, 1)
    a.p("a", -.82, .3, -.76, .42, .76, .42, .82, .3)
    a.two(lambda: (a.b("m", -.66, 0, .2, .38), a.b("a", -.66, .38, .24, .18, .08), a.b("m", -.3, 0, .14, .36), a.b("a", -.3, .36, .16, .16, 0)))
    clocktower(a, 0, .19, .7, .2)
    a.l("a", .014, 0, .9, 0, 1.06)
    a.p("a", 0, 1.06, .14, 1.05, .14, .98, 0, .98)


def frontenac(a):
    a.p("s", -.98, 0, -.9, .14, .9, .14, .98, 0)
    a.b("m", 0, .12, 1.3, .3)
    a.p("a", -.7, .42, -.62, .58, .62, .58, .7, .42)
    a.b("m", .04, .12, .32, .56)
    a.b("a", .04, .68, .36, .26, .16)
    a.two(lambda: (a.b("m", -.62, .12, .2, .4), a.b("a", -.62, .52, .25, .26, 0), a.b("m", -.32, .12, .15, .42), a.b("a", -.32, .54, .19, .2, 0)))
    a.g(0, .16, 1.24, .24, 13, 2)
    a.g(.04, .46, .26, .2, 4, 2)
    for x in (-.02, .1):
        a.b("k", x, .72, .04, .06)
    a.l("a", .014, .04, .94, .04, 1.04)


def vancouver(a):
    peak(a, -.6, .8, .7)
    peak(a, .1, .9, .9)
    peak(a, .7, .7, .66)
    a.b("s", 0, 0, 1.6, .1)
    a.b("m", 0, .1, 1.46, .1)
    a.g(0, .12, 1.4, .06, 12, 1)
    for i in range(5):
        x = -.56 + i * .28
        a.p("m", x - .14, .2, x - .04, .32, x, .54, x + .04, .32, x + .14, .2)
        a.l("a", .014, x, .5, x, .6)


def calgary(a):
    a.b("m", -.42, 0, .1, .7, .07)
    a.p("a", -.58, .72, -.5, .66, -.34, .66, -.26, .72, -.34, .8, -.5, .8)
    a.b("g", -.42, .72, .3, .03)
    a.l("a", .022, -.42, .8, -.42, 1)
    a.tower("s", -.74, .2, .46, 2, 5)
    a.tower("s", -.14, .2, .56, 2, 6)
    a.at(.4, .06, 1, lambda a: (a.p("l", -.52, .2, -.44, .08, 0, .0, .44, .08, .52, .2, .34, .14, -.34, .14), a.p("l", -.26, .1, -.22, .4, -.12, .47, 0, .41, .12, .47, .22, .4, .26, .1), a.b("a", 0, .11, .5, .07, .48)))


def angel(a):
    a.b("s", 0, 0, .8, .06)
    a.b("s", 0, .06, .56, .06)
    a.b("m", 0, .12, .28, .12)
    a.b("m", 0, .24, .1, .42, .08)
    a.b("s", 0, .66, .17, .05)
    a.two(lambda: a.p("l", -.02, .82, -.2, 1.02, -.24, .9, -.18, .8, -.02, .76))
    a.p("l", -.055, .71, -.03, .84, .03, .84, .055, .71)
    a.e("l", 0, .87, .028)
    a.l("l", .022, .02, .84, .09, .98)
    a.e("l", .1, 1.0, .03, line=.014)
    for x, w, h in ((-.62, .2, .56), (-.4, .16, .4), (.42, .18, .5), (.66, .2, .64)):
        a.tower("s", x, w, h, 2, 6)
    a.two(lambda: a.b("a", -.34, .06, .08, .14))


def mayan(a):
    for i in range(7):
        a.b("ms"[i % 2], 0, i * .1, 1.36 - i * .15, .1)
    a.b("m", 0, .7, .32, .17)
    a.b("s", 0, .85, .37, .035)
    a.b("k", 0, .7, .1, .11)
    a.b("l", 0, 0, .28, .7, .2)
    for i in range(9):
        a.l("k", .012, -.12, .04 + i * .073, .12, .04 + i * .073)
    a.palm(-.78, 0, .62, .08, "a")
    a.palm(.76, 0, .54, .1, "a")


def twospires(a):
    a.b("m", 0, 0, .8, .4)
    a.p("m", -.16, .4, 0, .56, .16, .4)
    a.two(lambda: (a.b("m", -.32, 0, .22, .56), a.b("k", -.32, .42, .08, .11), a.b("s", -.32, .55, .26, .03), a.b("l", -.32, .58, .22, .36, 0), a.l("l", .016, -.32, .9, -.32, 1.02)))
    a.b("k", 0, 0, .15, .2)
    a.e("k", 0, .2, .075, .07, 0, 180)
    a.e("g", 0, .38, .055)
    a.dome("a", .62, .3, .3, .2)
    a.b("m", .62, 0, .34, .3)
    a.g(.62, .08, .3, .16, 3, 1)
    a.p("s", -.9, 0, -.84, .2, -.8, .04, -.74, .28, -.7, .05, -.62, .24, -.6, 0)   # agave


def saddle(a):
    a.p("a", -.98, 0, -.7, .3, -.46, .74, -.34, .9, -.22, .7, -.06, .58, .06, .62, .18, .96, .28, .92, .44, .6, .7, .32, .98, 0)
    a.p("s", .18, .96, .28, .92, .44, .6, .7, .32, .98, 0, .3, 0, .2, .5)
    a.p("s", -.34, .9, -.22, .7, -.06, .58, -.12, .2, -.26, .5)
    for x, w, h in ((-.5, .16, .34), (-.3, .14, .26), (.16, .13, .46), (.36, .16, .3)):
        a.tower("m", x, w, h, 2, 4)


def landsend(a):
    a.p("a", -.9, 0, -.84, .4, -.66, .74, -.46, .82, -.3, .7, -.1, .66, .1, .74, .24, .6, .36, .34, .42, 0, .2, 0, .16, .24, .04, .42, -.12, .44, -.24, .3, -.28, 0)
    a.p("s", .1, .74, .24, .6, .36, .34, .42, 0, .3, 0, .26, .3, .14, .52)
    a.p("s", -.46, .82, -.3, .7, -.4, .4, -.36, 0, -.56, 0, -.54, .4)
    a.p("a", .56, 0, .62, .34, .72, .5, .8, .3, .86, 0)
    a.p("s", .72, .5, .8, .3, .86, 0, .74, 0)
    sail(a, -.02, .3)


def vallarta(a):
    a.b("m", 0, 0, .5, .4)
    a.b("m", 0, .4, .24, .26)
    a.b("k", 0, .45, .09, .13)
    a.b("s", 0, .64, .28, .03)
    a.e("s", 0, .67, .1, .07, 0, 180)
    for x in (-.12, -.04, .04, .12):
        a.l("l", .022, x, .74, x * .5, .92)
    a.b("l", 0, .72, .28, .04)
    a.e("l", 0, .94, .045)
    a.l("l", .016, 0, .96, 0, 1.05)
    a.b("k", 0, 0, .14, .2)
    a.e("k", 0, .2, .07, .06, 0, 180)
    a.two(lambda: (a.b("a", -.42, 0, .32, .28), a.b("s", -.42, .28, .38, .06), a.g(-.42, .06, .28, .16, 2, 1)))
    a.palm(-.76, 0, .82, .08, "a")
    a.palm(.74, 0, .64, .12, "a")


def garita(a):
    a.p("s", -.95, 0, -.95, .3, -.3, .34, -.22, .2, .24, .2, .3, .34, .95, .3, .95, 0)
    a.p("m", -.2, .34, -.1, .16, .0, .1, .1, .16, .2, .34)
    a.b("m", 0, .32, .42, .38)
    a.b("s", 0, .69, .5, .04)
    a.e("m", 0, .73, .21, .19, 0, 180)
    a.b("s", 0, .91, .07, .05)
    a.e("s", 0, .97, .035)
    a.b("k", 0, .44, .07, .18)
    a.two(lambda: a.b("k", -.15, .44, .035, .18))
    a.flag("a", -.6, .3, .56, .24)
    a.palm(.68, .26, .52, .1, "a")


def flamingo(a):
    a.l("s", .022, .02, 0, .02, .42)
    a.l("s", .022, .02, .42, .16, .26, .04, .2)
    a.e("a", -.02, .54, .23, .14)
    a.p("a", -.2, .6, -.42, .46, -.12, .44)
    a.l("a", .055, .16, .56, .26, .66, .24, .78, .13, .84, .12, .94, .2, .98, .27, .94)
    a.e("a", .25, .95, .055, .045)
    a.p("n", .28, .97, .37, .88, .34, .82, .29, .9)
    a.e("n", .25, .96, .01)
    a.e("l", -.06, .56, .13, .06, 190, 350, line=.022)
    a.at(-.55, 0, .62, lambda a: (a.l("s", .03, 0, 0, 0, .42), a.e("a", 0, .54, .23, .14), a.p("a", .2, .6, .42, .46, .12, .44),
                                  a.l("a", .055, -.16, .56, -.26, .66, -.24, .78, -.13, .84, -.12, .94, -.2, .98, -.27, .94), a.p("n", -.26, .98, -.37, .88, -.34, .82, -.28, .9)))
    a.palm(.66, 0, .74, .1)


def turtle(a):
    a.p("m", -.3, .4, -.62, .74, -.7, .92, -.44, .82, -.1, .56)
    a.p("m", .26, .5, .3, .9, .2, 1.02, .06, .84, .02, .6)
    a.p("m", -.34, .24, -.62, .1, -.58, .02, -.24, .14)
    a.e("s", 0, .38, .42, .26)
    a.e("a", 0, .4, .37, .22)
    for x, y in ((0, .42), (-.18, .4), (.18, .42), (-.08, .54), (.09, .55), (-.08, .28), (.1, .3)):
        a.e("l", x, y, .066, .05)
    a.e("m", .54, .5, .14, .1)
    a.e("n", .59, .53, .018)
    a.p("m", .32, .24, .56, .1, .5, .04, .2, .16)
    for x, y in ((.8, .3), (.86, .5), (.76, .66)):
        a.e("l", x, y, .035, line=.012)


def jamaica(a):
    a.p("s", -.8, 0, -.7, .36, -.46, .66, -.3, .8, .3, .8, .5, .62, .7, .34, .8, 0)
    for i, (x, w) in enumerate(((.02, .3), (-.05, .4), (.05, .5), (-.02, .64))):
        y = .62 - i * .2
        a.p("w", x - w / 2, y, x - w * .46, y + .18, x + w * .46, y + .18, x + w / 2, y)
        a.e("w", x, y, w * .58, .04)
        for j in range(3 + i):
            u = x - w * .36 + w * .72 * j / (2 + i)
            a.l("s", .012, u, y + .15, u, y + .05)
    a.palm(-.66, 0, .98, .06, "a")
    a.palm(.6, 0, .9, .1, "a")
    a.palm(.8, 0, .6, .04, "a")


def hut(a):
    for x in (-.32, -.12, .12, .32):
        a.b("s", x, 0, .035, .4)
    a.p("l", -.48, .36, -.2, .62, 0, .82, .2, .62, .48, .36)
    for i in range(9):
        a.l("s", .01, 0, .78, -.42 + .105 * i, .37)
    a.b("a", 0, 0, .5, .16)
    a.b("m", 0, .15, .56, .035)
    a.palm(-.74, 0, .92, .1)
    a.palm(.66, 0, .8, .16)


def havana(a):
    a.at(-.2, 0, .98, capitol)
    a.palm(.72, 0, .84, .05, "s")
    car(a, .3, 0, 1.05)


def dividivi(a):
    a.p("s", -.5, 0, -.42, .26, -.3, .48, -.1, .62, .3, .72, .3, .68, -.04, .54, -.2, .4, -.28, .2, -.3, 0)
    a.l("s", .035, -.16, .5, .16, .52)
    for x, y, w in ((-.08, .74, .2), (.16, .82, .28), (.46, .84, .3), (.7, .78, .24), (.34, .7, .3), (.24, .57, .22)):
        a.p("a", x - w, y - .03, x - w * .6, y + .06, x, y + .1, x + w * .6, y + .06, x + w * 1.1, y + .02, x + w * .5, y - .03, x - w * .3, y - .06)
    a.b("s", -.72, 0, .035, .3)
    a.p("l", -.94, .3, -.72, .46, -.5, .3)


def gable(a, x, w, h, r, kind=0):
    a.b(r, x, 0, w, h)
    if kind == 0:
        a.p(r, x - w / 2, h, x - w / 2, h + w * .2, x - w * .32, h + w * .2, x - w * .32, h + w * .45, x - w * .15, h + w * .45, x - w * .15, h + w * .68, x + w * .15, h + w * .68, x + w * .15, h + w * .45, x + w * .32, h + w * .45, x + w * .32, h + w * .2, x + w / 2, h + w * .2, x + w / 2, h)
    elif kind == 1:
        a.p(r, x - w / 2, h, x - w * .4, h + w * .16, x - w * .2, h + w * .3, x - w * .16, h + w * .6, x + w * .16, h + w * .6, x + w * .2, h + w * .3, x + w * .4, h + w * .16, x + w / 2, h)
    else:
        a.b(r, x, h, w, w * .7, 0)
    a.g(x, h * .24, w * .84, h * .72, 2 if w < .2 else 3, 3)
    a.b("k", x, 0, w * .24, h * .16)
    a.b("g", x, h + w * .1, w * .16, w * .18)


def gables(a):
    for i, (x, h) in enumerate(((-.72, .5), (-.43, .66), (-.13, .54), (.17, .72), (.46, .56), (.74, .5))):
        gable(a, x, .27, h, "amlsam"[i], (1, 0, 1, 2, 1, 0)[i])


def bermuda(a):
    a.b("a", .1, 0, .8, .34)
    for i in range(4):
        a.b("m", .1, .34 + i * .055, .88 - i * .17, .055)
    a.g(.1, .08, .7, .2, 5, 1)
    a.b("a", .46, .3, .1, .3)
    a.b("m", .46, .6, .13, .05)
    a.at(-.5, 0, 1, lambda a: (a.b("m", 0, 0, .22, .76, .14), a.b("s", 0, .76, .22, .03), a.b("g", 0, .79, .12, .1), a.e("a", 0, .89, .08, .08, 0, 180), a.g(0, .1, .06, .6, 1, 4)))
    a.palm(.82, 0, .62, .06, "s")


def sugarmill(a):
    a.b("m", 0, 0, .44, .64, .27)
    a.b("k", 0, 0, .13, .2)
    a.b("k", 0, .36, .08, .1)
    a.b("s", 0, .62, .32, .14, .06)
    for d in (35, 125, 215, 305):
        c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
        a.l("s", .022, 0, .68, .42 * c, .68 + .42 * s)
        a.p("a", .1 * c, .68 + .1 * s, .42 * c, .68 + .42 * s, .42 * c - .1 * s, .68 + .42 * s + .1 * c, .1 * c - .1 * s, .68 + .1 * s + .1 * c)
    a.palm(-.72, 0, .72, .08)
    a.palm(.72, 0, .6, .12)


def pitons(a):
    a.p("m", -.86, 0, -.66, .3, -.5, .76, -.4, .96, -.3, .86, -.16, .4, .06, .14, .14, 0)
    a.p("m", -.02, 0, .16, .26, .34, .64, .46, .8, .58, .68, .74, .3, .94, 0)
    a.p("s", -.4, .96, -.3, .86, -.16, .4, .06, .14, .1, 0, -.3, 0, -.36, .5)
    a.p("s", .46, .8, .58, .68, .74, .3, .94, 0, .5, 0, .46, .4)
    sail(a, .0, .4, "l", "a")
    a.palm(-.84, 0, .46, .1, "a")


def steeldrum(a):
    a.two(lambda: (a.l("s", .03, -.4, 0, -.34, .62), a.l("s", .03, -.24, 0, -.34, .5)))
    a.p("a", -.4, .6, -.36, .36, .36, .36, .4, .6)
    a.e("m", 0, .6, .4, .13)
    a.e("s", 0, .6, .33, .095)
    for x, y in ((-.18, .6), (.18, .6), (0, .65), (0, .55), (-.1, .57), (.1, .635)):
        a.e("l", x, y, .06, .024)
    a.l("l", .025, -.12, .66, -.34, .98)
    a.l("l", .025, .14, .66, .34, .94)
    a.e("a", -.12, .66, .035)
    a.e("a", .14, .66, .035)
    a.palm(-.76, 0, .8, .08)
    a.palm(.74, 0, .68, .1)


def antigua(a):
    a.p("b", -.9, 0, -.24, .78, -.1, .84, .06, .78, .8, 0)
    a.p("l", -.6, 0, -.6, .56, .6, .56, .6, 0, .36, 0, .36, .2, .24, .34, 0, .39, -.24, .34, -.36, .2, -.36, 0)
    a.b("m", 0, .53, 1.26, .045)
    a.b("l", 0, .57, .3, .2)
    a.e("m", 0, .67, .07)
    a.l("k", .012, 0, .71, 0, .67, .03, .67)
    a.b("m", 0, .77, .34, .035)
    a.e("l", 0, .8, .12, .1, 0, 180)
    a.l("s", .014, 0, .9, 0, 1)
    a.two(lambda: (a.b("a", -.78, 0, .34, .4), a.b("s", -.78, .4, .4, .05), a.b("k", -.78, .1, .12, .16)))


def toucan(a):
    a.p("b", -.96, 0, -.3, .7, -.16, .7, .5, 0)
    a.e("w", -.2, .78, .07, .05)
    a.l("s", .05, -.1, .2, .9, .26)
    a.p("n", .02, .22, .06, .5, .16, .72, .32, .82, .46, .72, .5, .5, .4, .28, .24, .22)
    a.p("n", .06, .3, -.04, .02, .06, .0, .16, .26)
    a.e("l", .4, .62, .1, .13)
    a.e("n", .36, .8, .12, .1)
    a.p("a", .42, .88, .62, .9, .8, .82, .86, .66, .78, .7, .6, .74, .44, .74)
    a.p("l", .44, .79, .62, .81, .8, .74, .86, .66, .78, .7, .6, .74, .44, .74)
    a.e("w", .37, .83, .035)
    a.e("n", .375, .83, .016)
    for x, y in ((.66, .24), (.8, .25), (-.02, .2)):
        a.p("s", x, y, x + .04, y + .13, x + .2, y + .16, x + .12, y + .03)


def panama(a):
    a.two(lambda: (a.b("s", -.84, 0, .3, .3), a.b("m", -.84, .3, .3, .04)))
    a.p("a", -.6, .28, -.5, .06, .5, .06, .62, .3)
    cols = "mlsamlasml"
    for i in range(8):
        for j in range(3 if 0 < i < 6 else 2):
            a.b(cols[(i * 3 + j) % 10], -.42 + i * .105, .28 + j * .09, .098, .085)
    a.b("m", .48, .28, .13, .36)
    a.g(.48, .5, .12, .1, 3, 1)
    a.b("a", .5, .64, .08, .1)
    a.at(-.72, .34, .62, lambda a: (a.b("b", 0, 0, .2, .9, .14), a.g(0, .05, .13, .8, 2, 8)))
    a.b("b", .78, .34, .14, .4)
    a.g(.78, .37, .12, .34, 2, 4)


def monserrate(a):
    a.p("s", -.98, 0, -.6, .3, -.3, .5, .3, .5, .6, .28, .98, 0)
    a.p("b", -.98, 0, -.7, .5, -.5, .56, -.2, .2)
    a.b("m", .02, .48, .5, .2)
    a.p("a", -.26, .68, -.18, .78, .22, .78, .3, .68)
    a.b("m", -.2, .48, .16, .34)
    a.b("a", -.2, .82, .18, .14, 0)
    a.l("l", .014, -.2, .95, -.2, 1.04)
    a.b("k", -.2, .7, .06, .08)
    a.g(.1, .54, .3, .1, 3, 1)
    a.l("l", .014, .3, .56, .95, .12)
    cabin_car(a, .62, .2, .5)
    a.pine(-.56, .16, .3)
    a.pine(-.4, .06, .28)


def cartagena(a):
    a.b("l", 0, 0, 1.5, .32)
    a.b("m", 0, .3, 1.54, .04)
    for x in (-.44, 0, .44):
        a.b("k", x, 0, .17, .17)
        a.e("k", x, .17, .085, .07, 0, 180)
    a.b("l", 0, .32, .3, .24)
    a.b("m", 0, .55, .34, .03)
    a.b("l", 0, .58, .22, .15)
    a.e("m", 0, .655, .06)
    a.l("k", .012, 0, .69, 0, .655, .03, .655)
    a.b("m", 0, .73, .26, .03)
    a.b("a", 0, .76, .2, .24, 0)
    a.palm(-.62, .3, .5, .06, "s")
    a.palm(.6, .3, .46, .1, "s")


def equator(a):
    a.b("s", 0, 0, .9, .07)
    a.b("m", 0, .07, .46, .56, .34)
    a.two(lambda: a.b("s", -.17, .07, .05, .56))
    a.b("k", 0, .07, .1, .16)
    a.b("s", 0, .63, .42, .04)
    a.e("a", 0, .81, .16)
    a.l("l", .022, -.16, .81, .16, .81)
    a.e("l", 0, .81, .07, .16, line=.014)
    a.b("l", 0, 0, .035, .09)
    peak(a, -.68, .6, .7)
    peak(a, .7, .56, .6)


def llama(a, x, k, flip=1):
    a.at(x, 0, k, lambda a: (a.p("w", -.3, .3, -.32, .5, -.2, .58, .08, .56, .14, .8, .12, .92, .16, 1.0, .19, .93, .23, 1.0, .25, .92, .38, .88, .38, .82, .26, .78, .26, .5, .2, .32),
                             [a.b("w", u, 0, .055, .34) for u in (-.26, -.16, .08, .17)], a.b("a", -.08, .42, .2, .15), a.e("n", .27, .89, .014)), flip)


def machu(a):
    a.p("s", -.1, 0, .06, .5, .2, .84, .3, 1, .42, .86, .54, .5, .8, .2, .96, 0)
    a.p("b", .3, 1, .42, .86, .54, .5, .8, .2, .96, 0, .46, 0, .36, .5)
    for i in range(5):
        a.b("ls"[i % 2], -.36 + i * .05, i * .07, 1.24 - i * .19, .07)
    for x in (-.5, -.3, -.1):
        a.p("l", x - .07, .35, x - .07, .46, x, .55, x + .07, .46, x + .07, .35)
        a.b("k", x, .35, .05, .08)
    llama(a, -.7, .56, 1)


def santiago(a):
    peak(a, -.62, .8, .76)
    peak(a, .64, .8, .84)
    peak(a, .0, .8, .66)
    a.b("a", .02, 0, .26, .86, .19)
    a.b("a", .02, .86, .19, .1, .13)
    for x in (-.06, -.01, .04, .09):
        a.l("g", .014, x + .02, .06, x * .8 + .02, .86)
    for x, w, h in ((-.34, .18, .44), (.34, .18, .5), (.54, .16, .32), (-.54, .16, .3)):
        a.tower("s", x, w, h, 2, 5)


def obelisk(a):
    a.b("m", 0, .05, .2, .8, .13)
    a.b("m", 0, .85, .13, .13, 0)
    a.b("s", .05, .05, .09, .8, .05)
    a.b("s", 0, 0, .42, .05)
    a.b("k", 0, .74, .04, .04)
    for x, w, h in ((-.8, .2, .4), (-.58, .2, .56), (-.36, .18, .44), (.38, .2, .5), (.6, .2, .6), (.82, .2, .42)):
        a.tower("s", x, w, h, 2, 5)
        a.b("a", x, h, w * .7, .03)


def saopaulo(a):
    a.two(lambda: a.p("m", -.3, 0, -.24, 0, .2, .98, .12, .98))
    a.b("m", 0, .5, .16, .05)
    for i in range(9):
        y = .98 - .045 * i
        x = .15 - .022 * i
        a.two(lambda: (a.l("l", .009, -x, y, -.98 + .08 * i, .2), a.l("l", .009, -x, y, -.24 - .0 * i, .2) if i % 3 == 0 else None))
    a.b("s", 0, .15, 1.96, .05)
    a.two(lambda: (a.tower("b", -.56, .2, .6, 2, 6), a.tower("b", -.8, .2, .46, 2, 5)))


def rio(a):
    a.p("m", .04, 0, .1, .4, .2, .7, .34, .86, .5, .84, .62, .64, .7, .36, .8, .12, .94, 0)
    a.p("s", .34, .86, .5, .84, .62, .64, .7, .36, .8, .12, .94, 0, .5, 0, .46, .5)
    a.p("s", -.36, 0, -.3, .22, -.16, .34, .02, .32, .1, .14, .14, 0)
    a.p("b", -.98, 0, -.84, .4, -.7, .74, -.6, .4, -.44, 0)
    a.b("m", -.7, .72, .1, .23, .055)              # the small figure on the far peak
    a.p("m", -.83, .89, -.83, .915, -.7, .935, -.57, .915, -.57, .89, -.66, .86, -.74, .86)
    a.e("m", -.7, .965, .026)
    a.l("k", .012, -.1, .36, .36, .9)
    cabin_car(a, .12, .54, .42)
    a.palm(-.3, 0, .46, .1, "a")
    a.palm(-.5, 0, .36, .02, "a")
    a.b("a", -.0, .33, .1, .04)


def brasilia(a):
    for i in range(9):
        u = -1 + i / 4
        a.p("ms"[i % 2 if abs(u) < .95 else 0], .5 * u - .035, 0, .2 * u - .02, .56, .34 * u - .012, .84, .34 * u + .02, .84, .2 * u + .03, .54, .5 * u + .035, 0)
    a.p("g", -.42, .05, -.16, .52, .16, .52, .42, .05)
    for i in range(9):
        u = -1 + i / 4
        a.p("m", .5 * u - .03, 0, .19 * u - .018, .56, .35 * u - .01, .86, .35 * u + .02, .86, .2 * u + .025, .54, .5 * u + .03, 0)
    a.b("s", 0, .53, .44, .035)
    a.l("l", .018, 0, .56, 0, .92)
    a.l("l", .018, -.06, .82, .06, .82)
    a.tower("s", .72, .1, .7, 1, 8)
    a.tower("s", .85, .1, .7, 1, 8)
    a.e("s", -.76, .12, .2, .13, 0, 180)
    a.b("s", -.76, 0, .5, .12)


# ---------- Europe
def bigben(a):
    a.wheel(-.56, .44, .36)
    a.b("m", .4, 0, .9, .26)
    a.g(.44, .05, .8, .17, 9, 1)
    for x in (.36, .52, .68, .84):
        a.b("m", x, .26, .04, .08, 0)
    a.b("m", .08, 0, .19, .66)
    for x in (.02, .14):
        a.b("s", x, .05, .025, .48)
    a.b("l", .08, .56, .23, .2)
    a.e("m", .08, .66, .085)
    a.l("k", .016, .08, .73, .08, .66, .125, .64)
    a.b("s", .08, .76, .25, .025)
    a.b("a", .08, .785, .21, .1, .1)
    a.b("l", .08, .885, .1, .04)
    a.b("a", .08, .925, .1, .13, 0)


def mill(a):
    for x, h in ((-.6, .92), (.1, 1.02), (.66, .84)):
        a.b("a", x, 0, .13, h, .08)
        a.b("s", x, h - .06, .1, .05)
        for d, y, q in ((.03, .05, .05), (.1, .1, .07), (.2, .13, .06)):
            a.e("w", x + d, h + y, q, q * .7)
    a.b("a", -.24, 0, .6, .46)
    a.g(-.24, .05, .56, .38, 6, 3)
    for i in range(4):
        x = -.54 + i * .15
        a.p("s", x, .46, x, .58, x + .15, .46)
    a.b("s", .4, 0, .4, .34)
    a.g(.4, .05, .36, .24, 4, 2)


def edinburgh(a):
    a.p("s", -.9, 0, -.74, .24, -.6, .42, -.3, .5, .3, .48, .56, .42, .7, .2, .9, 0)
    for x1, y1, x2 in ((-.5, .4, -.6), (-.2, .44, -.26), (.1, .42, .16), (.4, .4, .5)):
        a.l("b", .016, x1, y1, x2, .08)
    for x, y, w, h in ((-.46, .42, .24, .2), (-.2, .46, .3, .3), (.12, .46, .36, .2), (.4, .42, .22, .26)):
        a.b("m", x, y, w, h)
        for i in range(4):
            a.b("m", x - w * .375 + w * .25 * i, y + h, w * .13, .035)
        a.g(x, y + .05, w * .8, h * .6, 3, 1)
    a.e("m", .4, .66, .1, .1, 0, 180)
    a.b("a", .12, .66, .38, .1, .26)
    a.flag("a", -.2, .76, .26, .16)


def crane(a):
    for x in (-.24, .1):
        a.l("m", .035, x, 0, x, .74)
    for i in range(4):
        y = i * .185
        a.l("m", .018, -.24, y, .1, y + .185)
        a.l("m", .018, .1, y, -.24, y + .185)
    a.b("m", -.07, .72, .46, .05)
    truss(a, "a", -.7, .9, .8, .13, 12)
    a.b("s", -.56, .68, .24, .18)
    a.b("m", -.07, .76, .16, .12)
    a.l("s", .014, .7, .8, .7, .42)
    a.b("s", .7, .36, .06, .07)
    a.p("a", .36, .24, .42, .04, .94, .04, .98, .26)
    a.b("m", .66, .24, .3, .1)
    a.tower("b", -.66, .22, .36, 2, 3)


def clifton(a):
    a.p("s", -1, 0, -1, .46, -.6, .44, -.52, .2, -.44, 0)
    a.p("s", 1, 0, 1, .46, .6, .44, .52, .2, .44, 0)
    a.hang("a", .025, -.6, .92, .6, .92, .5, .46, 12)
    a.two(lambda: a.l("a", .025, -1, .5, -.6, .92))
    a.b("m", 0, .43, 2, .04)
    a.two(lambda: (a.b("m", -.6, .44, .17, .5, .14), a.b("k", -.6, .5, .07, .26), a.b("s", -.6, .93, .19, .04)))


def harp(a):
    for i in range(6):
        gable(a, -.8 + i * .32, .24, .28 + .06 * (i % 2), "b", 2)
    a.b("s", 0, .11, 1.9, .06)
    a.b("m", 0, .16, 1.9, .03)
    for i in range(15):
        u = i / 14
        a.l("l", .011, -.3 + .56 * u, .28 + .68 * u ** .9, -.12 + 1.0 * u, .19)
    a.p("m", -.6, .14, -.44, .2, -.24, .4, .02, .74, .24, 1.04, .33, 1, .12, .7, -.12, .34, -.28, .14)
    a.l("l", .014, .27, 1, -.9, .19)
    a.l("l", .014, .2, .93, -.78, .19)


def tower(a):
    a.b("m", -.32, 0, .2, .76, .15)
    a.b("s", -.32, .76, .18, .2, 0)
    a.b("k", -.32, .5, .05, .09)
    a.b("k", -.32, .2, .05, .09)
    a.b("m", .28, 0, .5, .5)
    a.b("m", .1, 0, .16, .62)
    a.b("m", .48, 0, .16, .62)
    for x in (.05, .15, .43, .53, .22, .34):
        a.b("m", x, .62 if x < .2 or x > .4 else .5, .05, .05)
    a.b("k", .29, 0, .12, .2)
    a.e("k", .29, .2, .06, .06, 0, 180)
    a.b("g", .1, .4, .045, .1)
    a.b("g", .48, .4, .045, .1)
    for x, y in ((-.8, .3), (-.68, .2), (.82, .26)):
        a.e("a", x, 0, .2, y, 0, 180)


def eiffel(a):
    a.two(lambda: a.p("m", -.34, 0, -.2, .27, -.11, .52, -.045, .84, 0, .84, -.02, .52, -.08, .27, -.2, 0))
    a.e("m", 0, .02, .2, .22, 0, 180, line=.03)
    a.b("a", 0, .25, .44, .045)
    a.b("a", 0, .5, .25, .035)
    a.b("m", 0, .54, .1, .3, .045)
    a.b("a", 0, .83, .11, .035)
    a.l("m", .025, 0, .86, 0, 1.05)
    for y1, w1, y2, w2 in ((.03, .27, .24, .17), (.3, .13, .49, .08)):
        a.two(lambda: (a.l("k", .012, -w1 - .04, y1, -w2 + .02, y2), a.l("k", .012, -w1 + .05, y1, -w2 - .03, y2)))
    for i, x in enumerate((-.84, -.6, .6, .84)):
        a.b("s", x, 0, .24, .28)
        a.p("b", x - .13, .28, x - .09, .4, x + .09, .4, x + .13, .28)
        a.g(x, .05, .2, .2, 3, 2)
    for x in (-.42, .42):
        a.e("a", x, .1, .09, .1)


def vineyard(a):
    a.b("m", 0, .26, .8, .28)
    a.two(lambda: (a.b("m", -.4, .26, .2, .36), a.b("a", -.4, .62, .25, .3, 0), a.b("m", -.15, .26, .12, .36), a.b("a", -.15, .62, .16, .22, 0)))
    a.b("a", 0, .54, .3, .14, .16)
    a.g(0, .32, .7, .16, 7, 1)
    a.p("s", -.95, 0, -.7, .26, .7, .26, .95, 0)
    for i in range(7):
        x = -.6 + i * .2
        for j in range(3):
            a.e("m" if j % 2 else "a", x * (.62 + .19 * (2 - j)), .05 + .075 * j, .06 - .008 * j, .035)


def windmill(a, x, k, body="s"):
    a.at(x, 0, k, lambda a: (
        a.b(body, 0, 0, .4, .54, .22), a.b("m", 0, .28, .44, .035), a.e(body, 0, .54, .12, .12, 0, 180), a.b("k", 0, 0, .1, .16), a.b("g", 0, .38, .07, .09),
        [(a.l("m", .02, 0, .58, .43 * c, .58 + .43 * s), a.p("l", .09 * c, .58 + .09 * s, .43 * c, .58 + .43 * s, .43 * c - .1 * s, .58 + .43 * s + .1 * c, .09 * c - .1 * s, .58 + .09 * s + .1 * c))
         for d in (50, 140, 230, 320) for c, s in [(math.cos(math.radians(d)), math.sin(math.radians(d)))]], a.e("a", 0, .58, .035)))


def amsterdam(a):
    windmill(a, -.52, 1)
    for i, (x, h) in enumerate(((-.12, .54), (.12, .64), (.36, .56), (.6, .68), (.84, .54))):
        gable(a, x, .23, h, "amsla"[i], i % 2)


def spanishmill(a):
    windmill(a, 0, 1, "m")
    a.b("m", .5, 0, .44, .26)
    a.b("a", .5, .26, .5, .08, .36)
    a.g(.5, .06, .36, .13, 3, 1)
    a.palm(-.68, 0, .82, .1, "a")


def brussels(a):
    a.b("m", 0, 0, 1.2, .3)
    a.p("a", -.64, .3, -.56, .46, .56, .46, .64, .3)
    a.g(0, .05, 1.14, .2, 12, 1)
    a.b("m", .04, 0, .16, .58)
    a.g(.04, .3, .12, .24, 2, 2)
    a.b("m", .04, .58, .12, .13)
    a.b("s", .04, .57, .19, .025)
    a.b("a", .04, .71, .11, .28, 0)
    a.l("l", .018, .04, .97, .04, 1.05)
    a.two(lambda: (a.b("m", -.58, 0, .08, .44), a.b("a", -.58, .44, .1, .12, 0)))
    for x, k in ((-.8, 0), (.82, 1)):
        gable(a, x, .22, .42, "l", k)


def frankfurt(a):
    a.tower("s", -.7, .2, .62, 3, 7)
    a.b("s", -.4, 0, .16, .86)
    a.b("s", -.29, 0, .1, .72)
    a.g(-.4, .05, .14, .78, 2, 9)
    a.l("a", .022, -.4, .86, -.4, 1.04)
    a.b("s", -.04, 0, .24, .72)                    # the pencil-shaped tower
    a.b("a", -.04, .72, .24, .2, 0)
    a.g(-.04, .05, .2, .64, 3, 7)
    for i, x in enumerate((.3, .56, .82)):
        gable(a, x, .26, .34 + .08 * (i == 1), "mlm"[i], 0)


def munich(a):
    peak(a, -.66, .7, .56)
    peak(a, .7, .7, .62)
    a.b("a", .08, 0, .72, .36)
    a.p("a", -.24, .36, -.2, .56, .4, .56, .46, .36)
    for x in (-.24, .04):
        a.b("m", x, 0, .2, .7)
        a.e("l", x, .58, .06)
        a.b("s", x, .69, .23, .025)
        a.e("a", x, .78, .105, .09)
        a.b("a", x, .84, .1, .07, .04)
        a.l("l", .016, x, .9, x, 1)
        a.g(x, .08, .1, .36, 1, 4)
    a.g(.3, .08, .26, .2, 3, 1)


def berlin(a):
    a.b("s", -.6, 0, .07, .6, .035)
    a.e("a", -.6, .64, .085)
    a.l("s", .02, -.6, .72, -.6, 1.04)
    a.b("g", -.6, .63, .16, .02)
    a.b("s", .2, 0, 1.0, .04)
    for i in range(6):
        a.b("m", -.2 + i * .16, .04, .07, .4)
    a.b("m", .2, .44, .94, .1)
    a.b("s", .2, .54, 1.0, .03)
    a.b("m", .2, .57, .5, .08, .46)
    a.p("a", .02, .65, .08, .78, .18, .76, .2, .66)      # chariot and horses
    a.e("a", .3, .7, .055)
    a.b("a", .3, .72, .05, .15)
    a.l("a", .016, .36, .7, .36, .95)
    a.tower("b", -.84, .16, .36, 2, 4)


def cologne(a):
    a.b("m", .4, 0, .7, .4)
    a.p("s", .05, .4, .1, .56, .7, .56, .75, .4)
    a.b("s", .5, .56, .03, .2, 0)
    a.g(.44, .08, .56, .26, 6, 1)
    for x in (-.32, .0):
        a.b("m", x, 0, .25, .56)
        a.g(x, .08, .2, .44, 2, 3)
        a.b("m", x, .56, .19, .1)
        for u in (-.105, .105):
            a.b("m", x + u, .54, .04, .16, 0)
        a.b("s", x, .66, .19, .36, 0)
        a.l("m", .016, x, .7, x, 1.04)
    a.b("m", -.16, 0, .16, .4)
    a.e("g", -.16, .3, .05)
    a.b("k", -.16, 0, .09, .16)
    a.tower("b", -.7, .2, .32, 2, 3)


def tvtower(a):
    a.b("m", 0, 0, .09, .66, .05)
    a.p("a", -.13, .74, -.09, .64, .09, .64, .13, .74)
    a.b("g", 0, .7, .22, .025)
    a.b("m", 0, .74, .2, .05)
    a.b("s", 0, .79, .06, .06)
    a.l("a", .022, 0, .84, 0, 1.06)
    for x, h in ((-.68, .5), (-.46, .4), (-.26, .3), (.3, .34), (.5, .46), (.72, .4)):
        a.pine(x, 0, h, "s")


def matterhorn(a):
    a.p("s", -.96, 0, -.6, .24, -.36, .3, -.16, .62, -.02, .9, .06, 1, .16, .9, .24, .66, .4, .4, .66, .22, .96, 0)
    a.p("w", -.36, .3, -.16, .62, -.02, .9, .06, 1, .05, .8, .1, .62, .0, .46, .04, .26, -.12, .34, -.2, .2)
    a.p("w", .24, .66, .4, .4, .5, .33, .34, .36, .26, .5)
    a.b("a", -.62, 0, .3, .16)
    a.p("k", -.82, .15, -.62, .3, -.42, .15)
    a.b("g", -.67, .05, .06, .06)
    a.b("g", -.56, .05, .06, .06)
    for x, h in ((-.88, .34), (.56, .36), (.74, .44), (.4, .28)):
        a.pine(x, 0, h, "a" if x > 0 else "s")


def jetdeau(a):
    peak(a, -.62, .8, .5)
    peak(a, .72, .7, .42)
    a.p("w", -.035, .05, -.03, .6, -.05, .88, -.02, 1.02, .05, 1.06, .13, 1.0, .2, .86, .24, .68, .27, .46, .3, .22, .22, .34, .19, .5, .15, .62,
        .11, .52, .08, .64, .045, .5, .04, .05)                # the wind pulls the jet to one side
    for x, q in ((-.12, .09), (0, .12), (.13, .09)):
        a.e("w", x, .04, q, q, 0, 180)
    a.b("s", 0, 0, 1.6, .06)
    sail(a, -.44, .5, "l", "a")


def riesenrad(a):
    q, y = .44, .54
    a.two(lambda: a.l("s", .04, 0, y, -.3, 0))
    a.e("a", 0, y, q, line=.03)
    a.e("a", 0, y, q * .86, line=.018)
    for i in range(12):
        t = math.tau * i / 12
        u, v = math.cos(t), math.sin(t)
        a.l("m", .009, 0, y, q * u, y + q * v)
        a.b("l", q * u, y + q * v - .06, .1, .075)
        a.b("k", q * u, y + q * v - .035, .06, .03)
    a.e("a", 0, y, .05)
    a.b("s", .66, 0, .5, .24)
    a.p("a", .38, .24, .5, .36, .82, .36, .94, .24)
    a.g(.66, .06, .44, .12, 5, 1)
    a.b("s", -.7, 0, .24, .36)
    a.b("a", -.7, .36, .26, .5, 0)


def prague(a):
    a.b("m", -.2, .1, .34, .56)
    a.b("s", -.2, .64, .4, .05)
    a.b("a", -.2, .69, .3, .28, .12)
    for x in (-.37, -.03):
        a.b("m", x, .66, .06, .1)
        a.b("a", x, .76, .08, .16, 0)
    a.b("k", -.2, .1, .15, .2)
    a.e("k", -.2, .3, .075, .08, 0, 180)
    a.g(-.2, .46, .26, .14, 3, 1)
    a.b("m", .1, .14, 1.7, .08)
    for x in (.18, .5, .82, -.62):
        a.b("m", x - .16, 0, .09, .16)
        a.b("s", x - .16, .22, .035, .12)
        a.e("s", x - .16, .37, .025)
    a.p("b", .16, .2, .2, .44, .9, .44, .94, .2)
    a.b("b", .56, .4, .1, .2)
    a.b("b", .56, .6, .1, .26, 0)
    a.b("b", .7, .4, .1, .16)
    a.b("b", .7, .56, .1, .22, 0)


def parliament(a):
    a.b("m", 0, 0, 1.7, .26)
    a.g(0, .05, 1.64, .17, 17, 1)
    a.p("a", -.86, .26, -.8, .36, .8, .36, .86, .26)
    a.b("m", 0, .2, .4, .26)
    a.g(0, .3, .36, .12, 5, 1)
    a.e("a", 0, .46, .21, .27, 0, 180)
    for x in (-.09, 0, .09):
        a.l("s", .012, x, .47, x * .4, .71)
    a.b("m", 0, .72, .07, .07)
    a.b("a", 0, .79, .08, .22, 0)
    a.two(lambda: [(a.b("m", x, 0, .055, .44), a.b("a", x, .44, .075, .18, 0)) for x in (-.27, -.48, -.66, -.84)])


def warsaw(a):
    a.b("m", 0, 0, .9, .22)
    a.b("m", 0, .2, .4, .16)
    a.b("m", 0, .36, .26, .34)
    a.b("m", 0, .7, .17, .1)
    a.b("a", 0, .8, .12, .06, .06)
    a.l("a", .022, 0, .84, 0, 1.06)
    a.e("l", 0, .75, .045)
    a.g(0, .38, .22, .3, 4, 5)
    a.g(0, .04, .84, .14, 10, 1)
    a.two(lambda: (a.b("m", -.17, .36, .05, .1), a.b("a", -.17, .46, .05, .06, 0), a.b("m", -.41, .22, .08, .1), a.b("a", -.41, .32, .08, .06, 0), a.tower("s", -.72, .2, .5, 2, 5)))


def nyhavn(a):
    for i, (x, h) in enumerate(((-.84, .4), (-.63, .48), (-.42, .42), (.42, .46), (.63, .4), (.84, .48))):
        gable(a, x, .21, h, "alsmla"[i], 2)
    a.b("m", 0, 0, .24, .5)
    a.g(0, .1, .16, .34, 2, 3)
    a.b("s", 0, .5, .29, .03)
    for i in range(5):                                 # the spire that winds upward
        w = .2 - i * .038
        a.p("a", -w / 2, .53 + i * .085, w / 2, .57 + i * .085, w / 2 - .02, .63 + i * .085, -w / 2 + .02, .6 + i * .085)
    a.b("a", 0, .53, .15, .46, 0)
    a.e("l", 0, 1.0, .03)
    sail(a, -.26, .42)
    sail(a, .27, .36, "l", "m")


def stockholm(a):
    a.b("a", .3, 0, .9, .32)
    a.p("s", -.17, .32, -.1, .42, .7, .42, .77, .32)
    a.g(.34, .06, .74, .18, 8, 1)
    a.b("a", -.3, 0, .28, .7, .25)
    a.g(-.3, .4, .18, .22, 3, 1)
    a.b("s", -.3, .7, .24, .05, .18)
    for x in (-.37, -.3, -.23):
        a.b("m", x, .74, .025, .1)
    a.b("s", -.3, .84, .19, .08, .06)
    a.l("l", .016, -.3, .9, -.3, .98)
    for x in (-.37, -.3, -.23):
        a.p("l", x - .025, 1.0, x - .035, 1.05, x, 1.03, x + .035, 1.05, x + .025, 1.0)
    sail(a, -.74, .5)


def viking(a):
    a.l("s", .03, 0, .2, 0, 1)
    for i in range(6):
        a.p("am"[i % 2], -.42 + i * .14, .92, -.28 + i * .14, .92, -.3 + i * .147, .42, -.45 + i * .147, .42)
    a.b("s", 0, .91, .9, .025)
    a.p("n", -.74, .54, -.68, .2, -.5, .06, .5, .06, .68, .2, .74, .54, .6, .28, .3, .2, -.3, .2, -.6, .28)
    a.e("n", -.76, .58, .07, line=.03)
    a.p("n", .7, .5, .76, .66, .88, .6, .8, .5)
    for i in range(7):
        a.e("la"[i % 2], -.42 + i * .14, .2, .068)
        a.e("s", -.42 + i * .14, .2, .018)


def helsinki(a):
    for i in range(4):
        a.b("s" if i % 2 else "l", 0, i * .035, 1.5 - i * .12, .035)
    a.b("m", 0, .14, .8, .28)
    a.b("m", 0, .42, .48, .1, 0)
    for i in range(6):
        a.b("l", -.2 + i * .08, .14, .03, .27)
    a.b("m", 0, .48, .3, .12)
    a.g(0, .5, .28, .08, 6, 1)
    a.dome("a", 0, .6, .32, .24, .14)
    a.two(lambda: (a.b("m", -.32, .42, .12, .1), a.dome("a", -.32, .52, .14, .1, .08)))


def reykjavik(a):
    for k in range(3):                                 # northern lights
        a.p("al"[k % 2], *(v for i in range(13) for x in [-1 + i / 6] for v in (x, .72 + .1 * k + .07 * math.sin(i * .9 + k))), *(v for i in range(12, -1, -1) for x in [-1 + i / 6] for v in (x, .695 + .1 * k + .07 * math.sin(i * .9 + k))))
    for i in range(8):
        h = .9 * (1 - i / 8) ** 1.25 + .06
        a.two(lambda: a.b("m" if i % 2 == 0 else "s", -.045 - i * .062, 0, .062, h * .78))
    a.b("m", 0, 0, .15, .84)
    a.b("m", 0, .84, .15, .13, 0)
    a.b("g", 0, .5, .05, .22)
    a.b("k", 0, 0, .08, .16)
    a.l("l", .014, 0, .95, 0, 1.05)


def madrid(a):
    a.b("m", 0, 0, 1.3, .52)
    a.b("s", 0, .5, 1.36, .04)
    a.b("m", 0, .54, .5, .16)
    a.b("a", 0, .7, .52, .13, 0)
    for x in (-.24, 0, .24):
        a.b("k", x, 0, .15, .28)
        a.e("k", x, .28, .075, .08, 0, 180)
    a.two(lambda: (a.b("k", -.51, 0, .13, .26), a.b("l", -.4, 0, .04, .5), a.b("l", -.12, 0, .035, .5), a.p("l", -.62, .54, -.58, .68, -.5, .54), a.p("l", -.42, .54, -.36, .68, -.3, .54)))
    a.e("l", 0, .62, .06)
    a.flag("a", 0, .82, .2, .14)


def sagrada(a):
    a.b("m", 0, 0, .94, .24)
    for x, h, w in ((-.4, .72, .13), (-.24, .84, .13), (.24, .84, .13), (.4, .72, .13), (-.09, .92, .12), (.09, .92, .12)):
        a.p("m", x - w / 2, 0, x - w * .48, h * .5, x - w * .2, h * .86, x, h, x + w * .2, h * .86, x + w * .48, h * .5, x + w / 2, 0)
        a.g(x, h * .4, w * .5, h * .42, 1, 5, "k")
        a.e("l", x, h + .015, .028)
        a.l("a", .016, x - .03, h + .015, x + .03, h + .015)
    a.p("s", -.12, 0, -.1, .3, 0, .5, .1, .3, .12, 0)
    a.b("k", 0, 0, .1, .2)
    a.e("g", 0, .3, .04)
    for x in (-.32, .32):
        a.p("k", x - .05, 0, x - .04, .14, x, .2, x + .04, .14, x + .05, 0)
    for x in (-.78, .8):
        a.e("a", x, .14, .16, .16)


def tramcar(a, x, y, k):
    a.at(x, y, k, lambda a: (a.b("l", 0, .1, .84, .26), a.b("m", 0, .34, .86, .24), a.b("a", 0, .57, .94, .06, .82), a.g(0, .36, .8, .22, 5, 1), a.b("a", 0, .06, .9, .05), a.e("m", -.38, .22, .035),
                             a.e("k", -.24, .05, .075), a.e("k", .24, .05, .075), a.l("s", .018, 0, .62, .2, .82), a.l("s", .012, -.9, .82, .9, .82)))


def tram(a):
    a.b("s", 0, 0, 1.9, .03)
    a.at(0, .02, 1, lambda a: tramcar(a, .28, 0, .95))
    a.b("l", -.62, 0, .4, .4)                          # the domed station
    a.e("k", -.62, .12, .13, .17, 0, 180)
    a.b("s", -.62, .4, .46, .04)
    a.b("m", -.62, .44, .24, .1)
    a.dome("a", -.62, .54, .3, .22, .12)


def lisbon(a):
    for i, (x, y, h) in enumerate(((-.84, 0, .5), (-.62, .06, .56), (-.4, .1, .6), (.36, .22, .6), (.58, .28, .6), (.8, .32, .6))):
        a.b("amsmas"[i], x, 0, .21, y + h)
        a.b("s" if i != 2 and i != 5 else "a", x, y + h, .25, .08, .1)
        a.g(x, y + .24, .17, .28, 2, 2)
    a.p("s", -.98, 0, -.98, .06, .98, .3, .98, 0)
    n = len(a.shapes)
    tramcar(a, 0, 0, .82)
    c, s = math.cos(.125), math.sin(.125)
    a.shapes[n:] = [(r, [(x * c - y * s, .18 + x * s + y * c) for x, y in p], w) for r, p, w in a.shapes[n:]]


def porto(a):
    a.p("s", -1, 0, -1, .5, -.78, .5, -.66, .0)
    a.p("s", 1, 0, 1, .5, .78, .5, .66, 0)
    a.e("a", 0, .02, .68, .66, 0, 180, line=.045)
    a.e("a", 0, .02, .62, .54, 0, 180, line=.03)
    for i in range(1, 16):
        t = math.pi * i / 16
        a.l("a", .012, .68 * math.cos(t), .02 + .66 * math.sin(t), .62 * math.cos(t + .1), .02 + .54 * math.sin(t + .1))
    truss(a, "a", -1, 1, .68, .07, 18)
    for x in (-.54, -.36, .36, .54):
        a.l("a", .018, x, .68, x, .02 + .66 * math.sqrt(1 - (x / .68) ** 2))
    a.b("a", 0, .12, 1.36, .035)
    a.p("m", -.14, .1, .16, .1, .24, .02, -.2, .02)      # a port wine boat
    a.p("l", -.02, .12, -.02, .4, .14, .36, .12, .14)


def colosseum(a):
    a.p("m", -.82, 0, -.84, .62, -.8, .78, -.2, .84, .06, .82, .12, .66, .3, .62, .36, .5, .7, .46, .84, .42, .82, 0)
    a.p("s", .12, .66, .3, .62, .36, .5, .7, .46, .84, .42, .82, 0, .66, 0, .6, .4, .3, .46, .1, .56)
    for y, h, top in ((.05, .15, 9), (.27, .14, 9), (.48, .13, 5)):
        for i in range(top):
            x = -.7 + i * .175
            a.b("k", x, y, .09, h - .045)
            a.e("k", x, y + h - .045, .045, .045, 0, 180)
    for y in (.23, .44, .65):
        a.l("s", .018, -.83, y, .8 if y < .4 else .34 if y < .5 else .1, y)
    a.g(-.36, .69, .78, .08, 7, 1, "s")
    a.b("s", 0, 0, 1.76, .03)


def milan(a):
    a.p("m", -.72, 0, -.72, .36, -.46, .48, -.24, .56, 0, .7, .24, .56, .46, .48, .72, .36, .72, 0)
    for i in range(9):
        x = -.72 + i * .18
        h = .74 - .4 * abs(x) / .8
        a.b("m", x, 0, .045, h)
        a.b("l", x, h, .055, .2 if i != 4 else .16, 0)
        a.b("s", x, .02, .015, h - .1)
    for x, h in ((-.27, .2), (.27, .2), (0, .3), (-.54, .14), (.54, .14)):
        a.b("k", x, 0, .09, h * .7)
        a.b("k", x, h * .7, .09, .06, 0)
    for x in (-.27, .27, 0):
        a.b("g", x, .34 + .06 * (x == 0), .06, .12)
    a.b("m", 0, .7, .07, .14)
    a.b("l", 0, .84, .07, .16, 0)
    a.e("a", 0, 1.02, .025)


def gondolier(a):
    a.p("n", -.6, .4, -.62, .3, -.52, .12, -.3, .04, .3, .04, .52, .12, .66, .36, .62, .4, .44, .17, .2, .12, -.3, .12, -.5, .2)
    a.p("l", -.66, .42, -.58, .42, -.56, .32, -.62, .3)
    a.b("a", -.06, .11, .24, .09)
    a.b("m", .36, .3, .1, .17)
    a.b("n", .36, .14, .09, .17)
    a.e("s", .36, .51, .04)
    a.b("l", .36, .54, .13, .025)
    a.l("s", .018, .24, .5, .56, .0)


def venice(a):
    a.b("a", -.52, 0, .2, .66)
    a.b("m", -.52, .66, .22, .12)
    a.g(-.52, .67, .18, .1, 3, 1, "k")
    a.b("l", -.52, .78, .22, .22, 0)
    for x in (-.56, -.48):
        a.b("s", x, .06, .02, .56)
    a.b("m", .3, .12, 1.0, .34)
    a.b("s", .3, .46, 1.04, .03)
    for i in range(8):
        a.e("k", -.12 + i * .12, .18, .04, .09, 0, 180)
        a.b("k", -.12 + i * .12, .13, .08, .05)
        a.b("m", -.14 + i * .127, .49, .05, .05, 0)
    a.g(.3, .3, .92, .12, 6, 1)
    for x in (.12, .5):
        a.dome("a", x, .49, .24, .18)
    a.at(.12, 0, 1, gondolier)


def florence(a):
    a.b("m", .04, 0, .9, .28)
    a.p("a", -.44, .28, -.38, .38, .3, .38, .36, .28)
    a.b("m", .14, .2, .44, .22)
    for x in (.02, .14, .26):
        a.e("g", x, .33, .035)
    a.p("a", -.1, .42, -.06, .6, .04, .74, .14, .8, .24, .74, .34, .6, .38, .42)
    for x in (-.1, 0, .1):
        a.l("m", .014, .14 + x * 1.7, .43, .14 + x * .9, .64, .14 + x * .2, .79)
    a.b("m", .14, .79, .08, .09)
    a.b("a", .14, .88, .09, .08, 0)
    a.e("l", .14, .98, .024)
    a.b("m", -.5, 0, .16, .74)
    a.b("s", -.5, .72, .2, .04)
    for y in (.24, .42, .58):
        a.b("k", -.5, y, .05, .1)
        a.b("a", -.5, y - .04, .16, .018)
    for x, h in ((.72, .5), (.84, .4), (-.76, .44)):
        a.e("s", x, h / 2, .05, h / 2)


def pisa(a):
    n = len(a.shapes)
    for i in range(7):
        y = i * .12
        a.b("m", 0, y, .32, .12)
        a.b("s", 0, y + .105, .36, .02)
        for j in range(5):
            a.b("k", -.12 + j * .06, y + .015, .032, .07 if i else .06)
    a.b("m", 0, .84, .23, .12)
    a.b("s", 0, .95, .26, .02)
    a.g(0, .85, .2, .09, 3, 1, "k")
    a.flag("a", 0, .96, .12, .1)
    a.shapes[n:] = [(r, [(x + y * .13 - .12, y - x * .11) for x, y in p], w) for r, p, w in a.shapes[n:]]
    a.b("m", .56, 0, .56, .24)
    a.p("a", .26, .24, .34, .34, .78, .34, .86, .24)
    a.dome("a", .56, .34, .24, .18)
    a.g(.56, .05, .5, .14, 6, 1)
    a.e("s", -.66, .22, .06, .24)
    a.e("s", -.5, .16, .05, .18)


def parthenon(a):
    a.p("s", -.95, 0, -.8, .2, -.6, .26, .6, .26, .8, .2, .95, 0)
    a.b("m", 0, .26, 1.18, .03)
    a.b("m", 0, .29, 1.1, .03)
    for i in range(8):
        x = -.49 + i * .14
        a.b("m", x, .32, .07, .34, .058)
        a.l("s", .012, x + .015, .33, x + .015, .65)
        a.b("m", x, .65, .09, .025)
    a.b("m", 0, .675, 1.1, .07)
    a.g(0, .685, 1.06, .055, 15, 1, "s")
    a.b("m", 0, .745, 1.16, .03)
    a.b("m", 0, .775, 1.16, .2, 0)
    a.b("a", 0, .79, .86, .13, 0)
    a.two(lambda: [a.e("a", x, y, .07, .05) for x, y in ((-.72, .22), (-.84, .12))])


def santorini(a):
    a.p("s", -.96, 0, -.8, .2, -.5, .16, 0, .22, .5, .14, .9, .1, .98, 0)
    a.b("m", -.1, .1, .56, .36)
    a.dome("a", -.1, .46, .48, .28, .1)
    a.l("m", .016, -.14, .8, -.06, .8)
    a.b("a", -.1, .1, .12, .2)
    a.e("a", -.1, .3, .06, .06, 0, 180)
    a.b("m", .4, .08, .36, .24)
    a.dome("a", .4, .32, .28, .16, .06)
    a.b("g", .4, .14, .07, .09)
    a.b("m", -.62, .12, .4, .24)
    a.b("a", -.62, .16, .1, .14)
    for x in (-.74, -.5):
        a.b("g", x, .22, .06, .07)
    a.p("m", .1, .34, .1, .72, .16, .8, .24, .8, .3, .72, .3, .34)       # bell arch
    a.b("k", .2, .54, .1, .14)
    a.e("l", .2, .62, .035)
    a.at(.78, .06, .5, lambda a: windmill(a, 0, 1, "m"))


def istanbul(a):
    a.b("m", 0, 0, 1.0, .24)
    a.g(0, .05, .94, .14, 11, 1)
    a.two(lambda: (a.e("m", -.32, .24, .16, .14, 0, 180), a.dome("s", -.42, .24, .16, .1, .04)))
    a.b("m", 0, .24, .56, .12)
    a.e("s", 0, .3, .32, .16, 0, 180)
    a.b("m", 0, .38, .42, .08)
    a.g(0, .39, .4, .06, 9, 1)
    a.dome("a", 0, .46, .44, .24, .06)
    a.e("l", 0, .79, .035, line=.014)
    for x, h in ((-.62, .74), (.62, .74), (-.8, .6), (.8, .6)):
        a.b("m", x, 0, .055, h)
        for y in (.5, .74):
            a.b("s", x, h * y, .09, .025)
        a.b("a", x, h, .055, .24, 0)
    a.b("k", 0, 0, .12, .14)


def fortress(a):
    a.p("s", -.98, 0, -.86, .16, .86, .16, .98, 0)
    for x, w, h in ((-.64, .3, .44), (.66, .32, .5), (0, .3, .72)):
        a.b("m", x, .12, w, h, w * .9)
        a.b("s", x, .12 + h, w * 1.04, .05)
        for i in range(4):
            a.b("s", x - w * .39 + w * .26 * i, .17 + h, w * .15, .05)
        a.b("k", x, .12 + h * .55, .05, .11)
    a.b("m", 0, .12, 1.2, .3)
    for i in range(10):
        a.b("m", -.45 + i * .1, .42, .055, .05)
    a.b("k", 0, .12, .13, .17)
    a.e("k", 0, .29, .065, .06, 0, 180)
    a.flag("a", 0, .9, .2)
    sail(a, -.32, .3, "l", "a")


def onion(a, gold=False):
    spec = ((-.42, .3, .42, .2, "a"), (.42, .3, .42, .2, "l"), (-.21, .26, .56, .19, "l"), (.22, .26, .54, .19, "a"))
    a.b("m", 0, 0, 1.12, .24)
    for i in range(6):
        a.e("s", -.45 + i * .18, .05, .055, .14, 0, 180)
    a.b("m", 0, .2, .24, .4)
    a.b("a", 0, .6, .24, .28, .05)
    for y in (.64, .72, .8):
        a.b("l", 0, y, .21 - (y - .6) * .7, .02)
    for x, y, h, w, r in spec + ((0, 0, .87, .1, "l"),):
        r = "l" if gold else r
        if x:
            a.b("m", x, .2, w * .7, h - .2)
            a.b("s", x, h - .03, w * .82, .035)
            a.g(x, .26, w * .5, h - .34, 2, 1)
        k = w / 2
        a.p(r, x - k * .6, h, x - k, h + k * .55, x - k * .92, h + k * 1.05, x - k * .4, h + k * 1.6, x, h + k * 2.3, x + k * .4, h + k * 1.6, x + k * .92, h + k * 1.05, x + k, h + k * .55, x + k * .6, h)
        if x and not gold:
            for u in (-.5, 0, .5):
                a.l("m", .012, x + u * k * .8, h + .01, x + u * k * 1.4, h + k * .8, x + u * k * .3, h + k * 1.6)
        a.l("l", .012, x, h + k * 2.2, x, h + k * 2.2 + .07)


def goldonion(a):
    onion(a, True)


# ---------- the Middle East, Africa, Asia and Oceania
def telaviv(a):
    a.b("m", -.32, 0, .24, .92)
    a.e("s", -.32, .92, .12, .03)
    a.g(-.32, .04, .21, .84, 3, 11)
    a.b("a", 0, 0, .22, .74)
    a.g(0, .04, .19, .66, 3, 9)
    a.p("s", .2, 0, .2, .82, .3, .84, .44, .8, .44, 0)
    a.p("l", .2, 0, .2, .82, .3, .84, .3, 0)
    a.g(.37, .04, .12, .72, 2, 9)
    for x, w, h in ((-.68, .3, .24), (.7, .3, .22)):
        a.b("m", x, 0, w, h)
        a.g(x, .05, w * .9, h * .7, 4, 2)
    a.palm(-.56, 0, .46, .06, "a")
    a.palm(.86, 0, .5, .06, "a")
    a.palm(.6, 0, .4, .1, "a")


def petra(a):
    a.p("a", -.95, 0, -.95, .8, -.7, 1.02, -.4, .96, -.2, 1.05, .2, 1.03, .5, .96, .8, 1.02, .95, .8, .95, 0)
    a.p("k", -.5, .02, -.54, .94, .54, .94, .5, .02)
    a.b("m", 0, .42, .86, .05)
    a.b("m", 0, .47, .56, .1, .1)
    for x in (-.38, -.23, -.09, .09, .23, .38):
        a.b("m", x, .04, .06, .38)
    a.b("k", 0, .04, .1, .26)
    a.b("m", 0, .02, .92, .035)
    a.two(lambda: (a.b("m", -.33, .56, .05, .2), a.b("m", -.2, .56, .05, .2), a.b("m", -.265, .75, .2, .035), a.p("m", -.37, .785, -.17, .785, -.17, .87)))
    a.b("m", 0, .56, .16, .2)
    a.b("m", 0, .75, .2, .03)
    a.b("m", 0, .78, .19, .08, .04)
    a.e("m", 0, .88, .035)


def camel(a, x, k, flip=1):
    a.at(x, 0, k, lambda a: (a.p("s", -.36, .46, -.3, .62, -.14, .64, -.02, .86, .1, .64, .26, .6, .36, .52, .44, .74, .46, .9, .56, .96, .74, .9, .74, .84, .58, .82, .54, .6, .44, .42, .24, .42, -.2, .42),
                             [a.p("s", u, .46, u + .015, 0, u + .06, 0, u + .09, .46) for u in (-.34, -.24, .16, .27)], a.p("a", -.12, .62, -.02, .8, .1, .62, .1, .5, -.12, .5)), flip)


def pyramids(a):
    for x, w, h in ((.62, .62, .5), (-.56, .8, .66), (.1, 1.06, .96)):
        a.p("m", x - w / 2, 0, x, h, x + w / 2, 0)
        a.p("s", x, h, x + w / 2, 0, x + w * .16, 0)
        for u in (.25, .45, .65):
            a.l("s", .01, x - w / 2 * (1 - u), h * u, x + w * (.16 * (1 - u)), h * u)
    camel(a, -.5, .46)


def dubai(a):
    for i, (w, h) in enumerate(((.34, .2), (.28, .36), (.22, .5), (.16, .64), (.1, .78), (.05, .9))):
        a.b("m" if i % 2 == 0 else "s", -.2 + .008 * (i % 2), 0, w, h)
    a.l("m", .02, -.2, .88, -.2, 1.1)
    for y in range(12):
        a.b("g", -.2, .05 + y * .06, .035, .025)
    a.p("a", .36, 0, .36, .76, .44, .74, .58, .56, .68, .3, .7, 0)
    a.p("m", .4, .04, .4, .68, .5, .56, .6, .32, .62, .04)
    for y in (.16, .3, .44):
        a.l("s", .012, .4, y, .6 - y * .1, y)
    a.l("a", .022, .36, .7, .36, .9)
    for x, w, h in ((-.62, .16, .42), (-.8, .16, .32), (.1, .14, .36), (-.46, .12, .5)):
        a.tower("s", x, w, h, 2, 5)
    a.palm(.86, 0, .42, .05)


def mosque(a):
    a.b("m", 0, 0, 1.24, .28)
    for i in range(9):
        x = -.52 + i * .13
        a.b("k", x, 0, .07, .13)
        a.p("k", x - .035, .13, x, .2, x + .035, .13)
    a.b("m", 0, .28, .42, .1)
    a.p("a", -.2, .38, -.24, .5, -.17, .64, 0, .8, .17, .64, .24, .5, .2, .38)
    a.l("l", .016, 0, .78, 0, .92)
    a.two(lambda: (a.b("m", -.4, .28, .2, .06), a.p("a", -.49, .34, -.51, .42, -.4, .58, -.29, .42, -.31, .34), a.l("l", .014, -.4, .56, -.4, .64),
                   a.b("m", -.74, 0, .1, .5), a.b("s", -.74, .5, .14, .03), a.b("m", -.74, .53, .075, .22), a.b("s", -.74, .75, .11, .025), a.b("m", -.74, .77, .045, .1), a.e("l", -.74, .92, .035), a.l("l", .012, -.74, .94, -.74, 1.02)))


def dhow(a):
    a.p("s", -.7, .34, -.52, .06, .4, .06, .74, .4, .5, .26, -.44, .22)
    a.l("s", .026, -.04, .2, .02, .8)
    a.p("m", -.5, .3, .34, 1.02, .42, .28)
    a.p("a", -.5, .3, -.36, .42, .4, .4, .42, .28)
    a.l("s", .02, .38, .3, .42, .66)
    a.p("l", .2, .3, .56, .72, .62, .34)
    a.b("a", -.5, .3, .13, .1)
    a.at(-.72, 0, 1, lambda a: (a.b("b", 0, 0, .15, .62), a.g(0, .05, .13, .5, 2, 6), a.b("b", 0, .62, .15, .18, 0)))
    a.at(.82, 0, 1, lambda a: (a.b("b", 0, 0, .14, .5), a.g(0, .05, .12, .4, 2, 5)))


def riyadh(a):
    a.p("m", -.22, 0, -.2, .5, -.2, .78, -.24, 1.02, -.14, .84, -.06, .7, .06, .7, .14, .84, .24, 1.02, .2, .78, .2, .5, .22, 0)
    a.p("s", .06, .7, .14, .84, .24, 1.02, .2, .78, .2, .5, .22, 0, .08, 0, .08, .5)
    a.b("a", 0, .98, .44, .035)
    a.g(-.05, .06, .2, .56, 3, 8)
    for x, w, h in ((-.66, .2, .4), (-.44, .16, .5), (.46, .18, .44), (.68, .2, .34)):
        a.tower("s", x, w, h, 2, 5)
    a.palm(-.84, 0, .42, .04, "a")
    a.palm(.86, 0, .46, .04, "a")


def kuwait(a):
    for x, h, balls in ((-.24, 1.04, ((.46, .17), (.76, .09))), (.24, .84, ((.42, .16),))):
        a.b("m", x, 0, .1, h * .8, .05)
        a.b("m", x, h * .8, .05, h * .22, 0)
        for y, q in balls:
            a.e("a", x, y, q)
            for d in (-.5, 0, .5):
                w = math.sqrt(1 - d * d) * q
                for u in (-.7, -.35, 0, .35, .7):
                    a.e("l", x + u * w, y + d * q, q * .1)
    a.b("m", .58, 0, .04, .6, .015)
    a.palm(-.72, 0, .54, .06)
    a.palm(.8, 0, .46, .06)


def flames(a):
    for x, h, w, r, f in ((-.3, .82, .34, "a", 1), (.32, .76, .32, "a", -1), (.02, 1.02, .34, "l", 1)):
        a.p(r, x - w * .4, 0, x - w * .52, h * .34, x - w * .36, h * .66, x + f * w * .2, h, x + w * .34, h * .62, x + w * .52, h * .3, x + w * .4, 0)
        for y in (.12, .26, .4, .54, .68):
            q = w * (.42 - .28 * max(0, y - .3))
            a.l("s", .012, x - q, h * y, x + q, h * y)
    for x, w, h in ((-.72, .22, .26), (.72, .22, .3)):
        a.tower("m", x, w, h, 3, 3)
    a.b("s", 0, 0, 1.5, .04)


def registan(a):
    a.b("m", 0, 0, .5, .7)
    a.b("a", 0, .02, .42, .62)
    a.p("k", -.15, 0, -.15, .32, 0, .52, .15, .32, .15, 0)
    for i in range(7):
        a.b("l", -.18 + i * .06, .57, .03, .05)
    a.two(lambda: (a.b("m", -.4, 0, .34, .38), a.p("a", -.47, 0, -.47, .18, -.4, .26, -.33, .18, -.33, 0), a.b("m", -.66, 0, .11, .8, .085), a.b("a", -.66, .76, .13, .06), a.dome("a", -.4, .44, .22, .24, .05), a.b("m", -.4, .36, .18, .1),
                   [a.b("l", -.66, y, .1, .025) for y in (.2, .4, .6)]))


def acacia(a, x, k, r="m"):
    a.at(x, 0, k, lambda a: (a.l("s", .05, 0, 0, .02, .4, -.22, .68), a.l("s", .04, .02, .4, .26, .7), a.l("s", .03, .01, .46, .02, .72),
                             a.e(r, 0, .76, .56, .12), a.e(r, -.12, .84, .36, .1), a.e(r, .2, .82, .32, .09)))


def elephant(a):
    acacia(a, .56, .94)
    a.p("s", -.64, .26, -.62, .5, -.46, .62, -.2, .64, .0, .58, .04, .3, -.1, .24, -.5, .22)
    for x in (-.6, -.46, -.18, -.04):
        a.b("s", x, 0, .12, .32)
    a.e("s", .06, .54, .14, .15)
    a.l("s", .07, .15, .52, .22, .36, .22, .16, .28, .1)
    a.e("a", -.03, .54, .12, .16)
    a.p("l", .14, .42, .3, .34, .16, .37)
    a.e("n", .11, .58, .014)
    a.l("s", .018, -.63, .46, -.7, .26)


def giraffe(a):
    acacia(a, -.44, .84)
    a.p("l", .1, .4, .12, .54, .34, .6, .48, .92, .5, 1, .56, .98, .7, .9, .68, .85, .58, .86, .5, .56, .46, .42, .3, .38)
    for x in (.12, .2, .38, .45):
        a.b("l", x, 0, .035, .42)
    a.l("l", .016, .52, .98, .52, 1.05)
    a.l("s", .018, .1, .5, .05, .3)
    for x, y in ((.18, .5), (.27, .48), (.36, .5), (.44, .52), (.44, .66), (.48, .76), (.5, .86), (.3, .55), (.21, .43), (.38, .43)):
        a.b("a", x, y - .025, .055, .055, .04)
    a.e("n", .57, .93, .012)


def lion(a):
    acacia(a, -.46, .92)
    a.p("l", -.02, .06, .0, .3, .16, .5, .34, .52, .44, .3, .44, .06)
    a.b("l", .4, 0, .09, .3)
    a.b("l", .5, 0, .08, .3)
    a.e("l", .06, .1, .16, .11)
    a.e("a", .44, .58, .22, .23)
    a.e("l", .49, .57, .125, .135)
    a.e("n", .56, .54, .028, .02)
    a.e("n", .47, .6, .014)
    a.e("n", .55, .61, .014)
    a.l("l", .026, .0, .1, -.16, .12, -.2, .3)
    a.e("a", -.2, .33, .035)


def tablemountain(a):
    a.p("s", -.98, 0, -.9, .2, -.74, .34, -.64, .7, .5, .72, .58, .4, .72, .28, .84, .44, .92, .24, .98, 0)
    for i in range(6):
        x = -.5 + i * .19
        a.p("b", x, .68, x + .05, .68, x + .07, .4 + .04 * (i % 3), x - .03, .34)
    for i in range(9):                                  # the "tablecloth" of cloud
        a.e("w", -.56 + i * .13, .73, .1, .06 + .02 * (i % 2))
    a.p("s", -.98, 0, -.92, .3, -.86, .42, -.76, .3, -.7, 0)
    for i in range(6):
        gable(a, -.5 + i * .17, .15, .12 + .03 * (i % 2), "amlaml"[i], 1)
    sail(a, .74, .4, "m", "a")


def lagos(a):
    a.cables("l", .011, 0, .94, .5, .86, 10, .22)
    a.p("m", -.13, 0, -.1, .22, -.025, 1, .025, 1, .1, .22, .13, 0, .07, 0, .05, .22, 0, .7, -.05, .22, -.07, 0)
    a.b("s", 0, .18, 1.9, .045)
    for x in (-.7, -.4, .4, .7):
        a.b("s", x, 0, .04, .2)
    a.palm(-.84, 0, .5, .06, "a")
    a.palm(.8, 0, .44, .1, "a")


def blackstar(a):
    a.p("m", -.6, 0, -.6, .6, .6, .6, .6, 0, .42, 0, .42, .22, .3, .36, .14, .36, .1, .2, .1, 0, -.1, 0, -.1, .2, -.14, .36, -.3, .36, -.42, .22, -.42, 0)
    a.b("s", 0, .58, 1.3, .05)
    a.b("m", 0, .63, .5, .1)
    star(a, "n", 0, .84, .19)
    a.b("a", 0, .48, 1.2, .035)
    a.b("l", 0, .43, 1.2, .035)
    a.palm(-.82, 0, .62, .04, "a")
    a.palm(.82, 0, .56, .06, "a")


def baobab(a):
    a.p("s", -.26, 0, -.18, .14, -.2, .42, -.3, .56, -.2, .56, -.1, .5, 0, .58, .1, .5, .22, .58, .3, .56, .2, .42, .18, .14, .26, 0)
    for x1, y1, x2, y2 in ((-.22, .54, -.52, .74), (-.16, .52, -.26, .86), (0, .54, .02, .92), (.16, .52, .28, .86), (.22, .54, .54, .74), (-.36, .62, -.56, .6), (.36, .64, .58, .6)):
        a.l("s", .055, x1, y1, x2, y2)
        a.e("m", x2, y2 + .02, .15, .08)
        a.e("m", x2 + .06, y2 + .08, .09, .055)
    a.b("a", -.72, 0, .22, .16)
    a.b("l", -.72, .15, .32, .2, 0)
    a.b("a", .7, 0, .2, .14)
    a.b("l", .7, .13, .29, .18, 0)


def minaret_tower(a, x):
    a.b("m", x, 0, .24, .72)
    a.b("a", x, .6, .24, .1)
    for i in range(3):
        a.b("l", x - .07 + i * .07, .62, .035, .05)
    for y in (.14, .36):
        a.p("k", x - .05, y, x - .05, y + .1, x, y + .15, x + .05, y + .1, x + .05, y)
    for i in range(4):
        a.b("m", x - .0975 + i * .065, .72, .04, .04)
    a.b("m", x, .72, .13, .16)
    a.dome("a", x, .88, .13, .08, .02)
    for y in (.985, 1.02):
        a.e("l", x, y, .02)


def minaret(a):
    minaret_tower(a, -.1)
    a.b("m", .44, 0, .7, .3)
    a.p("a", .06, .3, .16, .4, .72, .4, .82, .3)
    for i in range(5):
        x = .18 + i * .13
        a.p("k", x - .035, 0, x - .035, .14, x, .2, x + .035, .14, x + .035, 0)
    for i in range(6):
        a.e("w", -.95 + i * .13, 0, .09, .07, 0, 180)


def minaretpalm(a):
    minaret_tower(a, 0)
    a.b("m", -.46, 0, .5, .24)
    a.b("m", .5, 0, .56, .24)
    for i in range(4):
        a.b("m", -.66 + i * .12, .24, .06, .04)
        a.b("m", .3 + i * .13, .24, .06, .04)
        a.p("k", -.68 + i * .13, 0, -.68 + i * .13, .1, -.65 + i * .13, .15, -.62 + i * .13, .1, -.62 + i * .13, 0)
    a.palm(-.6, 0, .8, .06, "a")
    a.palm(.46, 0, .72, .1, "a")
    a.palm(.76, 0, .56, .04, "a")


def tokyo(a):
    a.p("s", -.95, 0, -.6, .28, -.3, .56, -.16, .62, .0, .56, .3, .28, .66, 0)
    a.p("w", -.41, .45, -.3, .56, -.16, .62, .0, .56, .13, .44, .04, .47, -.04, .4, -.14, .48, -.24, .4, -.33, .48)
    x = .36
    for f in (-1, 1):
        a.p("a", x + f * .27, 0, x + f * .13, .3, x + f * .055, .6, x + f * .02, .8, x, .8, x + f * .02, .56, x + f * .07, .3, x + f * .19, 0)
    a.b("m", x, .33, .2, .06)
    a.b("a", x, .3, .24, .035)
    a.b("m", x, .6, .11, .04)
    a.b("a", x, .8, .035, .1)
    a.l("m", .02, x, .88, x, 1.05)
    for y in (.08, .17, .45, .52, .7):
        w = .27 - y * .48 if y < .3 else .13 - (y - .3) * .24
        a.b("m" if y < .6 else "a", x, y, w * 2 - .02, .022)
    a.tower("s", .74, .18, .44, 2, 5)
    a.tower("s", .9, .14, .3, 2, 3)


def castle(a):
    a.p("s", -.62, 0, -.46, .26, .46, .26, .62, 0)
    for u in (.08, .17):
        a.l("k", .012, -.58 + u * .5, u, .58 - u * .5, u)
    y, w = .26, .78
    for i in range(4):
        a.b("m", 0, y, w * .82, .12)
        a.g(0, y + .02, w * .74, .09, max(3, 6 - i), 1)
        a.p("a", -w * .64, y + .1, -w * .5, y + .16, -w * .36, y + .21, w * .36, y + .21, w * .5, y + .16, w * .64, y + .1)
        if i in (0, 2):
            a.b("m", 0, y + .13, w * .3, .1, 0)
        y, w = y + .175, w * .78
    a.two(lambda: a.p("l", -.13, .955, -.15, 1.03, -.09, .965))
    a.b("a", 0, .93, .26, .03)
    for x, q in ((-.78, .15), (-.64, .11), (.76, .15)):
        a.e("l", x, .26, q, q * .8)
        a.b("s", x, 0, .03, .2)


def snowman(a):
    a.e("w", 0, .24, .28, .25)
    a.e("w", 0, .58, .21, .19)
    a.e("w", 0, .84, .15, .14)
    a.p("n", -.17, .92, -.14, 1.12, .14, 1.12, .17, .92)
    a.b("a", 0, .92, .38, .05)
    a.p("a", 0, .85, .2, .8, 0, .8)
    a.two(lambda: a.e("n", -.055, .89, .018))
    a.b("a", 0, .69, .28, .06)
    a.p("a", .04, .72, .1, .5, .17, .52, .13, .72)
    for y in (.6, .5, .3):
        a.e("n", 0, y, .02)
    a.l("s", .025, -.18, .6, -.46, .78)
    a.l("s", .025, .18, .6, .46, .74)
    a.pine(-.76, 0, .8)
    a.pine(.76, 0, .9)


def torii(a):
    a.two(lambda: a.b("a", -.34, 0, .08, .74, .065))
    a.b("a", 0, .56, .9, .06)
    a.p("a", -.6, .84, -.46, .76, .46, .76, .6, .84, .54, .72, .4, .7, -.4, .7, -.54, .72)
    a.p("s", -.62, .88, -.46, .8, .46, .8, .62, .88, .6, .83, .46, .755, -.46, .755, -.6, .83)
    a.b("a", 0, .6, .1, .12)
    a.two(lambda: a.b("s", -.34, 0, .12, .1))
    for i in range(8):
        a.e("w", -.84 + i * .24, 0, .14, .07, 0, 180)
    a.palm(-.8, 0, .6, .06)
    a.palm(.8, 0, .52, .06)


def seoul(a):
    a.p("s", -.98, 0, -.8, .2, -.56, .42, -.36, .4, -.1, .14, 0, 0)
    a.b("m", -.52, .4, .05, .24)
    a.b("a", -.52, .62, .12, .06)
    a.b("g", -.52, .64, .13, .02)
    a.l("m", .018, -.52, .68, -.52, .98)
    a.b("m", .26, 0, 1.0, .26)
    for x in (.0, .26, .52):
        a.b("k", x, 0, .14, .12)
        a.e("k", x, .12, .07, .07, 0, 180)
    for y, w in ((.26, .96), (.5, .74)):
        a.b("a", .26, y, w * .78, .13)
        a.g(.26, y + .02, w * .72, .09, 6, 1)
        a.p("s", .26 - w * .62, y + .19, .26 - w * .48, y + .13, .26 + w * .48, y + .13, .26 + w * .62, y + .19, .26 + w * .4, y + .24, .26 + w * .3, y + .3, .26 - w * .3, y + .3, .26 - w * .4, y + .24)
        a.b("l", .26, y + .125, w * .9, .02)


def temple(a):
    for i in range(3):
        a.b("ml"[i % 2], 0, i * .07, 1.3 - i * .2, .07)
    y = .21
    for w, r in ((.7, "a"), (.54, "a"), (.38, "a")):
        a.b("l", 0, y, w * .72, .11)
        for i in range(5):
            a.b("a", -w * .28 + w * .14 * i, y, .022, .11)
        a.p("s", -w * .6, y + .1, -w * .36, y + .2, w * .36, y + .2, w * .6, y + .1)
        a.b("m", 0, y + .1, w * 1.06, .016)
        y += .2
    a.p("s", -.2, .8, -.08, .9, 0, .98, .08, .9, .2, .8)
    a.e("l", 0, 1.0, .04)
    a.two(lambda: a.e("m", -.82, .14, .16, .15))


def greatwall(a):
    a.p("b", -.98, 0, -.6, .5, -.3, .36, .1, .66, .5, .46, .8, .7, .98, .4, .98, 0)
    pts = [(-.96, .06), (-.62, .24), (-.3, .2), (.02, .42), (.34, .34), (.66, .58)]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        a.p("m", x1, y1, x2, y2, x2, y2 - .17, x1, y1 - .17)
        n = 6
        for i in range(n):
            u = (i + .25) / n
            x, y = x1 + (x2 - x1) * u, y1 + (y2 - y1) * u
            a.b("m", x + .012, y - .01, .032, .05)
        a.l("s", .014, x1, y1 - .06, x2, y2 - .06)
    for x, y, k in ((-.62, .16, 1), (.02, .32, 1.1), (.68, .46, 1)):
        a.b("l", x, y - .14, .2 * k, .34 * k)
        for i in range(3):
            a.b("l", x - .07 * k + i * .07 * k, y - .14 + .34 * k, .04 * k, .04)
        a.b("k", x, y + .04, .05, .08)
        a.b("a", x, y - .1 + .34 * k, .24 * k, .12, .1) if k > 1 else None


def shanghai(a):
    a.two(lambda: a.l("s", .045, -.2, 0, -.05, .26))
    a.b("m", 0, .1, .1, .6, .07)
    a.e("a", 0, .27, .135)
    a.e("a", 0, .62, .1)
    a.e("a", 0, .78, .04)
    a.l("m", .024, 0, .7, 0, 1.06)
    for y in (.4, .45, .5):
        a.e("a", 0, y, .055, .025)
    a.b("g", 0, .255, .25, .025)
    a.b("g", 0, .61, .18, .02)
    a.b("s", .46, 0, .2, .84, .12)                      # the tower with an opening
    a.p("s", .4, .82, .4, .95, .52, .95, .52, .82)
    a.b("k", .46, .83, .07, .08, .085)
    a.g(.46, .05, .13, .7, 2, 9)
    a.b("s", .72, 0, .2, .6)
    a.b("s", .72, .6, .14, .08)
    a.b("s", .72, .68, .08, .07, 0)
    a.g(.72, .05, .16, .5, 2, 6)
    a.p("s", -.62, 0, -.64, .5, -.56, .74, -.42, .72, -.38, .4, -.4, 0)
    a.g(-.51, .05, .18, .58, 3, 7)


def junk(a):
    a.p("b", -.98, 0, -.7, .4, -.3, .5, .1, .4, .5, .56, .98, .2, .98, 0)
    for x, w, h in ((-.86, .14, .5), (-.68, .12, .66), (.7, .16, .82), (.88, .14, .56)):
        a.tower("b", x, w, h, 2, 6)
    a.p("b", .62, .82, .7, .95, .78, .82)
    for x, w, h, y in ((-.3, .34, .46, .28), (.08, .46, .7, .26), (.42, .28, .38, .3)):
        a.l("s", .022, x + w * .1, .16, x + w * .1, y + h)
        a.p("a", x - w * .5, y, x - w * .56, y + h * .5, x - w * .2, y + h * .92, x + w * .3, y + h, x + w * .5, y + h * .5, x + w * .46, y)
        for i in range(1, 5):
            a.l("l", .014, x - w * .53 + w * .04 * i, y + h * i / 5, x + w * .48 - w * .02 * i, y + h * i / 5)
    a.p("s", -.62, .34, -.5, .04, .44, .04, .66, .36, .5, .32, .4, .2, -.42, .2, -.5, .3)


def canton(a):
    n = 11
    for s in range(7):
        t0 = math.pi * s / 6.5
        for turn in (1.7, -1.7):
            pts = []
            for i in range(n + 1):
                u = i / n
                q = .17 - .24 * u + .26 * u * u + .0
                pts += [q * math.cos(t0 + turn * u), u * .84]
            a.l("ma"[turn < 0], .014, *pts)
    a.b("s", 0, 0, .05, .8)
    for u in (.12, .3, .5, .7, .84):
        q = .17 - .24 * u / .84 + .26 * (u / .84) ** 2
        a.e("l", 0, u, q, q * .16, line=.014)
    a.l("a", .026, 0, .84, 0, 1.08)
    for x, w, h in ((-.7, .2, .44), (-.46, .18, .6), (.42, .18, .5), (.66, .2, .62)):
        a.tower("s", x, w, h, 2, 6)


def panda(a):
    for x, h in ((-.66, 1), (-.8, .8), (.7, .96), (.56, .7), (.86, .78)):
        a.l("s", .045, x, 0, x + .02, h)
        for i in range(1, 6):
            y = h * i / 6
            a.b("w", x, y, .06, .016)
            f = 1 if i % 2 else -1
            a.p("s", x, y, x + f * .1, y + .07, x + f * .2, y + .02, x + f * .1, y + .01)
    a.e("w", 0, .28, .32, .29)
    a.p("n", -.26, .5, .26, .5, .3, .36, .1, .42, -.1, .42, -.3, .36)
    a.two(lambda: (a.e("n", -.2, .9, .085), a.e("n", -.3, .08, .15, .11), a.e("n", -.24, .3, .1, .16)))
    a.e("w", 0, .72, .27, .23)
    a.two(lambda: (a.e("n", -.11, .74, .07, .08), a.e("w", -.1, .755, .022)))
    a.e("n", 0, .65, .04, .028)
    a.l("n", .014, -.05, .605, 0, .585, .05, .605)
    a.l("a", .035, .1, .28, .34, .5)


def pagoda(a):
    y, w = .06, .62
    a.b("s", 0, 0, .8, .06)
    for i in range(6):
        a.b("l", 0, y, w * .62, .1)
        a.g(0, y + .01, w * .54, .08, 3, 1, "k" if i == 0 else "g")
        a.p("a", -w * .64, y + .14, -w * .52, y + .09, w * .52, y + .09, w * .64, y + .14, w * .4, y + .145, w * .3, y + .165, -w * .3, y + .165, -w * .4, y + .145)
        y, w = y + .145, w * .88
    a.l("l", .024, 0, .9, 0, 1.08)
    a.e("l", 0, .97, .03)
    for x, h in ((-.7, .36), (.72, .42)):
        a.b("s", x, 0, .04, h * .6)
        for dx, dy in ((-.1, .6), (.1, .7), (0, .9)):
            a.e("m", x + dx, h * dy, .16, .06)


def taipei(a):
    a.b("m", 0, 0, .36, .2, .25)
    a.g(0, .04, .22, .13, 4, 2)
    for i in range(8):
        y = .2 + i * .078
        a.b("m", 0, y, .19, .074, .27)
        a.b("s", 0, y + .066, .29, .014)
        a.b("g", 0, y + .025, .15, .02)
    a.b("m", 0, .824, .14, .06)
    a.b("a", 0, .884, .09, .04)
    a.l("a", .024, 0, .92, 0, 1.08)
    a.e("l", 0, .17, .035)
    for x, w, h in ((-.62, .2, .36), (-.4, .17, .26), (.4, .18, .3), (.64, .2, .4)):
        a.tower("s", x, w, h, 2, 4)
    a.e("b", -.7, 0, .28, .5, 0, 180)


def singapore(a):
    for x in (-.52, -.08, .36):
        a.p("m", x - .1, 0, x - .05, .64, x + .05, .64, x + .03, .3, x + .12, 0)
        a.p("s", x + .05, .64, x + .03, .3, x + .12, 0, x + .07, 0, x + .0, .3, x + .02, .64)
        a.g(x - .035, .06, .09, .52, 2, 8)
    a.p("a", -.76, .74, -.66, .64, .54, .64, .82, .74, .6, .72, -.6, .72)
    for i in range(7):
        a.e("l", -.5 + i * .16, .76, .035)
    for x, h in ((.68, .46), (.88, .36), (-.86, .4)):          # garden trees of steel
        a.b("a", x, 0, .035, h)
        for d in (-1, -.5, 0, .5, 1):
            a.l("a", .014, x, h * .7, x + d * .14, h * 1.1)
        a.e("l", x, h * 1.1, .15, .03)


def prang(a, x, k):
    a.at(x, 0, k, lambda a: (
        [a.b("ma"[i % 2], 0, i * .07, .52 - i * .062, .07) for i in range(6)],
        a.p("m", -.1, .42, -.085, .62, -.06, .8, 0, .93, .06, .8, .085, .62, .1, .42),
        [a.b("a", 0, y, .19 - (y - .42) * .16, .018) for y in (.46, .54, .62, .7, .78)], a.b("k", 0, .43, .05, .08), a.l("l", .022, 0, .9, 0, 1.05)))


def watarun(a):
    prang(a, -.46, .62)
    prang(a, .46, .62)
    prang(a, 0, 1)
    a.p("a", .56, .1, .66, .3, .74, .42, .82, .3, .94, .1)
    a.b("m", .75, 0, .3, .12)
    a.p("a", -.94, .1, -.82, .3, -.74, .42, -.66, .3, -.56, .1)
    a.b("m", -.75, 0, .3, .12)
    a.b("s", 0, 0, 1.9, .03)


def petronas(a):
    for x in (-.24, .24):
        for w, h in ((.26, .5), (.21, .66), (.16, .78), (.1, .87)):
            a.b("m", x, 0, w, h)
        a.b("a", x, .87, .07, .06, .02)
        a.l("l", .022, x, .9, x, 1.06)
        for i in range(12):
            y = .05 + i * .062
            w = .26 if y < .5 else .21 if y < .66 else .16
            a.b("g" if i % 2 else "s", x, y, w * .86, .014)
    a.b("a", 0, .4, .26, .035)
    a.l("a", .014, -.12, .28, 0, .4, .12, .28)
    for x, w, h in ((-.66, .2, .42), (.66, .2, .36), (.86, .16, .5), (-.86, .16, .3)):
        a.tower("s", x, w, h, 2, 5)


def monas(a):
    a.b("m", 0, 0, .12, .8, .05)
    a.p("m", -.34, .16, -.28, .1, .28, .1, .34, .16, .3, .18, -.3, .18)
    a.p("s", -.2, .1, -.05, .0, .05, .0, .2, .1)
    a.b("a", 0, .79, .16, .035)
    a.p("l", -.055, .825, -.07, .9, -.02, .96, 0, 1.06, .04, .97, .07, .9, .055, .825)
    for x, w, h in ((-.72, .2, .5), (-.5, .18, .38), (.5, .18, .46), (.72, .2, .6)):
        a.tower("s", x, w, h, 2, 5)
    a.palm(-.34, 0, .34, .05, "a")
    a.palm(.34, 0, .32, .06, "a")


def bali(a):
    a.two(lambda: (a.p("a", -.08, 0, -.08, .98, -.13, .92, -.15, .8, -.21, .78, -.23, .64, -.3, .62, -.33, .46, -.41, .44, -.44, .26, -.52, .24, -.56, 0),
                   [a.b("l", -.08 - w / 2, y, w, .03) for y, w in ((.22, .4), (.42, .3), (.6, .2), (.76, .12))], a.p("s", -.08, 0, -.08, .98, -.11, .94, -.11, 0)))
    for i in range(4):
        a.b("m", 0, i * .03, .5 - i * .08, .03)
    a.palm(-.76, 0, .7, .04)
    a.palm(.76, 0, .62, .06)


def conicalhat(a):
    a.p("s", -.8, .2, -.5, .05, .5, .05, .8, .2, .4, .15, -.4, .15)
    a.p("a", -.14, .14, -.12, .42, .12, .42, .16, .14)
    a.e("m", 0, .48, .07, .07)
    a.p("l", -.28, .49, 0, .76, .28, .49)
    a.l("s", .01, -.2, .52, .2, .52)
    a.l("s", .02, .2, .56, .5, .0)
    a.l("a", .03, .06, .38, .28, .4)
    for x in (-.5, .46):
        a.b("m", x, .14, .18, .08)
        for d in (-.05, 0, .05):
            a.e("a", x + d, .24, .04)
    a.p("b", -.98, 0, -.92, .5, -.8, .62, -.7, .4, -.66, 0)
    a.p("b", .62, 0, .68, .5, .8, .74, .92, .5, .98, 0)
    a.palm(-.56, .1, .6, .1)


def indiagate(a):
    a.p("m", -.36, 0, -.36, .72, .36, .72, .36, 0, .17, 0, .17, .4, .1, .5, 0, .54, -.1, .5, -.17, .4, -.17, 0)
    a.b("s", 0, .69, .82, .04)
    a.b("m", 0, .73, .7, .09)
    a.b("s", 0, .82, .74, .025)
    a.b("m", 0, .845, .5, .05)
    a.b("a", 0, .895, .3, .05, .2)
    a.two(lambda: (a.b("s", -.27, .06, .08, .26), a.b("a", -.27, .5, .13, .03), a.b("s", -.27, .56, .1, .08)))
    a.b("s", 0, 0, .9, .03)
    a.two(lambda: [(a.b("s", x, 0, .035, .16), a.e("a", x, .28, .13, .17)) for x in (-.62, -.84)])


def gateway(a):
    a.p("m", -.6, 0, -.6, .54, .6, .54, .6, 0, .48, 0, .48, .24, .42, .32, .36, .24, .36, 0, .2, 0, .2, .3, .1, .42, 0, .46, -.1, .42, -.2, .3, -.2, 0, -.36, 0, -.36, .24, -.42, .32, -.48, .24, -.48, 0)
    a.b("s", 0, .53, 1.26, .045)
    a.b("m", 0, .57, .62, .16)
    a.b("s", 0, .72, .66, .03)
    a.g(0, .6, .56, .08, 7, 1, "k")
    for x in (-.28, .28):
        a.b("m", x, .73, .1, .12)
        a.dome("a", x, .85, .13, .09, .06)
    for x in (-.55, .55):
        a.b("m", x, .57, .09, .09)
        a.dome("a", x, .66, .11, .08, .05)
    sail(a, .8, .4, "m", "l")
    a.p("s", -.98, .1, -.9, .0, -.72, 0, -.66, .12)


def tajmahal(a):
    a.b("s", 0, 0, 1.6, .07)
    a.b("m", 0, .07, .8, .36)
    a.b("m", 0, .07, .28, .42)
    a.p("k", -.09, .07, -.09, .28, 0, .4, .09, .28, .09, .07)
    a.two(lambda: (a.p("k", -.32, .1, -.32, .18, -.26, .24, -.2, .18, -.2, .1), a.p("k", -.32, .26, -.32, .34, -.26, .4, -.2, .34, -.2, .26), a.dome("m", -.28, .44, .15, .11, .05),
                   a.b("m", -.68, .07, .07, .56, .05), a.b("s", -.68, .3, .09, .02), a.b("s", -.68, .5, .08, .02), a.dome("m", -.68, .63, .08, .06, .04)))
    a.b("m", 0, .48, .28, .08)
    a.p("m", -.14, .54, -.2, .66, -.17, .78, 0, .94, .17, .78, .2, .66, .14, .54)
    a.l("l", .016, 0, .92, 0, 1.04)


def gopuram(a):
    y, w = .22, .62
    a.b("m", 0, 0, .74, .22)
    a.b("k", 0, 0, .15, .17)
    for i in range(6):
        a.b("aml"[i % 3], 0, y, w, .1, w * .9)
        n = 7 - i
        for j in range(n):
            x = -w * .4 + w * .8 * j / max(1, n - 1)
            a.b("lam"[(i + j) % 3], x, y + .015, w * .07, .06)
        a.b("s", 0, y + .095, w * .95, .014)
        y, w = y + .105, w * .86
    a.e("a", 0, y, .15, .1, 0, 180)
    for i in range(5):
        a.l("l", .018, -.1 + i * .05, y + .07, -.1 + i * .05, y + .16)
    a.two(lambda: (a.b("m", -.66, 0, .5, .17), a.b("a", -.66, .17, .54, .03)))
    a.palm(-.8, 0, .56, .06, "s")
    a.palm(.8, 0, .5, .06, "s")


def howrah(a):
    pts = [(-1, .22), (-.76, .4), (-.5, .92), (-.3, .62), (0, .48), (.3, .62), (.5, .92), (.76, .4), (1, .22)]
    a.l("m", .04, *(v for q in pts for v in q))
    a.b("s", 0, .18, 2, .05)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        for u in (0, .5):
            x, y = x1 + (x2 - x1) * u, y1 + (y2 - y1) * u
            q, t = x1 + (x2 - x1) * (u + .5), y1 + (y2 - y1) * (u + .5)
            a.l("m", .016, x, y, x, .22)
            a.l("m", .014, x, y, q, .22) if x < 0 else a.l("m", .014, x, .22, q, t)
    a.two(lambda: (a.l("m", .05, -.5, 0, -.5, .92), a.b("a", -.5, 0, .15, .12)))
    sail(a, 0, .16)


def stupa(a):
    for i in range(3):
        a.b("ms"[i % 2], 0, i * .05, 1.1 - i * .1, .05)
    a.e("m", 0, .15, .4, .46, 0, 180)
    a.b("m", 0, .59, .18, .09)
    a.b("s", 0, .675, .21, .02)
    a.b("l", 0, .69, .11, .3, 0)
    a.l("l", .016, 0, .96, 0, 1.05)
    a.b("a", 0, .15, .8, .03)
    a.p("k", -.05, .15, -.05, .26, 0, .32, .05, .26, .05, .15)
    a.palm(-.74, 0, .86, .06, "a")
    a.palm(.72, 0, .74, .08, "a")


def everest(a):
    peak(a, -.6, .84, .74)
    peak(a, .62, .84, .8)
    peak(a, .02, 1.0, 1.02)
    a.e("m", -.02, .08, .24, .22, 0, 180)
    a.b("m", -.02, 0, .6, .08)
    a.b("l", -.02, .29, .14, .1)
    a.e("n", -.05, .34, .014)
    a.e("n", .01, .34, .014)
    a.b("l", -.02, .39, .12, .2, 0)
    for f in (-1, 1):
        for i in range(8):
            u = i / 8
            x, y = -.02 + f * .84 * u, .58 - .42 * u - .12 * math.sin(math.pi * u)
            a.b("alms"[i % 4], x + f * .05, y - .085, .065, .07)
        a.l("s", .01, *(v for i in range(9) for u in [i / 8] for v in (-.02 + f * .84 * u, .58 - .42 * u - .12 * math.sin(math.pi * u))))


def sydney(a):
    a.e("s", -.1, .16, .82, .7, 0, 180, line=.035)             # the bridge behind
    a.e("s", -.1, .16, .82, .56, 8, 172, line=.022)
    for i in range(1, 16):
        t = math.pi * i / 16
        a.l("s", .01, -.1 + .82 * math.cos(t), .16 + .7 * math.sin(t), -.1 + .82 * math.cos(t), .2)
    a.b("s", -.1, .17, 1.76, .04)
    for x in (-.92, .74):
        a.b("s", x, 0, .1, .42)
    a.b("a", .14, 0, 1.3, .1)
    a.b("l", .14, .1, 1.16, .03)
    for x, w, h, f in ((.62, .3, .3, -1), (.42, .4, .46, -1), (.2, .56, .78, 1), (-.1, .48, .6, 1), (-.34, .36, .4, 1)):   # each shell overlaps the one before
        at = lambda *v: [c for u, y in zip(v[::2], v[1::2]) for c in (x + f * u * w, .12 + y * h)]
        a.p("k", *at(.36, 1, .4, .7, .44, .36, .5, 0, .2, 0, .16, .4, .2, .8))
        a.p("m", *at(-.5, 0, -.45, .34, -.28, .66, 0, .9, .36, 1, .22, .7, .17, .36, .22, 0))
        a.l("s", .012, *at(-.2, 0, -.1, .5, .3, .97))


def kangaroo(a):
    a.p("s", .1, 0, .2, .2, .34, .3, .8, .3, .92, .18, .98, 0)
    a.p("m", -.5, .3, -.44, .5, -.3, .64, -.12, .74, -.02, .86, .02, .92, .02, 1.04, .07, .95, .11, 1.04, .13, .93, .26, .86, .25, .81, .12, .79, .08, .68, .06, .52, -.06, .42, -.12, .26, -.3, .22)
    a.p("m", -.46, .4, -.7, .14, -.94, .04, -.96, .0, -.7, .04, -.38, .24)
    a.p("m", -.4, .3, -.2, .2, -.28, .06, -.02, .06, -.02, .0, -.38, .0, -.34, .14)
    a.l("m", .035, .04, .6, .14, .48, .2, .5)
    a.p("s", -.36, .42, -.2, .46, -.12, .3, -.24, .2, -.36, .26)
    a.e("n", .13, .87, .013)


def auckland(a):
    a.b("m", 0, 0, .13, .52, .07)
    a.p("a", -.14, .58, -.08, .52, .08, .52, .14, .58, .12, .64, -.12, .64)
    a.b("g", 0, .575, .25, .025)
    a.b("m", 0, .64, .07, .14)
    a.b("s", 0, .72, .12, .025)
    a.l("a", .03, 0, .78, 0, 1.08)
    for x, w, h in ((-.36, .18, .36), (.34, .18, .42), (.54, .16, .28)):
        a.tower("s", x, w, h, 2, 4)
    sail(a, -.7, .62)
    sail(a, .8, .5, "l", "m")


def sheep(a):
    peak(a, -.5, .9, .92)
    peak(a, .5, .9, .8)
    for x, k, f in ((-.1, 1, 1), (.58, .66, -1), (-.66, .6, 1)):
        a.at(x, 0, k * .62, lambda a: ([a.b("n", u, 0, .06, .2) for u in (-.26, -.14, .12, .24)], [a.e("w", u, v, .19, .17) for u, v in ((-.26, .34), (-.08, .44), (.14, .42), (.28, .32), (0, .28), (-.14, .26))],
                                       a.e("n", .44, .44, .11, .13), a.e("n", .34, .5, .07, .03), a.e("w", .4, .56, .1, .07)), f)


def bora(a):
    a.p("s", -.7, .06, -.5, .3, -.36, .4, -.26, .7, -.16, .94, .0, .98, .1, .78, .16, .5, .34, .34, .6, .2, .76, .06)
    a.p("b", .0, .98, .1, .78, .16, .5, .34, .34, .6, .2, .76, .06, .1, .06, .02, .5)
    for x, k in ((-.62, .8), (.06, .95), (.68, .8)):
        a.at(x, 0, k * .62, lambda a: ([a.b("k", u, 0, .035, .26) for u in (-.24, 0, .24)], a.b("k", 0, .24, .7, .04), a.b("a", 0, .28, .48, .18), a.p("l", -.4, .42, 0, .8, .4, .42), a.b("k", 0, .28, .12, .14)))
    a.b("s", 0, 0, 1.9, .03)


def outrigger(a):
    a.p("a", -.6, .26, -.44, .1, .4, .1, .58, .3, .4, .2, -.42, .18)
    a.p("s", -.54, .06, -.4, .02, .42, .02, .54, .07, .4, .06)
    for x in (-.24, .24):
        a.l("s", .02, x, .18, x - .03, .05)
    a.l("s", .025, -.08, .18, .06, .92)
    a.p("m", -.34, .26, .1, 1.02, .4, .54, .34, .3)
    a.p("l", -.2, .5, -.08, .7, .36, .5, .345, .36)
    a.palm(-.76, 0, .84, .06)
    a.palm(.74, 0, .7, .1)


# ---- cities without a landmark: a skyline for each size, three of each, so that two neighbors on the board seldom match

def building(a, r, x, w, h, top="flat", nx=2, ny=5):
    """One plain building. top: flat, step, spire, slant, round or point."""
    if top == "step":
        a.tower(r, x, w, h * .74, nx, ny)
        a.tower(r, x, w * .66, h * .2, max(1, nx - 1), 2, h * .74)
        a.b(r, x, h * .94, w * .34, h * .06)
    elif top == "spire":
        a.tower(r, x, w, h * .8, nx, ny)
        a.b(r, x, h * .8, w * .6, h * .06, w * .3)
        a.b("a", x, h * .86, w * .14, h * .14, 0)
    elif top == "slant":
        a.p(r, x - w / 2, 0, x - w / 2, h, x + w / 2, h * .84, x + w / 2, 0)
        a.g(x, h * .05, w * .86, h * .74, nx, ny)
    elif top == "round":
        a.b(r, x, 0, w, h - w / 2)
        a.e(r, x, h - w / 2, w / 2, a=0, b=180)
        a.g(x, h * .05, w * .8, h - w * .6 - h * .05, nx, ny)
    elif top == "point":
        a.tower(r, x, w, h * .84, nx, ny)
        a.b("a", x, h * .84, w, h * .16, 0)
    else:
        a.tower(r, x, w, h, nx, ny)


def row(a, buildings):
    for one in buildings:
        building(a, *one)


def house(a, x, w, h, wall="m", roof="a"):
    a.b(wall, x, 0, w, h * .6)
    a.p(roof, x - w * .6, h * .58, x, h, x + w * .6, h * .58)
    a.b("g", x - w * .2, h * .2, w * .2, h * .2)
    a.b("k", x + w * .2, 0, w * .18, h * .36)


def tree(a, x, h, r="s"):
    a.b("k", x, 0, h * .1, h * .4)
    a.e(r, x, h * .64, h * .3, h * .36)


def large1(a):
    row(a, [("b", -.5, .2, .6), ("b", .1, .2, .72), ("b", .62, .2, .56), ("s", -.84, .2, .42), ("m", -.62, .2, .68, "step"), ("s", -.38, .2, .56, "slant"), ("m", -.12, .22, 1, "spire", 2, 7),
            ("s", .13, .2, .7), ("m", .37, .22, .86, "slant", 2, 6), ("s", .6, .2, .5, "round"), ("m", .82, .2, .62, "step")])


def large2(a):
    row(a, [("b", -.7, .2, .5), ("b", -.02, .24, .66), ("b", .7, .18, .6), ("m", -.84, .22, .56, "flat"), ("s", -.6, .2, .78, "round", 2, 6), ("m", -.35, .22, .62, "slant"), ("s", -.12, .18, .84, "point", 2, 6),
            ("m", .12, .24, 1, "step", 3, 7), ("s", .37, .2, .6), ("m", .6, .2, .82, "spire", 2, 6), ("s", .84, .2, .46, "slant", 2, 4)])


def large3(a):
    row(a, [("b", -.3, .2, .62), ("b", .4, .22, .7), ("s", -.84, .2, .5, "step", 2, 4), ("m", -.62, .18, .74), ("s", -.41, .18, .9, "slant", 2, 6), ("m", -.19, .2, .58, "round", 2, 4), ("s", .04, .2, .72, "step"),
            ("m", .29, .24, 1.0, "round", 3, 7), ("s", .54, .2, .66, "point"), ("m", .79, .26, .48, "flat", 3, 4)])
    a.l("a", .014, -.62, .74, -.62, .92)


def medium1(a):
    row(a, [("b", -.3, .24, .46), ("b", .5, .24, .4), ("s", -.8, .24, .3, "flat", 2, 3), ("m", -.52, .24, .5, "step", 2, 4), ("s", -.24, .24, .38, "flat", 2, 3), ("m", .04, .24, .76, "spire", 2, 6), ("s", .32, .26, .46, "slant", 2, 4),
            ("m", .6, .24, .34, "flat", 2, 3), ("s", .84, .18, .26, "flat", 2, 2)])


def medium2(a):
    row(a, [("b", .1, .3, .44), ("m", -.8, .26, .34, "flat", 3, 3), ("s", -.52, .22, .52, "flat", 2, 4), ("m", .3, .22, .7, "point", 2, 5), ("s", .56, .24, .44, "round", 2, 3), ("m", .82, .22, .3, "flat", 2, 2)])
    a.b("m", -.14, 0, .44, .28)                                # a town hall with a dome
    for x in (-.29, -.19, -.09, .01):
        a.b("k", x, .04, .035, .18)
    a.b("s", -.14, .28, .26, .08)
    a.e("a", -.14, .36, .12, .15, 0, 180)
    a.b("l", -.14, .5, .02, .12)


def medium3(a):
    row(a, [("b", -.55, .3, .42), ("b", .2, .24, .5), ("s", -.84, .2, .28, "flat", 2, 2), ("m", -.58, .24, .44, "slant", 2, 4), ("s", -.3, .2, .56, "step", 2, 4), ("m", -.04, .24, .4, "flat", 2, 3), ("s", .5, .24, .48, "flat", 2, 4), ("m", .8, .28, .34, "flat", 3, 3)])
    a.b("m", .24, 0, .16, .56)                                 # a clock tower
    a.b("s", .24, .56, .2, .03)
    a.b("a", .24, .59, .18, .2, 0)
    a.e("l", .24, .46, .055)
    a.l("k", .012, .24, .49, .24, .46, .265, .45)


def small1(a):
    for x, h in ((-.92, .26), (.02, .22), (.93, .28)):
        tree(a, x, h)
    house(a, -.66, .26, .3)
    house(a, .28, .26, .28, "s", "l")
    house(a, .68, .28, .32)
    a.b("w", -.24, 0, .34, .26)                                # a church
    a.p("a", -.43, .25, -.24, .42, -.05, .25)
    a.b("w", -.24, .2, .12, .28)
    a.b("a", -.24, .48, .14, .24, 0)
    a.b("k", -.24, 0, .07, .13)
    a.b("g", -.24, .32, .05, .09)


def small2(a):
    for x, h in ((-.93, .24), (-.42, .3), (.9, .26)):
        tree(a, x, h)
    for u in (-.12, 0, .12):                                   # a water tower
        a.l("k", .018, .14 + u * 1.1, 0, .14 + u * .8, .46)
    a.l("k", .012, .02, .12, .24, .34)
    a.l("k", .012, .26, .12, .04, .34)
    a.b("m", .14, .44, .34, .16)
    a.b("s", .14, .44, .34, .04)
    a.b("a", .14, .6, .38, .1, 0)
    house(a, -.68, .28, .3)
    house(a, -.16, .24, .26, "s", "l")
    house(a, .5, .26, .3)
    house(a, .74, .2, .24, "s", "l")


def small3(a):
    for x, h in ((-.94, .3), (.3, .24), (.92, .24)):
        tree(a, x, h)
    for x, w, h, r, top in ((-.7, .24, .3, "m", "a"), (-.46, .24, .36, "s", "l"), (-.22, .24, .28, "m", "a"), (.54, .26, .32, "s", "l"), (.8, .2, .28, "m", "a")):   # shop fronts
        a.b(r, x, 0, w, h)
        a.b(top, x, h, w * 1.08, .03)
        a.g(x, h * .56, w * .8, h * .34, 2, 1)
        a.b("k", x, 0, w * .7, h * .3)
        a.b(top, x, h * .34, w * .84, .035)
    a.b("m", .08, 0, .2, .42)                                  # a town hall with a small bell tower
    a.b("s", .08, .42, .12, .1)
    a.b("a", .08, .52, .15, .18, 0)
    a.b("k", .08, 0, .08, .16)
    a.e("l", .08, .3, .04)
