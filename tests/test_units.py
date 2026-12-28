"""The numbers of the flights that take turns between two units."""
import re
import unittest
from pathlib import Path

from board import demo, detail, look, poster, scope

HERE = Path(__file__).resolve().parent.parent
FLIGHT = {**demo.samples()[0], "distance": 10.0, "altitude": 10000, "speed": 200, "more": {"closest": 5.0, "selected": 12000, "ias": 180, "gps": 10100}}


class Units(unittest.TestCase):
    def test_each_unit_stays_for_ten_seconds_unless_switching_is_off(self):
        on = look.tidy({})
        self.assertEqual([look.other_units(on, t) for t in (0, 9.9, 10, 19.9, 20)], [False, False, True, True, False])
        self.assertFalse(any(look.other_units({**on, "unit_turns": "off"}, t) for t in range(40)))

    def test_every_unit_has_a_partner_that_can_be_chosen(self):
        for name, pairs in look.PARTNER.items():
            self.assertEqual(set(pairs), set(look.CHOICES[name][1]))
            self.assertTrue(all(b in pairs and a != b for a, b in pairs.items()))

    def test_a_card_shows_the_other_units_and_the_same_flight(self):
        for chosen, first, other in (({}, [("10.0", "mi"), ("10,000", "ft"), ("200", "kt")], [("16.1", "km"), ("3,048", "m"), ("230", "mph")]),
                                     ({"distance_unit": "km", "altitude_unit": "m", "speed_unit": "mph"}, [("16.1", "km"), ("3,048", "m"), ("230", "mph")], [("10.0", "mi"), ("10,000", "ft"), ("200", "kt")])):
            worn = look.tidy(chosen)
            for turned, want in ((False, first), (True, other)):
                got = poster.stats({**FLIGHT, "turned": turned}, worn)
                self.assertEqual([got[0][0], got[1][0], got[3][0]], want)

    def test_the_details_change_with_the_numbers(self):
        said = dict(detail.sheet({**FLIGHT, "turned": True}, look.tidy({}), 1000)["live"])
        self.assertEqual((said["Distance"], said["Altitude"], said["Speed"]), ("16.1 km", "3,048 m", "230 mph"))
        extra = dict(poster.details({**FLIGHT, "turned": True}, look.tidy({})))
        self.assertEqual((extra["Closest so far"], extra["Indicated airspeed"]), ("8.0 km", "207 mph"))

    def test_the_radar_list_changes_and_the_rings_do_not(self):
        worn = look.tidy({"style": "1980s"})
        s = scope.Scope(960, 560, worn)
        s.state = demo.radar().report(worn, 0, 1000)
        first = s.listed()
        s.state = {**s.state, "turned": True}
        other = s.listed()
        self.assertAlmostEqual(float(other[0][0][7]), float(first[0][0][7]) * 1.609, delta=.14)   # both are rounded to a tenth
        self.assertEqual((first[4], s.per), (other[4], 1))
        self.assertNotEqual(first, other)

    def test_the_browser_uses_the_same_partners(self):
        js = (HERE / "web/board.js").read_text()
        for name in ("distance_unit", "speed_unit"):
            for a, b in look.PARTNER[name].items():
                self.assertRegex(js, rf'"?{re.escape(a)}"?: "{re.escape(b)}"')


if __name__ == "__main__":
    unittest.main()
