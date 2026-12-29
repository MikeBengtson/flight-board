"""Draws one of the owner's airports: the field with everything on and around it, and who is landing and leaving.

It always looks up to date, whatever decade the other views wear, because airports change. The amount of detail changes its
look instead: plain when elegant, an illustrated map under the airport's own weather when casual, a full scope when dense. A filled aircraft was heard by the board's own radio; an outlined one comes
from the internet.
"""
import json
import math
import random

from PIL import Image, ImageChops, ImageDraw

from . import depth
from .airfield import across, directions, words
from .geo import NM_PER_MI, bearing, distance_nm
from .pen import load, wide
from .radar import PER_MI, where
from .scenery import scene
from .scope import ALERT, ARROW, KINDS, PLANE, SKINS, View, blended, dashes, mix

LABELS = 20      # so many aircraft get words; the others stay plain
CREDIT = "Airport map: OpenStreetMap contributors"
EXPECT = ("flight", "this flight"), ("city", "same city")   # why a departure will probably be heard at home, in the words over the list


# What differs from the 2020s skin of the radar. asphalt: runways. By day, elegant and casual are light.
LOOKS = {("elegant", False): {"back": (222, 226, 233), "face": (240, 242, 246), "ink": (28, 36, 52), "grid": (176, 186, 202), "mark": (34, 74, 190), "panel": (250, 251, 253), "beam": (150, 176, 220), "asphalt": (58, 66, 82), "heights": False},
         ("elegant", True): {"back": (10, 12, 17), "face": (18, 21, 28), "ink": (232, 236, 244), "grid": (62, 70, 86), "mark": (150, 176, 255), "panel": (25, 29, 38), "beam": (84, 108, 160), "asphalt": (206, 212, 224), "heights": False},
         ("casual", False): {"back": (84, 122, 104), "face": (178, 205, 150), "ink": (30, 42, 46), "grid": (138, 158, 130), "mark": (186, 52, 38), "panel": (253, 249, 238), "beam": (92, 160, 206), "asphalt": (66, 72, 84), "heights": False},
         ("casual", True): {"back": (12, 22, 34), "face": (26, 50, 58), "ink": (240, 240, 226), "grid": (66, 96, 100), "mark": (255, 196, 92), "panel": (20, 32, 48), "beam": (60, 110, 170), "asphalt": (190, 196, 204), "heights": False}}


def skin(look, night):
    return {**SKINS["2020s"], "asphalt": None, **LOOKS.get((look["mode"], bool(night)), {})}


class Field(View):
    KIND = "airport"

    def __init__(self, w, h, look):
        super().__init__(w, h, look)
        self.upright = h > w
        slim = h > w * 1.7   # a phone: the lists stand below each other, and everything is larger
        self.two = self.upright and not slim
        self.map = (0, 0, w, round(h * (.4 if slim else .54))) if self.upright else (0, 0, round(w * .6), h)
        self.side = (0, self.map[3], w, h - self.map[3]) if self.upright else (self.map[2], 0, w - self.map[2], h)
        self.u = min(self.map[2], self.map[3]) / (560 if slim else 1000)
        self.SOFT = {"elegant": .4, "casual": .35}.get(look["mode"], .6)   # up close the land is only a hint
        self.mid, self.r = (self.map[2] / 2, self.map[3] / 2), min(self.map[2], self.map[3]) * .47
        self.sheet, self.field, self.runs = None, None, []
        self.night, self.mode, self.scenes = None, look["mode"], {}

    def dress(self):
        """By night the colors change, so everything is drawn again."""
        if self.night != bool(self.state.get("night")):
            self.night = bool(self.state.get("night"))
            self.s, self.sheet = skin(self.look, self.night), None
            self.base.clear()

    def countryside(self, im, clear):
        """Fields and trees around the airport, as on an illustrated map. The same for each airport every time. clear: how far from the middle no tree stands."""
        rnd, d, (w, h), u, s = random.Random(self.state["code"]), ImageDraw.Draw(im), im.size, self.u, self.s
        for _ in range(46):
            x, y, a, b, turn = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(40, 120) * u, rnd.uniform(30, 90) * u, rnd.uniform(0, math.pi)
            c = mix(s["face"], rnd.choice(((226, 214, 140), (120, 168, 104), (196, 190, 120), (146, 190, 126)) if not self.night else ((40, 74, 72), (18, 38, 48), (48, 70, 58))), rnd.uniform(.2, .5))
            d.polygon([(x + p * math.cos(turn) - q * math.sin(turn), y + p * math.sin(turn) + q * math.cos(turn)) for p, q in ((-a, -b), (a, -b), (a, b), (-a, b))], fill=c)
        tree = (96, 142, 88) if not self.night else (34, 70, 66)
        for _ in range(60):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            if math.hypot(x - self.mid[0], y - self.mid[1]) < clear:
                continue
            for _ in range(rnd.randint(2, 7)):
                a, b, r = x + rnd.uniform(-22, 22) * u, y + rnd.uniform(-16, 16) * u, rnd.uniform(4, 8) * u
                d.ellipse([a - r + 2 * u, b - r + 3 * u, a + r + 2 * u, b + r + 3 * u], fill=mix(tree, (0, 0, 0), .3))
                d.ellipse([a - r, b - r, a + r, b + r], fill=mix(tree, s["face"], rnd.uniform(0, .4)))

    def sky(self, w, h):
        """The airport's own weather, over a skyline."""
        air = self.state["weather"] or {}
        key = air.get("sky"), (air.get("knots") or 0) // 8, w, h
        if key not in self.scenes:
            self.scenes = {key: scene("20", "city", (w, h), 0, key[0], key[1] * 8, self.night, 7)}
        return self.scenes[key]

    def spot(self, distance, at, reach=None):
        x, y = where(distance * self.per, at, self.r / (reach or self.state["range"]))
        return self.mid[0] + x, self.mid[1] + y

    def place(self, lat, lon):
        """Where a place on the airport's map is on the picture."""
        a, b = self.state["middle"]
        return self.spot(distance_nm(a, b, lat, lon) / NM_PER_MI, bearing(a, b, lat, lon))

    def ground(self, reach):
        """The empty airport: roads around it, aprons, taxiways, terminals and runways."""
        key = reach, self.state["code"], len(self.state["map"])
        if key in self.base:
            return self.base[key]
        s, k, (_, _, w, h), u = self.s, 2, self.map, self.u
        self.field = json.loads(self.state["map"])
        self.runs = directions(self.field["runways"])
        light = sum(s["face"]) > 300
        im = Image.new("RGB", (w, h), s["face"])
        if self.mode == "casual":
            self.countryside(im, 2.6 * self.per / reach * self.r)
        else:
            im.paste(mix(s["face"], (0, 0, 0) if light else s["grid"], .06 if light else .16), (0, 0), Image.radial_gradient("L").resize((w, h)))
        self.chart(im, reach, lambda d, b: self.spot(d, b, self.per), Image.new("L", (w * k, h * k), 255), u)
        near = self.per * 2 / reach   # how close in the view is: 1 when two miles reach the edge
        big = lambda line: [(x * k, y * k) for x, y in (self.place(*p) for p in line)]
        feet = self.r / reach * self.per / 5280   # dots for each foot

        def layer(color, draw):
            m = Image.new("L", (w * k, h * k))
            draw(ImageDraw.Draw(m))
            im.paste(color, (0, 0), m.reduce(k))
        layer(mix(s["face"], s["ink"], .13), lambda d: [d.polygon(big(p), fill=255) for p in self.field["apron"] if len(p) > 2])
        if near > .15:   # from farther out they would only be a smudge
            layer(mix(s["face"], s["grid"], .95 if near > .5 else .6), lambda d: [d.line(big(p), fill=255, width=max(1, round(max(75 * feet, 1.1 * u) * k)), joint="curve") for p in self.field["taxiway"]])
        layer(mix(s["face"], s["beam"], .55), lambda d: [d.polygon(big(p), fill=255) for p in self.field["terminal"] if len(p) > 2])
        for r in self.field["runways"]:
            line, thick = big(r["ends"]), max(r["feet"] * feet, 3.4 * u) * k
            layer(mix(s["face"], (0, 0, 0), .35), lambda d: d.line(line, fill=255, width=round(thick + 5 * u)))
            layer(s["asphalt"] or mix(s["face"], s["ink"], .85), lambda d: d.line(line, fill=255, width=round(thick)))
            if near > .5:
                layer((245, 245, 245) if light else s["face"], lambda d: dashes(d, line, 11 * u * k, 255, max(1, round(1.2 * u * k))))
        d, faint = ImageDraw.Draw(im), mix(s["grid"], s["ink"], .35)
        for i in (1, 2):
            q = self.r * i / 2
            d.ellipse([self.mid[0] - q, self.mid[1] - q, self.mid[0] + q, self.mid[1] + q], outline=mix(s["face"], s["grid"], .55), width=max(1, round(1.2 * u)))
            self.note(d, reach, (self.mid[0], self.mid[1] + q - 5 * u), f"{reach * i / 2:g} {self.look['distance_unit']}", font=load("strong", max(9, round(14 * u))), fill=faint, anchor="ms")
        x, y = w - 34 * u, 60 * u
        d.polygon([(x, y - 26 * u), (x + 9 * u, y + 4 * u), (x, y - 2 * u), (x - 9 * u, y + 4 * u)], fill=faint)
        d.text((x, y + 24 * u), "N", font=load("strong", round(20 * u)), fill=faint, anchor="ms")
        im = blended(im) if self.few else im
        if len(self.base) > 2:
            self.base.clear()
        self.base[key] = im
        return im

    def names(self, d, tone):
        """Each runway's number beyond its end. The ones in use stand out, with their approach drawn out to where flights line up."""
        s, u, use, boxes = self.s, self.u, self.state["runways"], []
        mark = s["mark"] if s["rim"] != "bevel" else s["ink"]
        for name, start, end, way in self.runs:
            (x, y), landing, busy = self.place(*start), name in use["landing"], name in use["landing"] + use["leaving"]
            a = math.radians(way + 180)
            if landing:
                far = min(8, self.state["range"] / self.per * .8) * self.per / self.state["range"] * self.r
                tip = x + math.sin(a) * far, y - math.cos(a) * far
                dashes(d, [(x, y), tip], 9 * u, tone(mark, .55), max(1, round(1.6 * u)))
            at, px = (19 if busy else 15) * u, (18 if busy else 13) * u
            place = x + math.sin(a) * at, y - math.cos(a) * at
            box = d.textbbox(place, name, font=load("strong", max(9, round(px))), anchor="mm")
            if any(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in boxes) and not busy:
                continue
            if busy:
                g = 3.5 * u
                d.rounded_rectangle([box[0] - g, box[1] - g, box[2] + g, box[3] + g], 3 * u, fill=tone(s["face"]), outline=tone(mark), width=max(1, round(1.4 * u)))
            d.text(place, name, font=load("strong", max(9, round(px))), fill=tone(mark if busy else s["ink"], 1 if busy else .6), anchor="mm")
            boxes.append(box)
        return boxes

    def lines(self, t):
        out = super().lines(t)
        if len(out) > 2:
            out[2] = " ".join(x for x in (t.get("phase"), t.get("type")) if x) or out[2]
        return out if not t["ground"] else out[:1]

    def craft(self, d, t, x, y, tone, size):
        c, turn, k = self.color(t), math.radians(t["track"] or 0), size * self.u
        if t["track"] is None:
            return d.ellipse([x - 3.5 * k, y - 3.5 * k, x + 3.5 * k, y + 3.5 * k], fill=tone(c))
        shape = [(x + (a * math.cos(turn) - b * math.sin(turn)) * k, y + (a * math.sin(turn) + b * math.cos(turn)) * k) for a, b in (PLANE if size > .7 else ARROW)]
        d.polygon(shape, fill=tone(c, .95 if t["heard"] else .28))
        if not t["heard"]:
            d.line([*shape, shape[0], shape[1]], fill=tone(c), width=max(1, round(1.5 * self.u)), joint="curve")

    def tag(self, d, t, words, box, tip, px, x, y, tone, k):
        """Labels on a small card. The dense look keeps those of the scope."""
        if self.mode == "dense":
            return super().tag(d, t, words, box, tip, px, x, y, tone, k)
        s, u, picked = self.s, self.u, t["hex"] == self.state.get("picked")
        d.line([x, y, *tip], fill=tone(s["ink"], .5), width=max(1, round(1.2 * u)))
        d.rounded_rectangle([box[0] + 1.5 * u, box[1] + 2.5 * u, box[2] + 2 * u, box[3] + 3 * u], 5 * u, fill=mix(s["face"], (0, 0, 0), .3))
        d.rounded_rectangle(box, 5 * u, fill=s["panel"], outline=ALERT if t.get("alert") else s["mark"] if picked or t.get("follow") else mix(s["panel"], s["ink"], .25), width=max(1, round((2 if picked else 1) * u)))
        self.ladder(d, t, box, px, s["panel"])
        for i, line in enumerate(words):
            d.text((box[0] + 4 * u, box[1] + 2 * u + px * (.92 + 1.12 * i)), line, font=load(s["face_name"] if not i else "plain", px), fill=s["ink"] if not i else mix(s["ink"], s["panel"], .25), anchor="ls")

    def scene(self):
        self.dress()
        s, u, reach = self.s, self.u, self.state["range"]
        im = Image.new("RGB", (self.w, self.h), s["back"])
        part = self.ground(reach).copy()
        d, tone = ImageDraw.Draw(part), lambda c, more=1: mix(s["face"], c, more)
        boxes = self.names(d, tone)
        w, h = self.map[2:]
        flights = [(t, *self.spot(t["distance"], t["bearing"])) for t in self.state["targets"]]
        flights = [f for f in flights if -5 < f[1] < w + 5 and -5 < f[2] < h + 5]
        close = reach / self.per <= 3
        for t, x, y in sorted(flights, key=lambda f: (f[0]["hex"] == self.state.get("picked"), not f[0]["ground"], f[0]["way"] is not None)):
            if self.look["radar_trails"] == "on" and not t["ground"] and (t["way"] or t["heard"]) and self.mode != "elegant":
                old = [self.spot(p[0], p[1]) for p in t["trail"]]
                for i, (a, b) in enumerate(old):
                    d.ellipse([a - 1.6 * u, b - 1.6 * u, a + 1.6 * u, b + 1.6 * u], fill=tone(self.color(t), .15 + .5 * i / max(1, len(old))))
            passing = not t["ground"] and not t["way"] and t["hex"] != self.state.get("picked")
            self.craft(d, t, x, y, (lambda c, more=1: tone(c, more * .5)) if passing else tone, (.85 if close else .42) if t["ground"] else .85 if passing else 1.25)
            if t.get("follow"):   # it can be followed from here into the sky over the house
                a = 16 * u
                d.ellipse([x - a, y - a, x + a, y + a], outline=tone(s["mark"] if s["rim"] != "bevel" else s["ink"], .8), width=max(1, round(1.8 * u)))
            self.pick(d, t, x, y, tone, 20)
        named = [f for f in flights if f[0]["hex"] == self.state.get("picked") or (f[0]["way"] or self.mode == "dense" and f[0]["distance"] < 15) and not f[0]["ground"] or close and f[0]["ground"] and (f[0]["speed"] or 0) >= 3]
        named = sorted(named, key=lambda f: (f[0]["hex"] != self.state.get("picked"), f[0]["ground"], f[0]["distance"]))[:LABELS]
        title = [(0, 0, 30 * u + wide("strong", self.state["name"]) * 34 * u, 84 * u), (w - 70 * u, 0, w, 100 * u)]
        self.lamps = {}
        for one in self.labels(named, 16, (w - 8 * u, h), keep=title + boxes):
            self.tag(d, *one, tone, 1)
        say = lambda x, y, text, px, face, fill, anchor="ls": d.text((x, y), text, font=load(face, max(9, round(px * u))), fill=fill, anchor=anchor)
        mark, dim = s["mark"] if s["rim"] != "bevel" else s["ink"], mix(s["ink"], s["face"], .3)
        if self.mode == "casual":   # the ground is busy, so the title stands on a card
            d.rounded_rectangle([12 * u, 10 * u, 40 * u + max(wide("strong", self.state["name"]) * 34, 330, wide("strong", self.state.get("say") or "") * 18) * u, 90 * u], 10 * u, fill=mix(s["panel"], s["face"], .08))
        say(26 * u, 48 * u, self.state["name"], 34, "strong", mark)
        count = sum(not t["ground"] for t, _, _ in flights)
        note = self.state.get("say") or (self.state["problem"] if self.state["problem"] else f"{count} in the air here.  {self.state['ground']} on the ground." if self.state["source"] or self.state["heard"] else "Asking who is around")
        say(26 * u, 76 * u, note, 18, "strong" if self.state.get("say") else "plain", mark if self.state.get("say") else dim)
        if not self.state["mapped"]:
            say(w / 2, h - 60 * u, "The map of the runways is on its way", 18, "plain", dim, "ms")
        say(w - 14 * u, h - 14 * u, CREDIT, 13, "plain", mix(s["ink"], s["face"], .5), "rs")
        moved = lambda lamp: [lamp[0] + self.map[0], lamp[1] + self.map[1], *lamp[2:]]
        self.spots = {t["hex"]: [round(x) + self.map[0], round(y) + self.map[1], round(38 * u), bool(t.get("alert")), moved(self.lamp(t, x, y, 18))] for t, x, y in flights if t["heard"] and t.get("bars")}
        im.paste(part, self.map[:2])
        im.paste(self.panel(), self.side[:2])
        if not self.upright:
            ImageDraw.Draw(im).line([(self.map[2], 0), (self.map[2], self.h)], fill=mix(s["back"], (0, 0, 0), .5), width=max(1, round(2 * u)))
        return im

    def panel(self):
        s, state, look = self.s, self.state, self.look
        w, h = self.side[2:]
        v = w / 700 if not self.two else w / 1180
        W, H, pad = w / v, h / v, 34
        light = sum(s["panel"]) > 420
        if not self.sheet:
            im, edge = Image.new("RGB", (w, h), s["back"]), 13 * v
            depth.raised(im, (edge, edge, w - 2 * edge, h - 2 * edge), (4 if s["rim"] == "bevel" else 12) * v, s["panel"], v, .45, .7 if light else .22, .3)
            self.sheet = blended(im) if self.few else im
        im = self.sheet.copy()
        d = ImageDraw.Draw(im)
        ink = (24, 28, 40) if light else s["ink"]
        mark = ink if s["rim"] == "bevel" or light else s["mark"]
        dim = mix(ink, s["panel"], .36)

        def say(x, y, text, px, face="plain", fill=None, anchor="ls", room=None):
            text, font = str(text), load(face, max(8, round(px * v)))
            while room and len(text) > 1 and d.textlength(text, font=font) > room * v:
                text = text[:-2].rstrip() + "…"
            d.text((round(x * v), round(y * v)), text, font=font, fill=fill or ink, anchor=anchor)
            return d.textlength(text, font=font) / v
        air, use, right = words(state["weather"], look), state["runways"], W - pad
        # the airport's own weather, then the runways
        if self.mode == "casual":
            art = (round(w - 26 * v), round(80 * v))
            sky = self.sky(*art)
            im.paste(sky, (round(13 * v), round(13 * v)), depth.shape(*art, 12 * v))
            d = ImageDraw.Draw(im)
            fresh = (24, 30, 52) if sum(sky.resize((1, 1)).getpixel((0, 0))) > 500 else (255, 255, 255)
            say(pad, 72, state["code"], 48, "strong", fresh)
            air = air and {**air, "category": None, "fresh": fresh}
        else:
            say(pad, 72, state["code"], 48, "strong", mark)
        if air:
            x = right
            if air["category"]:
                size = wide("strong", air["category"]) * 19 + 22
                d.rounded_rectangle([(right - size) * v, 38 * v, right * v, 68 * v], 6 * v, outline=ink, width=max(1, round(2 * v)))
                say(right - size / 2, 60, air["category"], 19, "strong", anchor="ms")
                x -= size + 14
            say(x, 60, air["words"], 20, "strong" if self.mode == "casual" else "plain", air.get("fresh") or dim, "rs", x - pad - 150)
        cells = [("Landing on", "  ".join(use["landing"]) or "–"), ("Leaving from", "  ".join(use["leaving"]) or "–"), ("Wind", air and air["wind"] or "–"), ("Clouds from", air and air["ceiling"] or "–"), ("Visibility", air and air["visibility"] or "–")]
        way = next((r[3] for r in self.runs if r[0] in use["landing"]), None)
        side = across(way, state["weather"]) if way is not None else None
        if side:
            knots = {"kt": 1, "mph": 1.15078, "km/h": 1.852}[look["speed_unit"]]
            cells.append(("Across the runway", f"{round(side[1] * knots)} {look['speed_unit']}"))
        across_, step = (6 if self.two else 3), (right - pad) / (6 if self.two else 3)
        for i, (name, value) in enumerate(cells):
            x, y = pad + step * (i % across_), 112 + 62 * (i // across_)
            say(x, y, name, 16, "plain", dim, room=step - 10)
            px = 25
            while px > 15 and wide("strong", value) * px > step - 12:
                px -= 1
            say(x, y + 28, value, px, "strong", room=step - 12)
        y = 112 + 62 * -(-len(cells) // across_) + 2
        by = {"traffic": "Runways as flights use them now", "wind": "Runways that face the wind"}.get(use["by"])
        for line in ([by] if by else []) + state["delays"][:2]:
            say(pad, y, line, 16, "plain", mark if line is not by else dim, room=right - pad)
            y += 23
        lists = ("Arrivals", state["arrivals"], "from"), ("Departures", state["departures"], "to")
        low = H - (68 if any(t.get("expect") for t in state["departures"]) else 46)
        if self.two:
            half = (right - pad - 40) / 2
            spots = [(pad, y, half, low), (pad + half + 40, y, half, low)]
        else:
            middle = y + (low - y) / 2
            spots = [(pad, y, right - pad, middle), (pad, middle, right - pad, low)]
        unit = self.read["distance_unit"]
        scale = PER_MI[unit]
        self.rows = []

        def badge(right, base, text, by, px=17):
            """How many minutes after takeoff a flight should be heard here: filled for a flight that was heard before, outlined for others to its city."""
            wide_ = wide("strong", text) * px + 16
            box = [(right - wide_) * v, (base - px - 3) * v, right * v, (base + 6) * v]
            d.rounded_rectangle(box, (px + 9) / 2 * v, fill=mark if by == "flight" else None, outline=mark, width=max(1, round(1.8 * v)))
            say(right - wide_ / 2, base, text, px, "strong", (s["panel"] if sum(abs(a - b) for a, b in zip(s["panel"], mark)) > 200 else ink) if by == "flight" else mark, "ms")
            return wide_
        for (title, rows, way), (x, top, room, end) in zip(lists, spots):
            tall = 40
            most = max(1, int((end - top - 46) // tall))
            box = x - 10, top + 34, room + 20, tall * most + 8
            depth.sunk(im, tuple(q * v for q in box), 8 * v, v, mix(s["panel"], (0, 0, 0), .06 if light else .28), .4, .7 if light else .12)
            d = ImageDraw.Draw(im)
            say(x, top + 25, title, 22, "strong", mark)
            say(x + room, top + 25, f"Away {unit}", 15, "plain", dim, "rs")
            hopeful = any(t.get("expect") for t in rows[:most])
            if hopeful:   # what the two badges mean
                at = x + room - 75
                for by, words_ in reversed(EXPECT):
                    at -= say(at, top + 25, words_, 15, "plain", dim, "rs") + 6
                    at -= badge(at, top + 25, "min", by, 13) + 12
            for i, t in enumerate(rows[:most]):
                base, c = top + 34 + tall * i + 30, KINDS.get(t.get("kind"), ink) if s.get("kinds") and not light else ink
                self.rows.append([t["hex"], *(round(q) for q in (self.side[0] + (x - 5) * v, self.side[1] + (base - 27) * v, (room + 10) * v, tall * v))])
                if t["hex"] == state.get("picked"):
                    d.rounded_rectangle([(x - 5) * v, (base - 27) * v, (x + room + 5) * v, (base + 9) * v], 5 * v, fill=mix(s["panel"], mark, .24))
                if t.get("follow"):
                    d.polygon([((x - 8) * v, (base - 14) * v), ((x - 8) * v, base * v), ((x - 1.5) * v, (base - 7) * v)], fill=mark)
                say(x, base, t["name"], 21, "strong", c, room=room * .2)
                place = t.get("place")
                say(x + room * .21, base, place["code"] if place else t.get("type") or "", 21, "strong" if place else "plain", c if place else dim)
                say(x + room * .32, base, place["city"] if place else "Route not known", 18, "plain", c if place else dim, room=room * (.2 if hopeful else .27))
                took = 0
                if t.get("expect"):
                    took = badge(x + room - 72, base, f"~{t['expect']['minutes']} min" if t["expect"]["minutes"] else "soon", t["expect"]["by"])
                start = x + room * (.53 if hopeful else .6)
                say(start, base, t["phase"].replace("Climbing out", "Climbing") if hopeful else t["phase"], 17 if hopeful else 19, "plain", c, room=x + room - 72 - took - 8 - start if took else room * .27)
                say(x + room, base, f"{t['distance'] * scale:.1f}", 21, "strong", c, "rs")
                if t["heard"]:
                    q = 3.4 * v
                    a, b = (x + room - 58) * v, (base - 7) * v
                    d.ellipse([a - q, b - q, a + q, b + q], fill=mark)
            if not rows:
                say(x, top + 64, f"No {title.lower()} close by right now", 18, "plain", dim)
        if low < H - 46:
            say(pad, H - 48, "~ min: about how long after takeoff your radio should hear it, from your logbook.", 15.5, "plain", dim, room=right - pad)
        source = "Outlined: invented flights.  " if state["source"] == "demo" else f"Outlined: online from {state['source']}.  " if state["source"] else ""
        say(pad, H - 26, source + ("Filled, with a dot: heard by radio.  " if state["heard"] else "") + ("Ringed: can be followed." if any(t.get("follow") for t in state["targets"]) else ""), 15.5, "plain", dim, room=right - pad)
        return im
