"""The recorder: remembers where every aircraft was, as the board's own radio heard it, and plays it back like a tape.

It always records. The last 24 hours are kept, and the newest replaces the oldest. Only real positions are kept and shown:
at most one every two seconds for each aircraft, and nothing in between is made up. For every minute it also keeps how many
aircraft there were, so a quiet sky and a board that was off are never confused.
Everything goes into one small database, written once a minute to be kind to the SD card.
An emergency (squawk 7700) is kept longer, with the minutes around it.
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

HOURS = 24
SPEEDS = 1, 2, 4, 8     # and the same backward, from 2
EVERY_S, WRITE_S, OLD_S = 2, 60, 30   # an aircraft's last position counts for this long, as on the live board
APART_S = 600        # heard again after this, it is another flight
FLIGHT_S = 75        # about how long the replay of one flight may take
SHORT_S = 30         # a flight heard for less than this has nothing to replay
ONE = struct.Struct("<IBiihhHHB")   # aircraft, seconds, place, altitude, climb, direction, speed, marks: 22 bytes
NONE, NONE_UP = -32768, 65535
BEFORE_S, AFTER_S = 600, 300   # what is kept around an emergency
LEAD_S = 120         # its replay starts this long before it
EVENTS = 50          # how many emergencies are kept
ABOUT = "callsign", "type", "registration", "category", "kind", "picture"
NOTE_S = 6           # how long a remark such as "Skipped 12 minutes" stays
log = logging.getLogger("board.tracks")


def packed(p, second):
    small = lambda v, by: NONE if v is None else max(-32767, min(32767, round(v / by)))
    return ONE.pack(int(p["hex"], 16), second, round(p["lat"] * 1e5), round(p["lon"] * 1e5), small(p["altitude"], 25), small(p["rate"], 16),
                    NONE_UP if p["track"] is None else round(p["track"] * 10) % 3600, NONE_UP if p["speed"] is None else min(65534, max(0, round(p["speed"]))),
                    bool(p["ground"]) + 2 * (p.get("speed_kind") == "airspeed") + 4 * (p.get("alert") is True))


class Tracks:
    def __init__(self, path=":memory:", hours=HOURS):
        self.hours, self.lock = hours, threading.RLock()
        self.db = self._open(str(path))
        self.start, self.rows, self.wrote = 0, [], None   # samples that wait for the next write: (time, packed)
        self.last, self.now, self.offset = {}, 0, None
        self.flights, self.changed = {}, set()   # hex -> [start, end, about] of what is heard now
        self.known, self.decoded = {}, {}
        self.events = {r[0]: [r[1], r[2], r[3]] for r in self.db.execute("select hex, first, last, name from events order by last")}   # the latest emergency of each aircraft
        self.minutes = dict(self.db.execute("select at, heard from minutes"))   # minute -> how many aircraft were heard in it. A missing one was not recorded
        self.sure = self.db.execute("select min(at) from minutes where sure").fetchone()[0]   # before this, nobody knows why a minute is missing
        self.minute, self.met, self.fresh = None, set(), set()   # the minute that is going on, who was heard in it, and which minutes wait for the next write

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
            if not db.execute("select 1 from sqlite_master where name='minutes'").fetchone():
                with db:
                    db.execute("create table minutes (at integer primary key, heard integer, sure integer)")
                    met = {}   # what an earlier version recorded is counted once
                    for base, data in db.execute("select base, data from parts"):
                        for one in ONE.iter_unpack(zlib.decompress(data)):
                            met.setdefault((base + one[1]) // 60, set()).add(one[0])
                    db.executemany("insert into minutes values (?,?,0)", [(at, len(who)) for at, who in met.items()])
            return db
        try:
            return ready()
        except (sqlite3.DatabaseError, zlib.error, struct.error) as e:   # damaged, for example by a power cut. It only holds a day, so a fresh one will do
            log.warning("the recording can't be read, starting a new one: %s", e)
            for end in ("", "-wal", "-shm"):
                f = Path(path + end)
                if f.exists():
                    f.replace(path + end + ".damaged")
            return ready()

    # ---- keeping
    def note(self, planes, now, steady=None, listening=True):
        """Keeps the new positions. steady: time.monotonic(), which shows when the clock was set and by how much.
        listening: False while the receiver is not answering, so this is no quiet sky but a gap."""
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
            if self.minute != int(now // 60):
                self.minute, self.met = int(now // 60), set()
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
                self.met.add(p["hex"])
            began = [self._event(p, now) for p in planes if p.get("alert") is True]
            if listening:
                self.minutes[self.minute] = max(self.minutes.get(self.minute, 0), len(self.met))
                self.fresh.add(self.minute)
                self.sure = self.minute if self.sure is None else min(self.sure, self.minute)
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
        moved = {at: self.minutes.pop(at) for at in self.fresh if at in self.minutes}
        self.fresh = {at + round(by / 60) for at in moved}
        self.minutes.update({at + round(by / 60): n for at, n in moved.items()})
        if self.sure in moved:
            self.sure += round(by / 60)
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
                with self.db:
                    self.db.executemany("insert into parts values (?,?,?,?)", part)
                    self.db.executemany("replace into flights values (?,?,?,?)", [(h, self.flights[h][0], self.flights[h][1], json.dumps(self.flights[h][2])) for h in self.changed if h in self.flights])
                    self.db.executemany("replace into events values (?,?,?,?)", [(h, *e) for h, e in self.events.items()])
                    self.db.executemany("replace into minutes values (?,?,1)", [(at, self.minutes[at]) for at in self.fresh])
                    self.db.execute("delete from events where rowid not in (select rowid from events order by first desc limit ?)", (EVENTS,))
                    self._drop(now - self.hours * 3600)
                self.fresh = set()
                self.rows, self.changed = [], set()
            except sqlite3.Error as e:
                log.warning("the recording could not be written: %s", e)
                if len(self.rows) > 50000:
                    self.rows = []
            for h in [h for h, f in self.flights.items() if now - f[1] > APART_S and h not in self.changed]:
                self.flights.pop(h), self.last.pop(h, None)

    def _drop(self, old):
        """Deletes what is too old, except the minutes around an emergency."""
        for name in ("parts", "flights"):
            self.db.execute(f"delete from {name} where last<? and not exists (select 1 from events e where {name}.last>=e.first-? and {name}.first<=e.last+?)", (old, BEFORE_S, AFTER_S))
        self.db.execute("delete from minutes where at<?", (old // 60,))
        for at in [at for at in self.minutes if at < old // 60]:
            del self.minutes[at]

    # ---- looking back
    def begins(self, now):
        """The oldest moment that can be played, or None."""
        with self.lock:
            kept = [at for at in self.minutes if now - self.hours * 3600 - 60 < at * 60 <= now]
            return max(min(kept) * 60, now - self.hours * 3600) if kept else None

    def gap(self, when):
        """(start, end) of the stretch without a recording around this moment, or None if there is one. An end is None where nothing follows."""
        with self.lock:
            at = int(when // 60)
            if at in self.minutes:
                return None
            before, after = max((m for m in self.minutes if m < at), default=None), min((m for m in self.minutes if m > at), default=None)
            return before and (before + 1) * 60, after and after * 60

    def activity(self, start, end):
        """For each minute from start to end: how many different aircraft were heard. None: nothing was recorded. -1: nothing is known, from before the board kept count."""
        with self.lock:
            return [self.minutes.get(at, None if self.sure is not None and at >= self.sure else -1) for at in range(int(start // 60), int(end // 60))]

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

    def flight(self, hexid, before=None):
        """(start, end) of the latest time it was heard, or None if too little is kept to replay."""
        with self.lock:
            f, before = self.flights.get(hexid), before or 1e12
            if not f or f[0] >= before:
                f = self.db.execute("select first, last from flights where hex=? and first<? order by last desc limit 1", (hexid, before)).fetchone()
            if not f:
                return None
            start, end = max(f[0], self.now - self.hours * 3600), min(f[1], self.now or f[1])
            return (start, end) if end - start >= SHORT_S else None


class Player:
    """The tape: a clock that runs through the past, forward or back. It knows nothing about aircraft."""

    def __init__(self):
        self.stop()

    def stop(self):
        self.on, self.paused, self.speed, self.hex, self.since, self.until, self.when, self.now = False, False, 1, None, None, None, 0, 0

    def start(self, at, now, until=None, speed=1, hex=None, paused=False):
        self.on, self.paused, self.speed, self.hex, self.since, self.until, self.when, self.now = True, paused, speed, hex, at, until, at, now

    def seek(self, at):
        self.when = at

    def wind(self, way):
        """One press of forward (1) or back (-1): twice as fast each time, and at twice the speed first when it did not go that way."""
        going = not self.paused and self.speed * way > 1
        self.speed = way * (min(SPEEDS[-1], abs(self.speed) * 2) if going else 2)
        self.paused = False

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
    """The radar's picture of the past. The flight that somebody looks at is always on it."""
    hex = None

    def nearest(self):
        every = sorted(self.seen.values(), key=lambda t: t["distance"])
        shown = every[:self.rules.get("flights", MOST)]
        if self.hex in self.seen and self.seen[self.hex] not in shown:
            shown[-1:] = [self.seen[self.hex]]
        return shown


def clock_words(at, now, look=None, seconds=True):
    """A moment of the recording in words, with the day when that is not today."""
    t, sec = datetime.fromtimestamp(at), ":%S" if seconds else ""
    words = t.strftime(f"%H:%M{sec}") if (look or {}).get("clock_hours") == "24" else t.strftime(f"%I:%M{sec} %p").lstrip("0")
    return words if t.date() == datetime.fromtimestamp(now).date() else f"{t:%b} {t.day}, {words}"


class Replay:
    """The recorder's controls. step() is called every second, and says whether the past is on show."""
    mine = ()

    def __init__(self, tracks, loc, rules=None):
        self.tracks, self.player, self.lock = tracks, Player(), threading.RLock()
        self.look_at = None   # the aircraft that somebody has opened or selected
        self.configure(loc, rules)

    def configure(self, loc, rules=None):
        with self.lock:
            self.loc, self.rules = loc, rules or {}
            self.player.stop()
            self._empty()

    def _empty(self):
        self.radar, self.fed, self.latest, self.remark = Past(self.loc, self.rules), None, {}, None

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

    def _say(self, words, now):
        self.remark = words, now + NOTE_S

    def step(self, now):
        """The moment on show, or None when the board is live."""
        with self.lock:
            p, when = self.player, self.player.step(now)
            gap = when is not None and p.until is None and self.tracks.gap(when)
            begins = self.tracks.begins(now)
            if gap and not (p.speed < 0 and (begins is None or when < begins)):   # the board was off: on to where the recording goes on
                back = p.speed < 0 and gap[0] and gap[0] > now - self.tracks.hours * 3600
                to = gap[0] - 1 if back else gap[1]
                if to is None or to >= now - 2:   # nothing between here and the present
                    p.stop()
                    when = None
                else:
                    p.seek(to)
                    when, long = to, round(((gap[1] or now) - (gap[0] or when)) / 60)
                    self._say(f"Skipped {f'{long // 60} h {long % 60} min' if long >= 60 else 'a minute' if long < 2 else f'{long} minutes'} without a recording", now)
            if when is None:
                if self.fed is not None:
                    self._empty()
                return None
            oldest = p.since if p.until is not None else begins
            if oldest is not None and when < oldest:   # the tape has run back to its start, or its start has caught up
                if p.speed < 0:
                    p.speed, p.paused = 1, True
                p.seek(oldest)
                when = oldest
                self._say("This is the oldest moment kept" if p.until is None else "This is where the flight begins", now)
            if self.fed is None or when < self.fed or when - self.fed > 300:
                remark = self.remark
                self._empty()
                self.remark, self.fed = remark, when - TRAIL * TRAIL_S
            self.radar.hex = self.look_at or p.hex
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
            return {**out, "unplaced": 0, "picked": self.look_at or self.player.hex, "replay": self.state(now, look)["now"]}

    def state(self, now, look=None):
        """For the phone and the bar: how far back it goes, and what is playing. "now" is None while the board is live."""
        with self.lock:
            p, out = self.player, {"first": self.tracks.begins(now), "last": now, "now": None, "events": self.tracks.emergencies()[:20]}
            if not p.on:
                return out
            seen = p.hex and (self.latest.get(p.hex) or self.tracks._about(p.hex, p.when)) or {}
            name = p.hex and (seen.get("callsign") or seen.get("registration") or p.hex)
            how = "paused" if p.paused else "normal speed" if p.speed == 1 else f"{abs(p.speed)}x {'forward' if p.speed > 0 else 'back'}"
            clock = clock_words(p.when, now, look)
            return {**out, "now": {"when": p.when, "speed": p.speed, "paused": p.paused, "hex": p.hex, "name": name, "since": p.since, "until": p.until, "clock": clock, "how": how,
                                   "note": self.remark[0] if self.remark and now < self.remark[1] else None, "say": f"Recorded{f', {name}' if name else ''}: {clock}, {how}"}}

    def day(self, now, look=None):
        """The recording in slices of an hour, oldest first: [{at, label, minutes}]. See Tracks.activity() for the minutes."""
        t = datetime.fromtimestamp(now)
        at, out = now - t.minute * 60 - t.second - t.microsecond / 1e6, []
        at = round(at)
        words = lambda x: x.strftime("%H:00") if (look or {}).get("clock_hours") == "24" else x.strftime("%I %p").lstrip("0")
        for i in range(self.tracks.hours, -1, -1):
            start = at - i * 3600
            minutes = self.tracks.activity(start, min(start + 3600, now // 60 * 60 + 60))
            if i < self.tracks.hours or any(n is not None and n >= 0 for n in minutes):   # the oldest hour is nearly gone
                out.append({"at": start, "label": words(datetime.fromtimestamp(start)), "minutes": minutes})
        return out

    def command(self, body, now):
        """What a phone or a remote asks for. Returns a problem in words, or None.
        press: play, pause, toggle, forward, back or live. at: a moment. hex: one flight. event: when an emergency began."""
        number = lambda k: body[k] if isinstance(body.get(k), (int, float)) and not isinstance(body[k], bool) and math.isfinite(body[k]) else None
        with self.lock:
            p, press, first = self.player, body.get("press"), self.tracks.begins(now)
            fitting = lambda length, most: next((s for s in SPEEDS if length / s <= most), SPEEDS[-1])
            if body.get("stop") or press == "live":
                p.stop()
                self._empty()
                return None
            if number("event") is not None:
                e = next((e for e in self.tracks.emergencies() if abs(e["first"] - body["event"]) < 1 and body.get("hex") in (None, e["hex"])), None)
                if not e:
                    return "That emergency is no longer kept."
                start, end = e["first"] - LEAD_S, min(e["last"] + AFTER_S / 2, now - 5)
                p.start(start, now, end, fitting(end - start, 2 * FLIGHT_S), e["hex"])
                return None
            if body.get("hex"):
                hexid = str(body["hex"]).upper()
                part = self.tracks.flight(hexid) if re.fullmatch("[0-9A-F]{6}", hexid) else None
                if not part:
                    return "Too little of that flight is kept to replay it."
                p.start(part[0], now, part[1] + 5, fitting(part[1] - part[0], FLIGHT_S), hexid)
                return None
            ready = first is not None and now - first >= SHORT_S
            if number("at") is not None:
                at = body["at"]
                if p.on and p.until and p.since <= at < p.until:   # still within the one flight
                    p.seek(at)
                elif not ready:
                    return "Nothing is recorded yet. Try again in a minute."
                else:
                    p.start(max(first, min(at, now - 5)), now, paused=p.on and p.paused)
                self.remark = None
                if not p.paused:
                    p.speed = 1
                return None
            if press == "toggle":
                press = "play" if p.on and (p.paused or p.speed != 1) else "pause"   # from any other speed back to normal first, as on a tape deck
            if press not in ("play", "pause", "forward", "back"):
                return "Unknown request."
            if not p.on:
                if press in ("play", "forward"):
                    return "This is live already."
                if not ready:
                    return "Nothing is recorded yet. Try again in a minute."
                p.start(now - 3, now, paused=press == "pause")
            if press == "play":
                p.speed, p.paused = 1, False
            elif press == "pause":
                p.paused = True
            else:
                p.wind(1 if press == "forward" else -1)
            return None
