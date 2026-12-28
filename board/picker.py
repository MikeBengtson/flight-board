"""Puts flights in order and decides which of them are on screen.

Newest first: a new flight comes in at the front and the others move over one place. They never trade places, one change
follows another after GAP_S at the earliest, and nothing turns by itself. When a flight is gone, the gap closes.

Nearest first: flights come in pages that turn. A page holds still while people read it: the numbers move, the flights don't. Who comes, goes or changes places is
settled only when the page turns, or every SETTLE_S when one page stays up. An aircraft stays as long as on the radar.
"""
from .geo import NM_PER_MI, bearing, distance_nm
from .radar import KEEP_S

SWAP_MI = .4         # a flight must be this much nearer to pass the one above it, so neighbors don't trade places over and over
KEEP_FACTOR = 1.1    # flights are kept slightly past the edge, so nothing flickers there
SWAP_KT = 8          # the same for the fastest and the slowest
SETTLE_S = 20        # how long a page that isn't turned stays the same
GAP_S = 8            # newest first: when several flights arrive together, they come in one at a time, this far apart
BACK_S = 300         # newest first: a flight that is heard again within this time gets its old place back
BROWSE_S = 45        # newest first: this long after somebody turned the page, the newest flights are back
FIRST_PAGE = 2       # the nearest flights stay on screen this many times longer than the other pages


class Picker:
    def __init__(self, location, board):
        self.loc, self.b = location, board
        self.known = {}    # hex -> {"plane", "seen", "out"}: every flight that counts, and those still on screen
        self.order = []    # this round of pages, by hex. What has been shown stays put until the round is over
        self.shown = []    # the page on screen, by hex
        self.page, self.turned, self.settled, self.size = 0, None, None, board["rows"]
        self.line = None   # newest first: everything that has come in, the newest in front. None while the other order is used
        self.came = {}     # hex -> [number in order of arrival, last time it was live]
        self.near, self.best = None, {}   # the nearest flight of all, and the farthest, fastest and slowest
        self.asked = 0     # pages turned by hand since the last update. The web page asks from another thread

    def live(self, key, now):
        row = self.known.get(key)
        return bool(row) and not row["out"] and now - row["seen"] <= self.b.get("keep_s", KEEP_S)

    def pages(self):
        return max(1, -(-len(self.order) // self.b["rows"]))

    def arranged(self, page, now):
        """(order, flights on that page) if that page were put up now. Pages before it keep what they showed."""
        size, away = self.b["rows"], lambda key: self.known[key]["plane"]["distance"]
        before, now_live = self.order[:page * size], [k for k in self.known if self.live(k, now)]
        rest = [k for k in self.order[page * size:] if k in now_live]
        for key in now_live:
            if key not in before and key not in rest:
                rest.insert(next((i for i, k in enumerate(rest) if away(k) > away(key)), len(rest)), key)
        for i in range(1, len(rest)):   # move up past everything that is clearly farther
            while i and away(rest[i - 1]) - away(rest[i]) > SWAP_MI:
                rest[i - 1], rest[i] = rest[i], rest[i - 1]
                i -= 1
        here = rest[:size]
        if len(here) < size:   # the last page is filled up from the ones before
            fill = [k for k in before if k in now_live]
            here = fill[max(0, len(fill) - size + len(here)):] + here
        return before + rest, here

    def put_up(self, page, now, turned=True):
        order, here = self.arranged(page, now)
        if page and len(order) <= page * self.b["rows"]:   # nothing is left for this page
            page, (order, here) = 0, self.arranged(0, now)
            turned = True
        self.order, self.shown, self.page, self.settled, self.size = order, here, page, now, self.b["rows"]
        if turned or self.turned is None:
            self.turned = now
        for key in [k for k in self.known if k not in here and not self.live(k, now)]:
            del self.known[key]
        self.order = [k for k in self.order if k in self.known or k in order[:page * self.size]]

    def turn(self, way, now):
        """Somebody turned the page by hand. The clock for the next page starts again."""
        self.asked += way

    def note(self, planes, now, heard):
        present = {p["hex"] for p in planes}
        reach = self.b["radius_mi"] if self.b.get("show") == "overhead" else float("inf")
        for key in heard:   # heard, but not where: it waits at its last place, as on the radar
            if key in self.known and key not in present:
                self.known[key]["seen"] = now
        for p in planes:
            row = self.known.get(p["hex"])
            if p["altitude"] is None and row and not p["ground"]:   # one message without an altitude changes nothing
                p["altitude"] = row["plane"]["altitude"]
            counts = not p["ground"] and p["altitude"] is not None and self.b["min_altitude_ft"] <= p["altitude"] <= self.b["max_altitude_ft"]
            p["distance"] = distance_nm(self.loc["lat"], self.loc["lon"], p["lat"], p["lon"]) / NM_PER_MI
            p["bearing"] = bearing(self.loc["lat"], self.loc["lon"], p["lat"], p["lon"])
            if counts and p["distance"] <= reach * (KEEP_FACTOR if row else 1):
                self.known[p["hex"]] = {"plane": p, "seen": now, "out": False}
            elif row:
                row["out"] = True   # it landed or left the area, and leaves the screen at the next change

    def closest(self, now):
        """The nearest flight. Another one must be clearly nearer to take over, so the mark doesn't jump back and forth."""
        away = {k: self.known[k]["plane"]["distance"] for k in self.known if self.live(k, now)}
        best = min(away, key=away.get, default=None)
        if self.near not in away or away[self.near] - away[best] > SWAP_MI:
            self.near = best
        return self.near if len(away) > 1 else None

    def extremes(self, now):
        """{hex: [marks]} of the farthest, the fastest and the slowest flight of all that are heard. Another must be clearly farther,
        faster or slower to take over, so that the marks don't jump back and forth."""
        live, out = {k: self.known[k]["plane"] for k in self.known if self.live(k, now)}, {}
        for name, what, sign, slack in (("farthest", "distance", 1, SWAP_MI), ("fastest", "speed", 1, SWAP_KT), ("slowest", "speed", -1, SWAP_KT)):
            has = {k: sign * p[what] for k, p in live.items() if p.get(what)}
            best = max(has, key=has.get, default=None)
            if self.best.get(name) not in has or has[best] - has[self.best[name]] > slack:
                self.best[name] = best
            if len(has) > 2:   # of two flights, one is always both
                out.setdefault(self.best[name], []).append(name)
        return out

    def marked(self, plane, marks):
        return {**plane, **{name: True for name in marks.get(plane["hex"], ())}}

    def newest(self, now):
        """The flights on screen, newest first, and those that will probably be needed next."""
        size, live = self.b["rows"], [k for k in self.known if self.live(k, now)]
        for key in live:
            if key in self.came:
                self.came[key][1] = now
        self.came = {k: v for k, v in self.came.items() if now - v[1] <= BACK_S or k in self.shown}
        order = lambda keys: sorted(keys, key=lambda k: -self.came[k][0])
        enter = lambda key: self.came.__setitem__(key, [max((n for n, _ in self.came.values()), default=0) + 1, now])
        if self.line is None:   # the first look: nobody knows who came first, so the nearest are in front
            self.came = {}
            for key in sorted(live, key=lambda k: -self.known[k]["plane"]["distance"]):
                enter(key)
            self.line, self.shown, self.page, self.settled, self.size = order(live), order(live)[:size], 0, now, size
        waiting = [k for k in live if k not in self.came]
        if self.asked:
            way, self.asked = self.asked, 0
            self.line = order(k for k in live if k in self.came)
            pages = max(1, -(-len(self.line) // size))
            self.page = (min(self.page, pages - 1) + way) % pages
            start = max(0, min(self.page * size, len(self.line) - size))   # a full page, even at the end
            self.shown, self.settled, self.turned = self.line[start:start + size], now, now
        elif self.page and now - self.turned < BROWSE_S:
            pass   # somebody is reading an older page, so it holds still
        elif size != self.size or self.page or now - self.settled >= GAP_S:
            back = order(k for k in live if k in self.came)
            if waiting and size == self.size and not self.page:
                enter(waiting[0])
                back.insert(0, waiting.pop(0))
            if back[:size] != self.shown:
                self.settled = now
            self.line, self.shown, self.page = back, back[:size], 0
        self.size = size
        for key in [k for k in self.known if k not in self.shown and not self.live(k, now)]:
            del self.known[key]
        after = [k for k in self.line if k in self.known and k not in self.shown]
        return waiting[:1] + after[:1]

    def update(self, planes, now, heard=()):
        """Returns (this page, the next page, page number, pages, how many flights are not on this page).

        heard: every aircraft with a recent message, also those without a position.
        """
        self.note(planes, now, heard)
        if self.b.get("order") == "newest":
            soon, size, near = self.newest(now), self.b["rows"], self.closest(now)
            self.turned = self.turned if self.page else None   # the other order starts afresh
            marks = self.extremes(now)
            page = [{**self.marked(self.known[k]["plane"], marks), "nearest": k == near} for k in self.shown]
            rest = sum(self.live(k, now) and k not in self.shown for k in self.known)
            pages = max(self.page + 1, -(-sum(self.live(k, now) for k in self.known) // size))
            return page + [None] * (size - len(page)), [self.known[k]["plane"] for k in soon], self.page + 1, pages, rest
        if self.line is not None:
            self.line, self.turned = None, None
        size, every = self.b["rows"], self.b.get("page_seconds", 0)
        waiting = any(k not in self.shown and self.live(k, now) for k in self.known)
        if self.turned is None or size != self.size:
            self.put_up(0, now)
        elif self.asked:
            way, self.asked = self.asked, 0
            self.put_up((self.page + way) % self.pages(), now)
        elif every and self.pages() > 1 and now - self.turned >= every * (1 if self.page else FIRST_PAGE):
            self.put_up((self.page + 1) % self.pages(), now)
        elif len(self.shown) < size and waiting:   # there is room, so a new flight need not wait
            self.put_up(self.page, now, turned=False)
        elif (not every or self.pages() == 1) and now - self.settled >= SETTLE_S:
            self.put_up(self.page, now, turned=False)
        marks = self.extremes(now)
        page = [self.marked(self.known[k]["plane"], marks) for k in self.shown]
        pages = max(self.page + 1, self.pages())
        soon = [self.known[k]["plane"] for k in self.arranged((self.page + 1) % pages, now)[1]] if pages > 1 else []
        rest = sum(self.live(k, now) and k not in self.shown for k in self.known)
        return page + [None] * (size - len(page)), soon, self.page + 1, pages, rest
