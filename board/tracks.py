"""Remembers where every aircraft was, as the board's own radio heard it, and plays it back on the radar and the 3D airspace.

Only real positions are kept and shown: at most one every five seconds for each aircraft, and nothing in between is made up.
Everything goes into one small database, written once a minute to be kind to the SD card, and forgotten after some hours.
An emergency (squawk 7700) is always kept, with the minutes around it, also when no hours are kept.
Needs no Pillow.
"""
import json
import logging
import math
import re
import sqlite3
import struct
import threading
import time
import zlib
from datetime import datetime
from pathlib import Path

from .radar import KEEP_S, MOST, TRAIL, TRAIL_S, Radar

HOURS = 0, 6, 12, 24, 48, 72   # 0 keeps nothing
SPEEDS = 1, 5, 15, 30, 60
EVERY_S, WRITE_S, OLD_S = 5, 60, 30   # an aircraft's last position counts for this long, as on the live board
APART_S = 600        # heard again after this, it is another flight
QUIET_S = 60         # a longer stretch without any aircraft is skipped
FLIGHT_S = 75        # about how long the replay of one flight may take
SHORT_S = 30         # a flight heard for less than this has nothing to replay
ONE = struct.Struct("<IBiihhHHB")   # aircraft, seconds, place, altitude, climb, direction, speed, marks: 22 bytes
NONE, NONE_UP = -32768, 65535
BEFORE_S, AFTER_S = 600, 300   # what is kept around an emergency
LEAD_S = 120         # its replay starts this long before it
EVENTS = 50          # how many emergencies are kept
ABOUT = "callsign", "type", "registration", "category", "kind", "picture"
log = logging.getLogger("board.tracks")


def packed(p, second):
    small = lambda v, by: NONE if v is None else max(-32767, min(32767, round(v / by)))
    return ONE.pack(int(p["hex"], 16), second, round(p["lat"] * 1e5), round(p["lon"] * 1e5), small(p["altitude"], 25), small(p["rate"], 16),
                    NONE_UP if p["track"] is None else round(p["track"] * 10) % 3600, NONE_UP if p["speed"] is None else min(65534, max(0, round(p["speed"]))),
                    bool(p["ground"]) + 2 * (p.get("speed_kind") == "airspeed") + 4 * (p.get("alert") is True))


class Tracks:
    def __init__(self, path=":memory:", hours=24):
        self.hours, self.lock = hours, threading.RLock()
        self.db = self._open(str(path))
        self.start, self.rows, self.wrote = 0, [], None   # samples that wait for the next write: (time, packed)
        self.last, self.now, self.offset = {}, 0, None
        self.flights, self.changed = {}, set()   # hex -> [start, end, about] of what is heard now
        self.known, self.decoded = {}, {}
        self.events = {r[0]: [r[1], r[2], r[3]] for r in self.db.execute("select hex, first, last, name from events order by last")}   # the latest emergency of each aircraft
        self.ring, self.off = [], False   # the last minutes, while nothing else is kept

    @staticmethod
    def _open(path):
        def ready():
            db = sqlite3.connect(path, check_same_thread=False)
            db.execute("pragma journal_mode=wal")
            db.execute("pragma synchronous=normal")
            db.execute("create table if not exists parts (first real, last real, base integer, data blob)")
            db.execute("create index if not exists parts_last on parts (last)")
            db.execute("create table if not exists flights (hex text, first real, last real, about text, primary key (hex, first))")
            db.execute("create index if not exists flights_last on flights (last)")
            db.execute("create table if not exists events (hex text, first real, last real, name text, primary key (hex, first))")
            return db
        try:
            return ready()
        except sqlite3.DatabaseError as e:   # damaged, for example by a power cut. It only holds a day, so a fresh one will do
            log.warning("the replay history can't be read, starting a new one: %s", e)
            for end in ("", "-wal", "-shm"):
                f = Path(path + end)
                if f.exists():
                    f.replace(path + end + ".damaged")
            return ready()

    # ---- keeping
    def note(self, planes, now, steady=None):
        """Keeps the new positions. steady: time.monotonic(), which shows when the clock was set and by how much."""
        if self.off != (not self.hours):
            self.off = not self.hours
            if self.off:
                self.forget()
            else:
                self.rows, self.ring = [], []
        with self.lock:
            if steady is not None:
                moved = 0 if self.offset is None else now - steady - self.offset
                self.offset = now - steady
                if abs(moved) > 5:   # a Pi has no clock of its own, so it may start hours behind until it hears the time
                    self._shift(moved)
            elif now < self.now - 5:
                self.flush(self.now)
                self.last = {}
            self.now = now
            if not self.wrote or now < self.wrote:
                self.wrote = now
            for p in planes:
                if p["lat"] is None or not re.fullmatch("[0-9A-F]{6}", p["hex"]):
                    continue
                at = now - ((p.get("more") or {}).get("placed") or 0)   # when this position really came in
                if at < self.last.get(p["hex"], -1e18) + EVERY_S - .5:
                    continue
                if self.rows and not 0 <= at - self.start < 255:   # after a pause: the seconds count from a new start
                    self.flush(now)
                if not self.rows:
                    self.start = int(now) - 60
                second = int(at - self.start)
                if not 0 <= second <= 255:
                    continue
                self.last[p["hex"]] = at
                self.rows.append((self.start + second, packed(p, second)))
                f = self.flights.get(p["hex"]) or self._resume(p["hex"], at)
                if not f or at - f[1] > APART_S or at < f[0]:
                    f = [at, at, {}]
                self.flights[p["hex"]] = f
                f[1] = at
                f[2].update({k: p[k] for k in ABOUT if p.get(k) is not None})
                self.changed.add(p["hex"])
            began = [self._event(p, now) for p in planes if p.get("alert") is True]
        if any(began):
            self.flush(now)
        if now - self.wrote >= WRITE_S:
            self.flush(now)

    def _event(self, p, now):
        """An aircraft reports an emergency. True when it has just begun."""
        e = self.events.get(p["hex"])
        new = not e or not 0 <= now - e[1] < APART_S
        if new:
            e = self.events[p["hex"]] = [now, now, None]
        e[1], e[2] = now, p.get("callsign") or p.get("registration") or e[2] or p["hex"]
        return new

    def pinned(self, now):
        """True while the minutes around an emergency are being kept."""
        return any(e[0] <= now <= e[1] + AFTER_S for e in self.events.values())

    def emergencies(self):
        """The kept emergencies, newest first."""
        with self.lock:
            rows = {(h, a): (b, name) for h, a, b, name in self.db.execute("select hex, first, last, name from events")}
            rows.update({(h, e[0]): (e[1], e[2]) for h, e in self.events.items()})
            return [{"hex": h, "first": a, "last": b, "name": name} for (h, a), (b, name) in sorted(rows.items(), key=lambda r: -r[0][1])]

    def named(self, planes):
        """Takes the kind of flight, a better type and the picture from flights that were looked up."""
        with self.lock:
            for p in planes:
                f = p and self.flights.get(p["hex"])
                if f:
                    f[2].update({k: p[k] for k in ABOUT if p.get(k) is not None})

    def _resume(self, hexid, at):
        """The flight it was on before the board started again."""
        r = self.db.execute("select first, last, about from flights where hex=? and last>? and last<=? order by last desc limit 1", (hexid, at - APART_S, at + 5)).fetchone()
        return r and [r[0], r[1], json.loads(r[2])]

    def _shift(self, by):
        self.rows = [(t + by, one) for t, one in self.rows]
        self.start += by
        self.last = {k: t + by for k, t in self.last.items()}
        self.ring = [(a + by, b + by, base + round(by), data) for a, b, base, data in self.ring]
        for e in self.events.values():
            if self.now - e[1] < APART_S:   # one that is going on
                e[0], e[1] = e[0] + by, e[1] + by
        for h in self.changed:
            f = self.flights[h]
            f[0], f[1] = f[0] + by, f[1] + by
        self.wrote = self.wrote and self.wrote + by

    def flush(self, now=None):
        """Writes what waits, and forgets what is too old. A problem with the card must never stop the board."""
        with self.lock:
            now = now or self.now or time.time()
            self.wrote = now
            try:
                part = self.rows and [(min(t for t, _ in self.rows), max(t for t, _ in self.rows), round(self.start), zlib.compress(b"".join(one for _, one in self.rows), 3))] or []
                if not self.hours and not self.pinned(now):   # only the last minutes are remembered, in case an emergency follows
                    self.ring = [r for r in self.ring + part if r[1] > now - BEFORE_S]
                    self.rows, self.changed = [], set()
                    part = None
                else:
                    if self.ring:
                        part, self.ring, self.changed = self.ring + part, [], set(self.flights)
                    with self.db:
                        self.db.executemany("insert into parts values (?,?,?,?)", part)
                        self.db.executemany("replace into flights values (?,?,?,?)", [(h, self.flights[h][0], self.flights[h][1], json.dumps(self.flights[h][2])) for h in self.changed if h in self.flights])
                        self.db.executemany("replace into events values (?,?,?,?)", [(h, *e) for h, e in self.events.items()])
                        self.db.execute("delete from events where rowid not in (select rowid from events order by first desc limit ?)", (EVENTS,))
                        self._drop(now - self.hours * 3600)
                self.rows, self.changed = [], set()
            except sqlite3.Error as e:
                log.warning("the replay history could not be written: %s", e)
                if len(self.rows) > 20000:
                    self.rows = []
            for h in [h for h, f in self.flights.items() if now - f[1] > APART_S and h not in self.changed]:
                self.flights.pop(h), self.last.pop(h, None)

    def _drop(self, old):
        """Deletes what is too old, except the minutes around an emergency."""
        for name in ("parts", "flights"):
            self.db.execute(f"delete from {name} where last<? and not exists (select 1 from events e where {name}.last>=e.first-? and {name}.first<=e.last+?)", (old, BEFORE_S, AFTER_S))

    def forget(self):
        """Switched off: nothing is kept but emergencies, and what was kept goes."""
        with self.lock:
            self.rows, self.flights, self.changed, self.last, self.known, self.decoded, self.wrote = [], {}, set(), {}, {}, {}, None
            try:
                with self.db:
                    self._drop(1e12)
            except sqlite3.Error as e:
                log.warning("the replay history could not be emptied: %s", e)

    # ---- looking back
    def span(self):
        """(first, last) moment that is kept, or (None, None)."""
        if not self.hours:
            return None, None
        with self.lock:
            a, b = self.db.execute("select min(first), max(last) from parts where last>=?", (self.now - self.hours * 3600,)).fetchone()
            times = [t for t, _ in self.rows]
            ends = [t for t in (a, b, min(times, default=None), max(times, default=None)) if t is not None]
            if not ends:
                return None, None
            if not self.now:
                return min(ends), max(ends)
            return max(min(ends), self.now - self.hours * 3600), min(max(ends), self.now)

    def _part(self, row, base, data):
        """A stored part, unpacked, in order of time. The last few are kept, because a replay reads them again and again."""
        if row not in self.decoded:
            while len(self.decoded) > 5:
                self.decoded.pop(next(iter(self.decoded)))
            self.decoded[row] = sorted((base + r[1], *r) for r in ONE.iter_unpack(zlib.decompress(data)))
        return self.decoded[row]

    def between(self, after, until):
        """Every sample later than after and up to until, oldest first, as aircraft with their time in "at"."""
        with self.lock:
            out = [r for one in self.db.execute("select rowid, base, data from parts where last>? and first<=?", (after, until)).fetchall() for r in self._part(*one) if after < r[0] <= until]
            out += [(t, *ONE.unpack(one)) for t, one in self.rows if after < t <= until]
            return [self._plane(r) for r in sorted(out)]

    def _plane(self, r):
        at, number, _, lat, lon, alt, rate, track, speed, marks = r
        hexid = f"{number:06X}"
        about = self._about(hexid, at)
        return {"hex": hexid, "lat": lat / 1e5, "lon": lon / 1e5, "ground": bool(marks & 1), "altitude": None if alt == NONE else alt * 25, "rate": None if rate == NONE else rate * 16,
                "track": None if track == NONE_UP else track / 10, "speed": None if speed == NONE_UP else speed, "speed_kind": "airspeed" if marks & 2 else "ground", "alert": bool(marks & 4),
                "signal": None, "messages": None, "more": {}, "at": at, **{k: about.get(k) for k in ABOUT}}

    def _about(self, hexid, at):
        f = self.flights.get(hexid)
        if f and f[0] - 2 <= at <= f[1] + 2:
            return f[2]
        k = self.known.get(hexid)
        if not k or not k[0] - 2 <= at <= k[1] + 2:
            r = self.db.execute("select first, last, about from flights where hex=? and first<=? and last>=? order by first desc limit 1", (hexid, at + 2, at - 2)).fetchone()
            if len(self.known) > 2000:
                self.known.clear()
            k = self.known[hexid] = (r[0], r[1], json.loads(r[2])) if r else (at, at, {})
        return k[2]

    def at(self, when):
        """Every aircraft at that moment: its latest real position, unless that is older than the live board would show."""
        return list({p["hex"]: p for p in self.between(when - OLD_S, when)}.values())

    def next(self, after):
        """When the first sample after this moment came in, or None."""
        with self.lock:
            waiting = min((t for t, _ in self.rows if t > after), default=None)
            for row, first, base, data in self.db.execute("select rowid, first, base, data from parts where last>? order by last limit 2", (after,)).fetchall():
                found = first if first > after else next((r[0] for r in self._part(row, base, data) if r[0] > after), None)
                if found is not None:
                    return found if waiting is None else min(found, waiting)
            return waiting

    def flight(self, hexid, before=None):
        """(start, end) of the latest time it was heard, or None if too little is kept to replay."""
        with self.lock:
            f, before = self.flights.get(hexid), before or 1e12
            if not f or f[0] >= before:
                f = self.db.execute("select first, last from flights where hex=? and first<? order by last desc limit 1", (hexid, before)).fetchone()
            first, last = self.span()
            if not f or first is None:
                return None
            start, end = max(f[0], first), min(f[1], last)
            return (start, end) if end - start >= SHORT_S else None


class Player:
    """A clock that runs through the past. It knows nothing about aircraft."""

    def __init__(self):
        self.stop()

    def stop(self):
        self.on, self.paused, self.speed, self.hex, self.since, self.until, self.when, self.now = False, False, 1, None, None, None, 0, 0

    def start(self, at, now, until=None, speed=1, hex=None):
        self.on, self.paused, self.speed, self.hex, self.since, self.until, self.when, self.now = True, False, speed, hex, at, until, at, now

    def seek(self, at):
        self.when = at

    def step(self, now):
        """The moment to show, or None when it is over: at the end, or once it has caught up with the present."""
        if not self.on:
            return None
        if not self.paused:
            self.when += max(0, now - self.now) * self.speed
        self.now = now
        if self.when >= (now - 2 if self.until is None else min(self.until, now)):
            self.stop()
            return None
        return self.when


class Past(Radar):
    """The radar's picture of the past. The flight that is replayed is always on it."""
    hex = None

    def nearest(self):
        every = sorted(self.seen.values(), key=lambda t: t["distance"])
        shown = every[:self.rules.get("flights", MOST)]
        if self.hex in self.seen and self.seen[self.hex] not in shown:
            shown[-1:] = [self.seen[self.hex]]
        return shown


class Replay:
    """Plays the kept tracks. step() is called every second, and says whether a replay is on."""
    mine = ()

    def __init__(self, tracks, loc, rules=None):
        self.tracks, self.player, self.lock = tracks, Player(), threading.RLock()
        self.configure(loc, rules)

    def configure(self, loc, rules=None):
        with self.lock:
            self.loc, self.rules = loc, rules or {}
            self.player.stop()
            self._empty()

    def _empty(self):
        self.radar, self.fed, self.latest = Past(self.loc, self.rules), None, {}

    @property
    def on(self):
        return self.player.on

    def home(self, airports):
        """The owner's airports, for the scope."""
        self.mine = airports

    def _feed(self, until):
        """Brings the picture up to this moment, in the steps in which trails are drawn."""
        while self.fed < until:
            to = min(until, self.fed + TRAIL_S)
            planes = {p["hex"]: p for p in self.tracks.between(self.fed, to)}
            self.latest = {k: p for k, p in self.latest.items() if to - p["at"] <= self.rules.get("keep_s", KEEP_S)} | planes
            self.radar.note(list(planes.values()), to)
            self.radar.named(planes.values())
            self.fed = to

    def step(self, now):
        """The moment on show, or None when the board is live."""
        with self.lock:
            when = self.player.step(now)
            if when is None:
                if self.fed is not None:
                    self._empty()
                return None
            following = self.tracks.next(when)
            if following is None:
                self.player.stop()
                self._empty()
                return None
            if following - when > QUIET_S and not self.player.paused:   # nobody was there, or the board was off
                when = following
                self.player.seek(when)
            if self.fed is None or when < self.fed or when - self.fed > 300:
                self._empty()
                self.fed = when - TRAIL * TRAIL_S
            self.radar.hex = self.player.hex
            self._feed(when)
            return when

    def plane(self, hexid):
        """One aircraft at the moment on show, in the form the receiver gives, or None."""
        return self.latest.get(hexid)

    def planes(self):
        return list(self.latest.values())

    def report(self, look, now):
        """What Radar.report() gives, for the moment on show."""
        with self.lock:
            self.radar.home(self.mine)
            out = self.radar.report(look, 0, self.fed or now)
            return {**out, "unplaced": 0, "picked": self.player.hex, "replay": self.state(now, look)["now"]}

    def state(self, now, look=None):
        """For the phone: how far back it goes, and what is playing."""
        with self.lock:
            first, last = self.tracks.span()
            p, out = self.player, {"first": first, "last": last, "hours": self.tracks.hours, "now": None, "events": self.tracks.emergencies()[:20]}
            if not p.on:
                return out
            t = datetime.fromtimestamp(p.when)
            clock = t.strftime("%H:%M:%S") if (look or {}).get("clock_hours") == "24" else t.strftime("%I:%M:%S %p").lstrip("0")
            if t.date() != datetime.fromtimestamp(now).date():
                clock = f"{t:%b} {t.day}, {clock}"
            seen = p.hex and (self.latest.get(p.hex) or self.tracks._about(p.hex, p.when)) or {}
            name = p.hex and (seen.get("callsign") or seen.get("registration") or p.hex)
            how = "paused" if p.paused else "normal speed" if p.speed == 1 else f"{p.speed} times speed"
            return {**out, "now": {"when": p.when, "speed": p.speed, "paused": p.paused, "hex": p.hex, "name": name, "since": p.since, "until": p.until,
                                   "say": f"Replay{f' of {name}' if name else ''}: {clock}, {how}"}}

    def command(self, body, now):
        """What a phone asks for. Returns a problem in words, or None."""
        number = lambda k: body[k] if isinstance(body.get(k), (int, float)) and not isinstance(body[k], bool) and math.isfinite(body[k]) else None
        with self.lock:
            p = self.player
            if body.get("stop"):
                p.stop()
                self._empty()
                return None
            speed = number("speed")
            if "speed" in body and speed not in SPEEDS:
                return "The speed can be " + ", ".join(str(s) for s in SPEEDS[:-1]) + f" or {SPEEDS[-1]}."
            if number("event") is not None:
                e = next((e for e in self.tracks.emergencies() if abs(e["first"] - body["event"]) < 1 and body.get("hex") in (None, e["hex"])), None)
                if not e:
                    return "That emergency is no longer kept."
                start, end = e["first"] - LEAD_S, min(e["last"] + AFTER_S / 2, now - 5)
                p.start(start, now, end, speed or next((s for s in SPEEDS if (end - start) / s <= 2 * FLIGHT_S), SPEEDS[-1]), e["hex"])
                return None
            if not self.tracks.hours and not p.on:
                return "Replay is off. Choose how many hours to keep under Settings."
            first, last = self.tracks.span()
            if body.get("hex"):
                hexid = str(body["hex"]).upper()
                part = self.tracks.flight(hexid) if re.fullmatch("[0-9A-F]{6}", hexid) else None
                if not part:
                    return "Too little of that flight is kept to replay it."
                p.start(part[0], now, part[1] + 5, speed or next((s for s in SPEEDS if (part[1] - part[0]) / s <= FLIGHT_S), SPEEDS[-1]), hexid)
                return None
            ago = number("ago")
            at, seek = number("at") if "at" in body else None if ago is None else now - ago, number("seek")
            if at is not None and (first is None or last - first < SHORT_S):
                return "Nothing is kept yet. Try again in a few minutes."
            if at is not None:
                p.start(max(first, min(at, last - 5)), now, None, speed or 15)
                return None
            if not p.on:
                return "No replay is on."
            if seek is not None:
                if p.until and p.since <= seek < p.until or first is None:
                    p.seek(max(p.since, min(seek, (p.until or now) - 5)))
                else:
                    p.hex = p.until = None   # moved away from the one flight: everything from there on
                    p.seek(max(first, min(seek, last - 5)))
            if speed:
                p.speed = speed
            if isinstance(body.get("pause"), bool):
                p.paused = body["pause"]
            return None
