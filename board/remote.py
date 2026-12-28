"""Keys from a USB remote, a USB keyboard, or the TV's own remote through the HDMI cable (HDMI-CEC).

Linux gives all of them as input devices. For the TV's remote the Pi only has to say on the HDMI cable that it is a player;
from then on Linux turns the TV's keys into ordinary ones. Needs no extra packages. Most computer monitors have no HDMI-CEC.
"""
import fcntl
import logging
import os
import select
import struct
import threading
import time
from pathlib import Path

KEYS = {103: "up", 108: "down", 105: "left", 106: "right", 28: "ok", 96: "ok", 352: "ok", 353: "ok", 1: "close", 14: "close", 158: "close", 174: "close",
        57: "toggle", 164: "toggle", 207: "play", 200: "play", 119: "pause", 201: "pause", 208: "forward", 163: "forward", 168: "back", 165: "back",
        128: "live", 166: "live", 38: "live", 172: "live", 139: "menu", 127: "menu", 618: "menu", 619: "menu"}   # Linux key code -> what it does. 38 is the letter L
HELD = "up", "down", "left", "right"     # these also count while they are held down
EVENT = struct.Struct("@LLHHi")          # time (two numbers), kind, code, value
AGAIN_S = 5                              # how often to look for a device that has just been plugged in
log = logging.getLogger("board.remote")


def codes(text):
    """The keys that a device has, from the words in /sys: one long number, the highest part first."""
    bits, out = struct.calcsize("L") * 8, set()
    for n, word in enumerate(reversed(text.split())):
        word = int(word, 16)
        out |= {n * bits + i for i in range(bits) if word >> i & 1}
    return out


class Remote:
    def __init__(self, press, devices="/dev/input", facts="/sys/class/input", cec="/dev/cec0"):
        self.press, self.devices, self.facts, self.cec = press, Path(devices), Path(facts), cec
        self.open, self.passed = {}, set()   # file number -> path, and devices without useful keys
        self.warned = False

    def find(self):
        """Opens every device that has keys of a remote."""
        here = set(self.open.values())
        for f in sorted(self.devices.glob("event*")):
            if f in here or f in self.passed:
                continue
            try:
                if not codes((self.facts / f.name / "device/capabilities/key").read_text()) & set(KEYS):
                    self.passed.add(f)
                    continue
                self.open[os.open(f, os.O_RDONLY | os.O_NONBLOCK)] = f
            except (OSError, ValueError) as e:
                if not self.warned:
                    log.info("a remote or keyboard can't be read: %s", e)
                    self.warned = True
        self.passed = {f for f in self.passed if f.exists()}

    def listen(self, wait=AGAIN_S):
        """Waits for keys and passes them on."""
        if not self.open:
            time.sleep(wait)
            return
        for fd in select.select(list(self.open), [], [], wait)[0]:
            try:
                got = os.read(fd, EVENT.size * 32)
            except BlockingIOError:
                continue
            except OSError:
                got = b""
            if not got:   # unplugged
                os.close(fd)
                del self.open[fd]
                continue
            for *_, kind, code, value in EVENT.iter_unpack(got[:len(got) // EVENT.size * EVENT.size]):
                name = KEYS.get(code)
                if kind == 1 and name and (value == 1 or value == 2 and name in HELD):
                    try:
                        self.press(name)
                    except Exception:
                        log.exception("a key of the remote failed")

    def run(self):
        seen = 0
        while True:
            if time.monotonic() - seen >= AGAIN_S or not seen:
                self.find()
                seen = time.monotonic()
            self.listen()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        threading.Thread(target=self.hdmi, daemon=True).start()

    def hdmi(self):
        """Lets the TV's remote work, on a screen that has HDMI-CEC."""
        while True:
            try:
                with Cec(self.cec) as line:
                    while True:
                        line.answer()
            except FileNotFoundError:
                return
            except OSError as e:
                log.info("no remote through HDMI: %s", e)
            time.sleep(60)


class Cec:
    """The control line in the HDMI cable, through Linux's own driver."""
    ADDRESSES = struct.Struct("=4sHBBII15s4s4s4s48sx")   # struct cec_log_addrs
    MESSAGE = struct.Struct("=QQIIII16s7Bx")             # struct cec_msg
    ASK = staticmethod(lambda way, number, size: way << 30 | size << 16 | ord("a") << 8 | number)
    EVENT = struct.Struct("=QIIHH60x")                   # struct cec_event, for a change of the cable
    RC_KEYS, PLAYER = 2, 4

    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def __enter__(self):
        try:
            self.call(1, 9, struct.pack("=I", 0x11))   # speak, and answer what Linux does not answer itself
            self.where = struct.unpack("=H", self.call(2, 1, bytes(2)))[0]   # which of the TV's sockets this is
            self.call(3, 4, self.ADDRESSES.pack(bytes(4), 0, 5, 0, 0xffffffff, self.RC_KEYS, b"", bytes(4), bytes(4), bytes(4), bytes(48)))   # let go of what was there
            self.call(3, 4, self.claim())
        except OSError:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    @classmethod
    def claim(cls):
        """The request to be a player called "Flight board" that takes the remote's keys."""
        return cls.ADDRESSES.pack(bytes(4), 0, 5, 1, 0xffffffff, cls.RC_KEYS, b"Flight board", bytes([cls.PLAYER, 0, 0, 0]), bytes([3, 0, 0, 0]), bytes([0x10, 0, 0, 0]), bytes(48))

    def call(self, way, number, data):
        return fcntl.ioctl(self.fd, self.ASK(way, number, len(data)), data)

    def reply(self, message):
        """What to say to a message from the TV, as (words, to everyone), or None. It never switches the TV to this screen by itself."""
        what = message[1] if len(message) > 1 else None
        here = self.where.to_bytes(2, "big")
        if what == 0x86 and message[2:4] == here:   # "show the picture of this socket": then its remote is for us
            return b"\x82" + here, True
        return {0x8D: (b"\x8e\x00", False), 0x8F: (b"\x90\x00", False)}.get(what)   # the menu is on, and so is the board

    def answer(self, wait=30):
        ready = select.select([self.fd], [], [self.fd], wait)
        if ready[2]:
            _, kind, _, where, _ = self.EVENT.unpack(self.call(3, 7, bytes(self.EVENT.size)))
            if kind == 1 and where != self.where:   # another screen, or another socket
                raise OSError("the HDMI cable changed")
        if not ready[0]:
            return
        got = self.MESSAGE.unpack(self.call(3, 6, self.MESSAGE.pack(0, 0, 0, 1, 0, 0, bytes(16), *bytes(7))))
        message = got[6][:got[2]]
        said = self.reply(message)
        if said:
            words, everyone = said
            whole = bytes([(message[0] & 15 if message[0] & 15 != 15 else 4) << 4 | (15 if everyone else message[0] >> 4)]) + words
            self.call(3, 5, self.MESSAGE.pack(0, 0, len(whole), 0, 0, 0, whole.ljust(16, b"\0"), *bytes(7)))
