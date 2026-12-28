"""The moment each transmission comes in.

The receiver software (readsb, dump1090 and the like) passes every message on at once, on port 30005 ("Beast"). This listens
there and notes who sent something and how strongly. Where nobody answers on that port, the counters in the receiver's file say
that something came in during the last second. Needs no Pillow.
"""
import logging
import math
import random
import socket
import threading
import time
from urllib.parse import urlsplit

log = logging.getLogger("board.pulse")
PORT, AGAIN_S = 30005, 30
LOOK_S = .07         # how often it looks what has come in
MOST = 12            # messages read each time. A busy receiver hears a thousand a second, and nobody sees that many flashes
KEEP_S = 120
LONG = {0x31: 2, 0x32: 7, 0x33: 14}   # kinds of messages and how long they are


def _table():
    for i in range(256):
        c = i << 16
        for _ in range(8):
            c = (c << 1) ^ (0xFFF409 if c & 0x800000 else 0)
        yield c & 0xFFFFFF


TABLE = tuple(_table())


def sender(m):
    """The aircraft that sent a message, as six characters. Some say it in the clear; in the others it is mixed into the check digits."""
    if m[0] >> 3 in (11, 17, 18):
        return m[1:4].hex().upper()
    c = 0
    for b in m[:-3]:
        c = ((c << 8) & 0xFFFFFF) ^ TABLE[(c >> 16) ^ b]
    return f"{c ^ int.from_bytes(m[-3:], 'big'):06X}"


def split(data, most=MOST):
    """([(aircraft, signal in dB)], the unfinished rest). Only the last few messages are read when many arrive at once."""
    half = b"\x1a" if (len(data) - len(data.rstrip(b"\x1a"))) % 2 else b""   # the next piece tells what this last mark means
    parts = data[:len(data) - len(half)].replace(b"\x1a\x1a", b"\x00\xff\x1b\x00").split(b"\x1a")   # a doubled mark is part of a message
    out, rest = [], b""
    for i in range(max(1, len(parts) - most), len(parts)):
        part = parts[i].replace(b"\x00\xff\x1b\x00", b"\x1a")
        size = LONG.get(part[0]) if part else None
        if i == len(parts) - 1 and (not part or size and len(part) < 8 + size):
            rest = b"\x1a" + parts[i].replace(b"\x00\xff\x1b\x00", b"\x1a\x1a")
        elif size and size > 2 and len(part) == 8 + size:
            out.append((sender(part[8:]), round(20 * math.log10(max(part[7], 1) / 255), 1)))
    return out, rest + half


class Pulses:
    def __init__(self, where=lambda: None):
        self.where = where           # the receiver's file or web address, or None when no radio is used
        self.known, self.counts = set(), {}
        self.last = {}               # aircraft -> when its latest message came in
        self.live = False            # True while every message is seen as it arrives
        self.bell = threading.Condition()

    def start(self, demo=False):
        threading.Thread(target=self._invent if demo else self._run, daemon=True).start()
        return self

    def _invent(self):
        """Invented transmissions for invented flights."""
        self.live = True
        while True:
            time.sleep(random.uniform(.03, .25))
            if self.known:
                self.ring({random.choice(sorted(self.known))}, time.time())

    def host(self):
        where = self.where()
        return None if not where else urlsplit(where).hostname if str(where).startswith("http") else "127.0.0.1"

    def note(self, planes, now):
        """Called with each reading of the receiver's file: who is known, and, where nothing better is there, who has sent something."""
        self.known = {p["hex"] for p in planes}
        if not self.live:
            fresh = [p["hex"] for p in planes if p.get("messages") is not None and p["messages"] != self.counts.get(p["hex"], p["messages"])]
            self.ring(fresh, now)
        self.counts = {p["hex"]: p.get("messages") for p in planes}
        self.last = {k: t for k, t in list(self.last.items()) if now - t < KEEP_S}

    def ring(self, names, now):
        if names:
            self.last.update(dict.fromkeys(names, now))
            with self.bell:
                self.bell.notify_all()

    def since(self, then):
        """{aircraft: when} of everything that came in after then."""
        return {k: t for k, t in list(self.last.items()) if t > then}

    def wait(self, then, most_s):
        """Like since(), but waits until there is something."""
        end = time.time() + most_s
        with self.bell:
            while not (found := self.since(then)) and (left := end - time.time()) > 0:
                self.bell.wait(left)
        return found

    def _run(self):
        said = None
        while True:
            host = self.host()
            try:
                if host:
                    self._listen(host)
            except OSError as e:
                if said != host:
                    log.info("messages can't be seen one by one at %s: %s. Once a second is used instead", host, e)
                    said = host
            self.live = False
            time.sleep(AGAIN_S if host else 5)

    def _listen(self, host):
        with socket.create_connection((host, PORT), 5) as s:
            s.settimeout(5)
            rest, quiet = b"", 0
            while self.host() == host:
                try:
                    data = s.recv(65536)
                    quiet = 0
                except TimeoutError:
                    quiet += 1
                    if quiet > 6:
                        return
                    continue
                if not data:
                    return
                found, rest = split(rest + data)
                if found:
                    self.live = True
                self.ring({name for name, _ in found if name in self.known}, time.time())
                time.sleep(LOOK_S)


QUIET_S = 6, 12, 18, 25, 40              # after so many seconds without a message, an aircraft fades by another step
LEVELS = -30, -24, -18, -12              # dB: weaker than the first is one bar, stronger than the last is five
SLACK_DB = 1                             # so that a signal on the edge does not flicker between two


def bars(signal, was=None):
    """How many of five bars a signal is worth."""
    if signal is None:
        return None
    if was and any(sum(signal + d > v for v in LEVELS) + 1 == was for d in (-SLACK_DB, 0, SLACK_DB)):
        return was
    return sum(signal > v for v in LEVELS) + 1


class Senses:
    """How strongly and how long ago each aircraft was heard."""

    def __init__(self):
        self.seen = {}

    def note(self, planes, now):
        for p in planes:
            age = (p.get("more") or {}).get("age") or 0
            was = self.seen.get(p["hex"])
            self.seen[p["hex"]] = {"heard": now - age, "bars": bars(p.get("signal"), was and was["bars"])}
        self.seen = {k: v for k, v in self.seen.items() if now - v["heard"] < 900}

    def tell(self, p, now, wanted=True):
        """Adds "bars", 1 to 5 or None, and "quiet", 0 for just heard up to 5."""
        s = self.seen.get(p["hex"]) if wanted else None
        p["bars"], p["quiet"] = s and s["bars"], sum(now - s["heard"] > v for v in QUIET_S) if s else 0
        return p
