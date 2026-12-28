"""Turns the radar beam in a program of its own, so nothing else on the board can make it stutter.

The main program sends the finished pictures of the scope, with the beam's light and without. This one mixes the slice behind the
beam and puts it on the screen. A lock keeps the two from drawing over each other. If anything goes wrong here, the main
program turns the beam itself, as it does while this one starts.
"""
import logging
import multiprocessing
import threading
import time
from collections import deque

log = logging.getLogger(__name__)
BEAT_S = .05          # the shortest time between two steps
WAIT_S = 1            # longer than this for the lock means that the other side is gone
GO, READY, AGAIN, BOX = 0, 1, 2, 3   # places in the shared numbers: which pictures may be drawn, started, how often all of it was asked for, and what the tray covers
FRONT, REST = 40, 3   # the first degrees behind the beam are drawn at every step, the dim rest at every third
BANDS = 8             # new pictures come on screen in so many bands, one at a step, so the beam does not wait
KEYS = ("lit", "faded")


class Sweep:
    """The main program's side."""

    def __init__(self, screen):
        self.shared = multiprocessing.get_context("spawn").Array("i", 7)
        self.count, self.sent, self.broken = 0, None, False
        there, self.pipe = multiprocessing.get_context("spawn").Pipe(duplex=False)
        self.job = multiprocessing.get_context("spawn").Process(target=work, args=(there, self.shared, screen), daemon=True, name="sweep")
        self.job.start()
        there.close()

    def ready(self):
        if not self.broken and not self.job.is_alive():
            self.fail("it stopped")
        return not self.broken and bool(self.shared.get_obj()[READY])

    def lock(self):
        if not self.shared.get_lock().acquire(timeout=WAIT_S):
            self.fail("it does not answer")
        return not self.broken

    def free(self):
        self.shared.get_lock().release()

    def fail(self, why):
        log.warning("the beam's own program: %s. The board turns it instead", why)
        self.broken = True
        self.job.terminate()

    def show(self, parts, how, size, look):
        """New pictures of the scope. The beam goes on over the old ones until these have arrived."""
        try:
            self.pipe.send((self.count, how, size, look, {k: (parts[k].mode, parts[k].size, parts[k].tobytes()) for k in KEYS}, parts.get("spots", {})))
        except (OSError, ValueError) as e:
            self.fail(e)

    def flash(self, names):
        """These aircraft have just sent something."""
        try:
            self.pipe.send(tuple(names))
        except (OSError, ValueError) as e:
            self.fail(e)

    def hold(self):
        """Stops the beam. When this returns, nothing more is drawn."""
        if not self.broken and self.lock():
            self.shared.get_obj()[GO] = 0
            self.free()

    def go(self):
        """Pictures sent from now on may be drawn, and only those."""
        self.count += 1
        if self.lock():
            self.shared.get_obj()[GO] = self.count
            self.free()

    def cover(self, box):
        """The part of the real screen that belongs to the tray, or None. Then all of the scope is drawn once more."""
        if not self.broken and self.lock():
            n = self.shared.get_obj()
            n[BOX:BOX + 4] = list(box or (0, 0, 0, 0))
            n[AGAIN] += not box
            self.free()

    def stop(self):
        self.hold()
        self.pipe.close()
        self.job.join(2)
        if self.job.is_alive():
            self.job.terminate()


def work(pipe, shared, screen):
    """The beam's program."""
    from PIL import Image

    from . import direct, scope
    glass = direct.Layered(direct.Framebuffer(*screen))
    numbers, lock, news, bell, heard = shared.get_obj(), shared.get_lock(), deque(maxlen=1), threading.Event(), deque(maxlen=40)

    def listen():
        try:
            while True:
                one = pipe.recv()
                if not one or isinstance(one[0], str):
                    heard.append((time.time(), one))
                    continue
                count, how, size, look, parts, spots = one
                news.append((count, how, size, look, {k: Image.frombytes(*one) for k, one in parts.items()} | {"spots": spots}))
                bell.set()
        except (EOFError, OSError):
            news.append("end")
            bell.set()

    threading.Thread(target=listen, daemon=True).start()
    with lock:
        numbers[READY] = 1
    live = key = out = at = None
    mine, again, step, rest, bands = 0, -1, 0, 0, []
    while True:
        now = time.time()
        new = news.pop() if news else None
        if new == "end":
            return
        if new:
            mine, how, size, look, parts = new
            if key != (how, size, look):
                key = how, size, look
                live, out, at = scope.Live("radar", *size, look), glass if how == "landscape" else direct.Turned(glass, how), None
            live.parts = parts
            size, (left, top) = live.scope.size, live.scope.disc[:2]
            bands = [(0, size * i // BANDS, size, size * (i + 1) // BANDS) for i in range(BANDS)]
        if not live or numbers[GO] != mine:   # nothing to draw until the next pictures
            at = None
            bell.wait(.1 if live else 1)
            bell.clear()
            continue
        if again != numbers[AGAIN]:
            again, at = numbers[AGAIN], None
        if at is None:
            slices, bands = [(left, top, live.lit(now))], []
        else:
            step += 1
            tail, band = step % REST == 0, step % REST and bands and bands.pop(0)
            slices = [live.turn(now, at, FRONT)] + ([live.turn(now, rest, scope.TAIL, FRONT)] if tail else [])
            if band:
                slices.append((left + band[0], top + band[1], live.lit(now, band)))
        while heard:
            when, names = heard.popleft()
            live.flash(names, when)
        ready = [(x, y, out.pack(im)) for x, y, im in slices + live.sparks(now)]
        with lock:
            if numbers[GO] == mine:
                box = tuple(numbers[BOX:BOX + 4])
                glass.box = box if any(box) else None
                for one in ready:
                    out.put(*one)
                rest = now if at is None or tail else rest
                at = now
        time.sleep(max(.005, BEAT_S - (time.time() - now)))
