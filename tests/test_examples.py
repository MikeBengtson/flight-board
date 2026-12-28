"""The examples in plugins/examples/ must keep working. No network, and nothing is written into the project."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from board import demo, plugins

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "plugins" / "examples"


class Examples(unittest.TestCase):
    def setUp(self):
        self.mods = {m.__name__.removeprefix("board_plugin_"): m for m in plugins.load(EXAMPLES)}
        self.flights = demo.samples()
        for f in self.flights:
            f["type"] = "B738"

    def test_each_one_loads_and_only_from_its_own_folder(self):
        """Says nothing about plugins/ itself: an update runs this with the owner's own plugins in there."""
        self.assertEqual(set(self.mods), {"note_rare", "send_alert", "nearest_flight"})
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(EXAMPLES, Path(folder) / "examples")
            self.assertEqual(plugins.load(folder), [])

    def test_rare_ones_are_noted_once(self):
        m = self.mods["note_rare"]
        self.flights[0]["kind"], self.flights[1]["type"] = "military", "A388"
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(m, "NOTES", Path(folder) / "notes.txt"):
            for _ in range(3):
                m.on_flights(self.flights, {})
            lines = m.NOTES.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn(self.flights[0]["flight"], lines[0])

    def test_nothing_is_sent_until_it_is_switched_on(self):
        m, sent = self.mods["send_alert"], mock.Mock()
        self.flights[0].update(kind="military", distance=3)
        with mock.patch.object(m, "waiting", sent):
            m.on_flights(self.flights, {})
            sent.put_nowait.assert_not_called()
            with mock.patch.object(m, "ON", True):
                m.on_flights(self.flights, {})
                m.on_flights(self.flights, {})
        sent.put_nowait.assert_called_once()

    def test_the_helper_names_the_nearest(self):
        m = self.mods["nearest_flight"]
        rows = [None, *reversed(self.flights)]
        self.assertEqual(m.nearest({"status": "ok", "rows": rows})["flight"], self.flights[0]["flight"])
        self.assertIsNone(m.nearest({"status": "ok", "rows": [None]}))
        self.assertIsNone(m.nearest({"status": "no_data", "rows": rows}))
        for f in self.flights:
            self.assertNotIn("None", m.words(f))
