"""Flight details open from every list of flights, also for aircraft that are not heard now."""
import re
import tempfile
import time
import unittest
from pathlib import Path

from board import look
from board.__main__ import Board, load_config
from board.scope import make

NOWHERE = "/nonexistent"
PAGE = (Path(__file__).parent.parent / "web/admin/index.html").read_text()


class Details(unittest.TestCase):
    def board(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "b.toml"
        path.write_text('[data]\nsource="demo"\n[location]\nlat=33.6367\nlon=-84.4281\n')
        b = Board(load_config(path, NOWHERE, NOWHERE), ":memory:", config_path=path, card=NOWHERE, phone=Path(folder.name) / "admin.json")
        b.details.online = False
        b.step()
        return b

    def past(self, b, **more):
        ago = time.time() - 90000
        end = lambda code, city, land: {"code": code, "city": city, "country": land}
        craft = {"hex": "ABC123", "registration": "N7", "type": "B712", "type_name": "Boeing 717-200", "flight": "DL 7", "airline": "Delta Air Lines", "kind": "commercial", "picture": "art/B712.webp", "shape": "jet",
                 "distance": 12.5, "altitude": 9000, "route": {"origin": end("ATL", "Atlanta", "us"), "destination": end("CUN", "Cancun", "mx")}, **more}
        for i in range(8):
            b.logbook.see([craft], ago + i)
        b.logbook.flush(0)

    def test_an_aircraft_from_the_logbook(self):
        b = self.board()
        b.cfg["look"]["unit_turns"] = "off"
        self.past(b)
        b.admin.saved["aeroapi_key"] = "test"
        b.details.plan = lambda ident, key: self.assertIsNone(key) or (True, None)      # no lookup is spent on a flight that is over
        status, answer, _ = b.admin.post("flight", {"hex": "abc123"}, True)
        t = answer["tray"]
        self.assertEqual((status, t["title"], t["registration"], t["ends"]["destination"]["code"]), (200, "DL 7", "N7", "CUN"))
        self.assertEqual(t["live"], [["Closest", "12.5 mi"], ["Farthest", "12.5 mi"], ["Lowest", "9,000 ft"]])
        self.assertTrue(t["lost"].startswith("Last heard"))
        self.assertTrue(t["recorded"])
        self.assertIsNone(t["follow"])
        b.step()
        self.assertEqual(b.tray["hex"], "ABC123")      # it stays open on the display

    def test_little_is_known(self):
        b = self.board()
        self.past(b, route=None, type=None, type_name=None, airline=None, distance=None, altitude=None)
        t = b.show_flight("ABC123")
        self.assertEqual((t["title"], t["live"][0]), ("DL 7", ["Closest", "–"]))

    def test_never_heard(self):
        self.assertEqual(self.board().admin.post("flight", {"hex": "FFFFFF"}, True)[0], 404)

    def test_heard_without_a_position(self):
        b = self.board()
        p = next(p for p in b.planes if p["lat"] is not None)
        b.planes = [{**p, "hex": "ABC999", "lat": None, "lon": None, "altitude": None}]
        t = b.show_flight("ABC999")
        self.assertEqual(t["live"][0], ["Distance", "–"])

    def test_the_logbook_stays_behind_the_details(self):
        b = self.board()
        self.past(b)
        b.view = {"view": "aircraft"}
        b.show_flight("ABC123", keep=True)
        self.assertEqual(b.view, {"view": "aircraft"})
        b.show_flight("ABC123")
        self.assertIsNone(b.view)

    def test_a_country_lists_which_aircraft_flew(self):
        b = self.board()
        self.past(b)
        self.assertEqual(b.logbook.one_country("mx")["log"][0]["hex"], "ABC123")

    def test_every_list_on_the_phone_opens_them(self):
        loop = re.search(r"for \(const list of \[(.*?)\]\) list\.addEventListener", PAGE)[1]
        self.assertEqual(set(re.findall(r'\$\("(\w+)"\)', loop)), {"nowlist", "field", "events", "Logbook", "Radio"})

    def test_the_pictures_know_where_their_flights_are(self):
        b = self.board()
        for kind, size in (("radar", (1600, 800)), ("radar", (900, 1500)), ("airspace", (1600, 800))):
            parts = make(kind, *size, look.tidy({}), b.state["radar"], b.state["radar"]["targets"])
            self.assertEqual([r[0] for r in parts["rows"]], [t["hex"] for t in b.state["radar"]["targets"]][:len(parts["rows"])])
            self.assertTrue(parts["rows"])
            for _, x, y, w, h in parts["rows"]:
                self.assertTrue(0 <= x and 0 <= y and x + w <= size[0] and y + h <= size[1])

    def test_the_airspace_takes_two_thirds_and_the_list_the_rest(self):
        """The owner asked for this on wide screens. An upright one is all sky."""
        b = self.board()
        radar = b.state["radar"]
        parts = make("airspace", 1600, 800, look.tidy({}), radar, radar["targets"])
        self.assertEqual(parts["whole"].size, (1600, 800))
        self.assertTrue(all(x > 1067 for _, x, *_ in parts["rows"]))
        self.assertTrue(parts["spots"] and all(spot[0] <= 1067 for spot in parts["spots"].values()))
        self.assertFalse(make("airspace", 800, 1500, look.tidy({}), radar, radar["targets"])["rows"])

    def test_the_columns_of_the_list_never_touch(self):
        from board import scope
        from board.pen import wide
        for view in (scope.Scope, scope.Airspace):
            flight, kind, high, arrow, fast, _, turn, far = view.COLUMNS
            k = (view.ACROSS - 66) / far   # how much the columns are stretched on the sheet
            turned = wide("plain", "348° NW" if view.POINTED else "348°") * 22
            self.assertLess(flight * k + wide("strong", "DAL2802") * 23, kind * k)
            self.assertLess(kind * k + wide("plain", "A20N") * 20, high * k - wide("plain", "41,000") * 22)
            self.assertLess(high * k, arrow * k - 6)
            self.assertLess(arrow * k + 6, fast * k - wide("plain", "488") * 22 + 1)
            self.assertLess(fast * k, turn * k - turned)
            self.assertLess(turn * k, far * k - wide("strong", "188.8") * 22)


class TheBrowser(unittest.TestCase):
    board = Details.board

    def test_the_pictures_know_where_their_flights_are(self):
        from board.direct import Pictured
        b, web = self.board(), Path(__file__).parent.parent / "web"
        b.cfg["look"].update(style="1970s", view="list")
        b.step()
        made = Pictured(web)
        for _ in range(100):   # each flight's picture takes a moment
            live = made.get(b.shown())[2]
            if len(live["touch"]) == sum(bool(r) for r in b.state["rows"]):
                break
            time.sleep(.1)
        self.assertEqual({t[0] for t in live["touch"]}, {r["hex"] for r in b.state["rows"] if r})
        self.assertTrue(all(0 <= v <= 1 for t in live["touch"] for v in t[1:]))
        self.assertTrue(.02 < live["foot"] < .4, live["foot"])   # the recorder's bar takes the place of the panel


if __name__ == "__main__":
    unittest.main()
