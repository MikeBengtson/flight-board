"""The program that turns the radar beam, on a pretend screen."""
import tempfile
import time
import unittest
from pathlib import Path

from board import demo, look

ROOT = Path(__file__).resolve().parent.parent
try:
    from PIL import Image, ImageChops
    from board import direct
except ImportError:
    direct = None


@unittest.skipUnless(direct, "Pillow is not installed")
class TheBeam(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def screen(self, w=640, h=400):
        facts, devices = Path(self.dir.name) / "facts", Path(self.dir.name) / "dev"
        (facts / "fb9").mkdir(parents=True)
        devices.mkdir()
        for name, says in (("virtual_size", f"{w},{h}"), ("bits_per_pixel", "16"), ("stride", str(w * 2))):
            (facts / "fb9" / name).write_text(says)
        (devices / "fb9").write_bytes(bytes(w * h * 2))
        s = direct.Screen(direct.Framebuffer("fb9", facts, devices), ROOT / "web")
        self.addCleanup(lambda: s.sweep and s.sweep.stop())
        return s

    def state(self, view="radar", **more):
        lk = look.tidy({"style": "2010s", "view": view, **more})
        return {"rows": [], "extra": 0, "status": "ok", "source": "receiver", "radius_mi": 12, "look": lk, "night": False, "view": view, "radar": demo.radar().report(lk, 0, 1000), "day": demo.day(1766768400) if view == "stats" else None}

    def until(self, s, state, true, wait=120):
        end = time.time() + wait
        while time.time() < end:
            s.update(state, "10:00 AM", "Sunday")
            s.turn(time.time() + .2)
            if true():
                return
        self.fail("it never happened")

    def changes(self, s, seconds=.5):
        """The part of the screen that somebody else draws on while this program does nothing."""
        was = direct.Image.frombytes("LA", (s.real.w, s.real.h), s.real.view.tobytes())
        time.sleep(seconds)
        return ImageChops.difference(was, Image.frombytes("LA", was.size, s.real.view.tobytes())).split()[0].getbbox()

    def test_it_turns_by_itself_and_stops_before_anything_else_is_drawn(self):
        for how in ("landscape", "portrait-left"):
            with self.subTest(how):
                self.dir.cleanup()
                self.dir = tempfile.TemporaryDirectory()
                s = self.screen()
                self.until(s, self.state(screen=how), lambda: s.beam_at == "away")
                self.until(s, self.state(screen=how), lambda: self.changes(s), 60)
                job = s.sweep.job
                s.update(self.state("stats", screen=how), "10:00 AM", "Sunday")
                self.assertIsNone(self.changes(s))
                self.assertFalse(job.is_alive())
                self.assertIsNone(s.sweep)

    def test_it_leaves_the_tray_alone(self):
        s = self.screen()
        self.until(s, self.state(), lambda: s.beam_at == "away")
        self.until(s, self.state(), lambda: self.changes(s), 60)
        s.glass.cover((0, 0, 320, 400))
        s.real.put(0, 0, s.real.pack(Image.new("RGB", (320, 400), "#800080")))
        whole = s.real.view.crop((0, 0, 320, 400)).tobytes()
        time.sleep(1.5)
        self.assertEqual(s.real.view.crop((0, 0, 320, 400)).tobytes(), whole)
        s.glass.uncover()
        self.until(s, self.state(), lambda: s.real.view.crop((0, 0, 320, 400)).tobytes() != whole, 60)

    def test_the_board_turns_the_beam_itself_when_the_program_is_gone(self):
        s = self.screen()
        self.until(s, self.state(), lambda: s.beam_at == "away")
        s.sweep.job.kill()
        s.sweep.job.join(5)
        with self.assertLogs("board.sweep", "WARNING"):
            self.until(s, self.state(), lambda: isinstance(s.beam_at, float))
        was = s.real.view.tobytes()
        self.until(s, self.state(), lambda: s.real.view.tobytes() != was, 60)


if __name__ == "__main__":
    unittest.main()
