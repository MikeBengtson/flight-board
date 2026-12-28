"""The heights under the radar, the 3D airspace and the airport view. Nothing here asks the network."""
import io
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from board import demo, look, terrain

try:
    from PIL import Image
except ImportError:
    Image = None
ATL = 33.6407, -84.4277


def tile(feet):
    """A finished tile in which the whole region is this high."""
    v = feet / terrain.FEET + 32768
    out = io.BytesIO()
    Image.new("RGB", (256, 256), (int(v // 256), int(v % 256), int(v % 1 * 256))).save(out, "PNG")
    return out.getvalue()


class Heights(unittest.TestCase):
    def test_a_request_never_says_more_than_the_region(self):
        for miles in (1, 5, 25, 75, 250):
            z, left, top, across, down = terrain.tiles(*ATL, miles * terrain.SPARE)
            self.assertLessEqual(z, 8)
            self.assertLessEqual(across * down, 4)
            x, y = terrain.spot(*ATL, z)
            self.assertTrue(left <= x < left + across and top <= y < top + down)
        self.assertLess(terrain.tiles(*ATL, 400)[0], terrain.tiles(*ATL, 8)[0])
        self.assertTrue(all(terrain.tiles(lat, lon, 300)[3] <= 2 for lat, lon in ((71, -156), (0, 179.9), (-54, -68))))

    def test_nothing_is_asked_for_offline(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(terrain, "fetch", side_effect=AssertionError):
            self.assertIsNone(terrain.Terrain(folder, online=False).near(*ATL, 25))
            self.assertIsNone(terrain.Terrain(folder).near(None, None, 25))

    @unittest.skipUnless(Image, "Pillow is not installed")
    def test_heights_are_kept_and_a_failure_waits(self):
        with tempfile.TemporaryDirectory() as folder:
            t = terrain.Terrain(folder)
            want = terrain.tiles(*ATL, 25 * terrain.SPARE)
            path = Path(folder) / ("_".join(map(str, want)) + ".png")
            with mock.patch.object(terrain, "fetch", side_effect=OSError("no network")):
                t._fetch(want, path)
            self.assertIn(want, t.later)
            with mock.patch.object(terrain, "fetch", side_effect=AssertionError):
                self.assertIsNone(t.near(*ATL, 25))   # not again so soon
            with mock.patch.object(terrain, "fetch", return_value=tile(1000)):
                t._fetch(want, path)
            self.assertEqual(t.near(*ATL, 25), str(path))
            self.assertAlmostEqual(terrain.patch(str(path), ATL, 25).getpixel((100, 100)), 1000, delta=3)
            self.assertEqual(terrain.shade(str(path), ATL, 25).getextrema(), (128, 128))   # flat land has no shade
            path.with_name("8_1_1_1_1.png").write_bytes(b"broken")
            self.assertIsNone(terrain.patch(str(path.with_name("8_1_1_1_1.png")), ATL, 25))


@unittest.skipUnless(Image, "Pillow is not installed")
class Land(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        want = terrain.tiles(*ATL, 25 * terrain.SPARE)
        self.path = str(Path(self.folder.name) / ("_".join(map(str, want)) + ".png"))
        hills = Image.new("I", (want[3] * 256, want[4] * 256))
        hills.putdata([int(4 * (1500 + 1200 * math.sin(x / 9) * math.cos(y / 7))) for y in range(hills.height) for x in range(hills.width)])
        hills.convert("I;16").save(self.path)

    def test_every_skin_draws_it_and_it_can_be_turned_off(self):
        from board import scope
        for era in scope.SKINS:
            for kind in ("radar", "airspace"):
                for size in ((480, 300), (300, 480)):
                    def draw(path, **more):
                        wear = look.tidy({"style": era, "radar_range": "25", "radar_sweep": "off", **more})
                        live = scope.Live(kind, *size, wear)
                        live.take({**demo.radar().report(wear, 6, 0), "targets": [], "terrain": path}, 0)
                        return live.whole(0).tobytes()
                    flat = draw(None)
                    self.assertNotEqual(draw(self.path), flat, (era, kind))   # it also appears where flat ground was drawn before
                    self.assertEqual(draw(self.path, radar_terrain="off"), flat)
                    self.assertEqual(draw("/nowhere/8_1_1_1_1.png"), flat)

    def test_shadows_stand_on_the_land(self):
        from board import scope
        air = scope.Airspace(900, 600, look.tidy({}))
        air.state = {"terrain": self.path, "middle": ATL, "range": 25}
        ground = terrain.patch(self.path, ATL, round(25 * 1.03, 3))
        self.assertAlmostEqual(air.high(0, 0), ground.getpixel((100, 100)), delta=1)
        self.assertEqual(air.high(12.5, 90), air.high(.5, 90, 25))   # the same place, in miles and in shares of the range
        self.assertGreater(max(air.high(d, b) for d in range(0, 25, 3) for b in range(0, 360, 30)), 4000)


if __name__ == "__main__":
    unittest.main()
