"""Surprise me: another view, style and set of colors every few minutes."""
import random
import tempfile
import unittest
from pathlib import Path

from board import look, surprise
from board.__main__ import Board, load_config

ON = look.tidy({"view": "surprise", "style": "1970s", "surprise_minutes": "5"})
NOWHERE = "/nonexistent"


class Dealing(unittest.TestCase):
    def many(self, places=(1, 3), n=400):
        s = surprise.Surprise(random.Random(4))
        out = []
        for i in range(n):
            s.next(i, places)
            out.append((dict(s.on), s.wear(ON), s.words()))
        return out

    def test_every_surprise_is_a_look_that_exists(self):
        for on, worn, words in self.many():
            for k, v in on.items():
                self.assertIn(v, look.CHOICES[k][1], k)
                self.assertEqual(worn[k], v)          # nothing was tidied away, such as a color that a style lacks
            self.assertTrue(words)
            self.assertNotIn("None", words)

    def test_views_and_styles_never_come_twice_in_a_row(self):
        seen = self.many()
        views = [on["view"] for on, _, _ in seen]
        self.assertTrue(all(a != b for a, b in zip(views, views[1:])))
        self.assertEqual(set(views), {"list", "radar", "airspace", "stats", "airport"})
        styles = [look.worn(w, on["view"])["style"] for on, w, _ in seen if on["view"] != "airport"]
        self.assertTrue(all(a != b for a, b in zip(styles, styles[1:])))
        self.assertEqual(set(styles), {"classic", *look.ERAS})

    def test_everything_gets_its_turn(self):
        for start in range(0, 100, 5):
            self.assertEqual(len({on["view"] for on, _, _ in self.many()[start:start + 5]}), 5)
        colors = {(on["style"], on["palette"]) for on, _, _ in self.many(n=3000) if "palette" in on}
        self.assertEqual(colors, {(s, str(i + 1)) for s, p in look.PALETTES.items() for i in range(len(p))})

    def test_no_airport_view_without_an_airport(self):
        self.assertNotIn("airport", {on["view"] for on, _, _ in self.many(places=())})
        self.assertEqual({on["airport_shown"] for on, _, _ in self.many() if "airport_shown" in on}, {"1", "3"})

    def test_only_the_look_changes(self):
        mine = {**ON, "light": "night", "order": "nearest", "screen": "portrait-left", "speed_unit": "mph", "qr_codes": "off"}
        s = surprise.Surprise()
        s.next(0)
        for k in ("light", "order", "screen", "speed_unit", "qr_codes"):
            self.assertEqual(s.wear(mine)[k], mine[k])
        self.assertEqual(s.wear({**mine, "view": "radar"}), {**mine, "view": "radar"})   # off: nothing at all

    def test_it_changes_on_time_and_waits_while_somebody_looks(self):
        s = surprise.Surprise()
        s.step(ON, 1000, False)
        first = s.on
        s.step(ON, 1299, False)
        self.assertIs(s.on, first)
        s.step(ON, 1300, False)
        self.assertIsNot(s.on, first)
        second = s.on
        for t in range(1300, 3000, 10):
            s.step(ON, t, True)
        s.step(ON, 3010, False)
        self.assertIs(s.on, second)                   # not at the very moment they are done
        s.step(ON, 3030, False)
        self.assertIsNot(s.on, second)
        s.step({**ON, "view": "list"}, 3031, False)
        self.assertEqual(s.on, {})


class OnTheBoard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "config.toml"
        path.write_text('[data]\nsource = "demo"\n[location]\nlat = 33.64\nlon = -84.43\n[look]\nstyle = "1970s"\n')
        self.board = Board(load_config(path, NOWHERE, Path(folder.name) / "admin.json"), ":memory:", plugin_folder=NOWHERE, config_path=path, card=NOWHERE, phone=Path(folder.name) / "admin.json")

    def test_from_the_phone(self):
        b, a = self.board, self.board.admin
        self.assertEqual(a.post("surprise", {}, True)[0], 409)
        self.assertIsNone(a.change({"view": "surprise"}))
        b.step()
        self.assertNotEqual(b.state["view"], "list")          # something else than before, at once
        self.assertEqual(b.state["view"], b.surprise.on["view"])
        self.assertEqual(a.settings()["style"], "1970s")      # the owner's own choices stand
        self.assertEqual(a.settings()["view"], "surprise")
        for _ in range(12):
            was = b.surprise.on["view"]
            self.assertEqual(a.post("surprise", {}, True)[0], 200)
            b.step()
            self.assertNotEqual(b.state["view"], was)
            self.assertEqual(len(b.state["rows"]), look.rows_for(b.look, b.cfg["board"]["rows"]))
            self.assertEqual(a.get("remote")["surprise"]["look"], b.surprise.on)
        kept = dict(b.surprise.on)
        self.assertIsNone(a.change(kept))                     # "Keep this look"
        b.step()
        self.assertEqual({k: b.look[k] for k in kept}, kept)
        self.assertIsNone(a.get("remote")["surprise"])
        self.assertEqual(a.post("surprise", {}, False)[0], 401)

    def test_an_open_flight_holds_it(self):
        b = self.board
        b.admin.change({"view": "surprise", "surprise_minutes": "1"})
        b.step()
        b.show_flight(next(p["hex"] for p in b.planes if p["lat"] is not None))
        self.assertTrue(b.open)
        on, b.surprise.since = b.surprise.on, 0
        b.surprise.since = __import__("time").time() - 3000
        b.step()
        self.assertIs(b.surprise.on, on)


if __name__ == "__main__":
    unittest.main()
