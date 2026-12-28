"""The landmarks behind the planes: every city draws in every style, in any weather, and no card shows another city's scene."""
import re
import textwrap
import unittest
from pathlib import Path

from board import demo, direct, drawings, landmarks, look, poster, scenery, sky

STYLES = ("60", "70", "80", "90", "00", "10", "20")
LANDS = ("city", "beach", "mount", "desert")
SMALL = (92, 80)
GENERIC = [f"{size}{n + 1}" for size in ("small", "medium", "large") for n in range(landmarks.VARIANTS)]
FIELD = {"night": False, "cond": None, "name": "arch", "land": "city", "seed": 5, "palette": 0}


def draw(st, size=SMALL, **more):
    m = {**FIELD, **more}
    return scenery.scene(st, m["land"], size, m["palette"], m["cond"], 8, m["night"], m["seed"], 1, m["name"]).tobytes()


def going(code, city="Somewhere", way="departing", lat=10.0, lon=10.0, origin="ATL"):
    p = dict(demo.samples()[0])
    end = lambda c, name: {"code": c, "city": name, "lat": lat, "lon": lon}
    return {**p, "route": {"origin": end(origin, city), "destination": end(code, city)}, "journey": {**p["journey"], "way": way}}


class Table(unittest.TestCase):
    def test_every_line_is_complete(self):
        for codes, name, land, city, symbol in landmarks.ROWS:
            with self.subTest(city):
                self.assertTrue(codes and city and symbol)
                self.assertIn(land, LANDS)
                self.assertTrue(callable(getattr(drawings, name, None)), name)
                for code in codes:
                    self.assertRegex(code, r"\A[A-Z0-9]{3}\Z")

    def test_no_airport_is_named_twice(self):
        codes = [c for row in landmarks.ROWS for c in row[0]]
        self.assertEqual(sorted(codes), sorted(set(codes)))

    def test_airports_of_one_city_share_a_landmark(self):
        for group in ("JFK LGA EWR", "ORD MDW", "HND NRT", "LHR LGW STN", "DCA IAD", "DFW DAL", "IAH HOU", "CDG ORY", "LAX BUR SNA", "SFO OAK", "MCO SFB", "ICN GMP", "PBI DJT"):
            with self.subTest(group):
                self.assertEqual(len({landmarks.find({"code": c}) for c in group.split()}), 1)
                self.assertIsNotNone(landmarks.find({"code": group[:3]}))

    def test_famous_cities_differ(self):
        famous = "ATL JFK STL MIA LAX ORD SFO SEA LAS DCA BOS PHL MSY BNA DEN PHX HNL LHR CDG FCO AMS SYD HND DXB CAI".split()
        self.assertEqual(len({landmarks.find({"code": c})[0] for c in famous}), len(famous))

    def test_cities_without_a_landmark_get_a_skyline_by_size(self):
        size = lambda code: landmarks.find({"code": code})[0][:-1]
        self.assertEqual([size(c) for c in ("DLC", "WRO", "ZZZ", "EGXX", "KZZZ")], ["large", "medium", "small", "small", "small"])
        self.assertFalse(landmarks.LARGE & landmarks.MEDIUM)
        self.assertFalse((landmarks.LARGE | landmarks.MEDIUM) & set(landmarks.AIRPORTS))
        for code in landmarks.LARGE | landmarks.MEDIUM:
            self.assertRegex(code, r"\A[A-Z]{3}\Z")
        self.assertEqual(len({landmarks.find({"code": c})[0] for c in landmarks.MEDIUM}), landmarks.VARIANTS)
        tall = {n: landmarks.shapes(n)[2] / landmarks.shapes(n)[1] for n in GENERIC}
        self.assertLess(max(tall[f"small{i}"] for i in (1, 2, 3)), min(tall[f"medium{i}"] for i in (1, 2, 3)) + .03)
        self.assertLess(max(tall[f"medium{i}"] for i in (1, 2, 3)), min(tall[f"large{i}"] for i in (1, 2, 3)))

    def test_unknown_places_have_none(self):
        for place in (None, {}, {"code": None}):
            self.assertIsNone(landmarks.find(place))
        self.assertEqual(landmarks.find({"code": "KATL"}), landmarks.find({"code": "ATL"}))

    def test_drawings_keep_to_their_space_and_parts(self):
        for name in {row[1] for row in landmarks.ROWS} | set(GENERIC):
            shapes, wide, tall = landmarks.shapes(name)
            with self.subTest(name):
                self.assertTrue(.5 < wide < 2.4 and .65 < tall < 1.3, (wide, tall))
                self.assertLessEqual({part for part, _, _ in shapes}, set("mswalknbgo"))
                self.assertTrue(all(len(points) > 1 for _, points, _ in shapes))


class Scenes(unittest.TestCase):
    def test_every_landmark_draws_in_every_style(self):
        for name, land in sorted({row[1:3] for row in landmarks.ROWS} | {(n, "city" if n[0] == "l" else "mount") for n in GENERIC}):
            for i, st in enumerate(STYLES):
                with self.subTest(name=name, style=st):
                    self.assertEqual(len(draw(st, name=name, land=land, night=bool(i % 2))), SMALL[0] * SMALL[1] * 3)

    def test_the_landmark_shows(self):
        for st in STYLES:
            for land in LANDS:
                for night in (False, True):
                    with self.subTest(style=st, land=land, night=night):
                        self.assertNotEqual(draw(st, land=land, night=night), draw(st, land=land, night=night, name=None))

    def test_every_palette_has_colors_for_every_part(self):
        for st in STYLES:
            for n in range(len(look.PALETTES[next(k for k, v in look.ERAS.items() if v == st)])):
                for land in LANDS:
                    draw(st, land=land, palette=n)

    def test_weather_still_changes_the_picture(self):
        for st in STYLES:
            with self.subTest(st):
                self.assertEqual(len({draw(st, cond=c) for c in (None, *sky.WORDS)}), len(sky.WORDS) + 1)

    def test_a_cloud_never_wears_the_colors_of_the_sun(self):
        """The owner saw two suns: a cloud with the rings of the 1970s sun, half behind a landmark."""
        from PIL import Image
        rings = [sky.rgb(c) for c in sky.ST["70"][1].split()[1:]]
        for cond in ("few", "broken"):
            im = Image.frombytes("RGB", (184, 160), draw("70", (184, 160), cond=cond, land="beach", name="pirate")).crop((0, 0, 110, 100))
            self.assertFalse([c for c in im.getdata() if any(max(abs(a - b) for a, b in zip(c, ring)) < 6 for ring in rings)], cond)

    def test_the_same_flight_always_gets_the_same_picture(self):
        for st in STYLES:
            self.assertEqual(draw(st, cond="rain"), draw(st, cond="rain"))

    def test_a_scene_without_a_landmark_is_drawn_as_before(self):
        self.assertEqual(draw("60", name=None), scenery.scene("60", "city", SMALL, 0, None, 8, False, 5, 1).tobytes())


class Cards(unittest.TestCase):
    def scenes(self, p, size=(230, 430), style="1960s"):
        """What a card asks scene() for."""
        asked, real = [], poster.scene
        poster.scene = lambda *a: asked.append(a) or real(*a)
        try:
            poster.layout(look.tidy({"style": style}), False, size, poster.ROOT / "web", 1).still(p)
        finally:
            poster.scene = real
        return asked

    def test_a_card_shows_where_the_flight_goes_and_an_arrival_where_it_comes_from(self):
        self.assertEqual(self.scenes(going("STL"))[0][9], "arch")
        self.assertEqual(self.scenes(going("ATL", way="arriving", origin="JFK"))[0][9], "liberty")

    def test_a_small_town_has_no_towers_behind_it(self):
        asked = self.scenes(going("ZZZ", lat=50.0, lon=10.0))[0]
        self.assertEqual((asked[9][:-1], asked[1]), ("small", "mount"))
        self.assertEqual(self.scenes(going("DLC"))[0][1], "city")

    def test_no_route_keeps_the_plain_land(self):
        self.assertIsNone(self.scenes({**going("STL"), "route": None})[0][9])
        self.assertIn(self.scenes({**going("STL"), "route": None})[0][1], LANDS)

    def test_the_landmark_stands_where_the_tail_is_not(self):
        for size in ((230, 430), (540, 170)):
            left, right = (self.scenes(going("STL", way=way, origin="STL"), size)[0][10] for way in ("departing", "arriving"))
            self.assertLess(left[0], right[0])
            for x1, x2, top, plane in (left, right):
                self.assertTrue(0 <= x1 < x2 <= 1 and 0 <= top < plane < 1, (x1, x2, top, plane))
            if size[0] > size[1]:   # a lane: beside the headline, never behind it
                self.assertLess(right[1], poster.Lane.LEFT / 1080)

    def test_kept_pictures_never_mix_cities(self):
        wear = look.tidy({"style": "1960s"})
        cards, painter = direct.Cards(None), direct.Painter((640, 480), poster.ROOT / "web", wear)
        a, b = going("STL", "Springfield"), going("SFO", "Springfield")
        self.assertNotEqual(cards.key(a, wear, False), cards.key(b, wear, False))
        self.assertNotEqual(painter.fixed(a, (230, 430)), painter.fixed(b, (230, 430)))


class Guide(unittest.TestCase):
    def test_the_example_in_the_guide_works(self):
        guide = Path(__file__).resolve().parent.parent / "EXTEND.md"
        if not guide.exists():
            self.skipTest("this copy has no EXTEND.md")
        code = re.search(r"^( *)```python\n( *def tulip\(a\):.*?)^ *```", guide.read_text(), re.S | re.M)
        self.assertTrue(code, "the example is gone from EXTEND.md")
        space = {}
        exec(textwrap.dedent(code[2]), space)
        a = drawings.Art()
        space["tulip"](a)
        self.assertGreater(len(a.shapes), 4)
        self.assertLessEqual({part for part, _, _ in a.shapes}, set("mswalknbgo"))


if __name__ == "__main__":
    unittest.main()
