"""What somebody does at the display with only a remote or a keyboard: choose a flight, open it, and use the recorder.

There are four rows, from top to bottom: the flights, the buttons, the hours, and the minutes of one hour. Up and down move
between them, left and right within one. Up from the flights opens the menu: the view, its range, following, and the last emergency. The browser's page (web/watch.js) works the same way, but each page chooses for itself.
"""
import logging
import threading
import time

from . import look

BAR_S, PICK_S = 15, 60     # how long the bar and a chosen flight stay after the last key
MINUTE_S, FAR_S = 60, 300  # one step along the minutes, and one while the key is held down
ROWS = "flights", "buttons", "hours", "minutes"   # as they are drawn, and as in the browser
BUTTONS = "back", "toggle", "forward", "live"
MENU = "view", "range", "follow", "emergency"
log = logging.getLogger("board.watch")


class Watch:
    def __init__(self, board):
        self.board, self.lock = board, threading.RLock()
        self.row, self.hex, self.button, self.hour = "flights", None, 1, None
        self.until, self.picked_until, self.said = 0, 0, None
        self.held, self.last = 0, (None, 0)
        self.menu, self.item, self.choice = None, 0, 0   # None, "top" or the list that is open; the item in the menu; the one in that list

    # ---- what the screen shows
    def flights(self):
        """The aircraft on the display, in the order in which it lists them."""
        s, view = self.board.state, self.board.view_now(time.time())
        if view == "airport":
            f = s.get("field") or {}
            return [t["hex"] for t in (*f.get("arrivals", ()), *f.get("departures", ()))]
        if view in ("radar", "airspace"):
            return [t["hex"] for t in (s.get("radar") or {}).get("targets", ())]
        return [] if view == "stats" else [r["hex"] for r in s["rows"] if r]

    def chosen(self, now):
        """The flight with the frame around it, or None."""
        if self.board.open:
            return self.board.open["hex"] if self.hex else None
        if now > self.picked_until:
            self.hex = None
        return self.hex

    def name(self, hexid):
        """What the lists on the display call an aircraft."""
        s = self.board.state
        f, r = s.get("field") or {}, s.get("radar") or {}
        for t in (*s.get("rows", ()), *r.get("targets", ()), *f.get("arrivals", ()), *f.get("departures", ())):
            if t and t["hex"] == hexid:
                return t.get("flight") or t.get("name") or hexid
        return hexid

    def ranges(self, now):
        """The setting for the range of the view on the display, with its choices, or None for a view without one."""
        view, lk = self.board.view_now(now), self.board.look
        key = {"radar": "radar_range", "airspace": "radar_range", "airport": "airport_range"}.get(view)
        return key and (key, [(k, f"{k} {lk['distance_unit']}" if words == k else words) for k, words in look.CHOICES[key][1].items()])

    def views(self):
        return [(k, words) for k, words in look.CHOICES["view"][1].items() if k != "airport" or self.board.places()]

    def options(self, now):
        """(title, [(words, value)], the chosen one, the one in use) of the menu that is open."""
        board = self.board
        if self.menu == "view":
            return "View", [(w, None) for _, w in self.views()], self.choice, next((i for i, (k, _) in enumerate(self.views()) if k == board.cfg["look"]["view"]), None)
        reach = self.ranges(now)
        if self.menu == "range" and reach:
            return "Range", [(w, None) for _, w in reach[1]], self.choice, next((i for i, (k, _) in enumerate(reach[1]) if k == board.look[reach[0]]), None)
        event = next(iter(board.tracks.emergencies()), None)
        picked = board.open["hex"] if board.open else self.chosen(now)
        return "Menu", [("View", look.CHOICES["view"][1][board.cfg["look"]["view"]]), ("Range", dict(reach[1])[board.look[reach[0]]] if reach else "Not in this view"),
                        ("Stop following", board.follow.name) if board.follow else ("Follow", "Not in a recording" if board.replay.on else self.name(picked) if picked else "Choose a flight first"),
                        ("Last emergency", f"{event['name']}, {time.strftime('%b %d', time.localtime(event['first'])).replace(' 0', ' ')}" if event else "None recorded")], self.item, None

    def bar(self, now):
        """The recorder's bar for the display, or None while it is hidden. It always shows during playback."""
        board = self.board
        with self.lock:
            state = board.replay.state(now, board.look)["now"]
            shows = now < self.until
            if not shows:
                self.row, self.hour, self.menu = "flights", None, None
                if not state:
                    return None
            when, hours = state["when"] if state else now, board.replay.day(now, board.look)
            at = self.hour if self.hour is not None and self.row == "hours" else when
            slot = next((h for h in reversed(hours) if h["at"] <= at), hours[0])
            said = self.said[0] if self.said and now < self.said[1] else None
            return {"menu": self.options(now) if self.menu else None, "live": state is None, "clock": state["clock"] if state else None, "how": state["how"] if state else None, "paused": bool(state and state["paused"]), "speed": state["speed"] if state else 1,
                    "name": state["name"] if state else None, "note": said or (state and state["note"]), "when": when, "hours": hours, "hour": slot["at"],
                    "focus": (self.row, self.button if self.row == "buttons" else None) if shows and self.row != "flights" else None}

    # ---- keys
    def press(self, key):
        """One key of a remote. Unknown keys do nothing."""
        now = time.time()
        with self.lock:
            self.held = self.held + 1 if self.last[0] == key and now - self.last[1] < .4 else 0
            self.last = key, now
            does = getattr(self, f"on_{key}", None)
            if not does:
                return
            does(now)
        self.board.changed()

    def tape(self, body, now):
        self.menu = None
        problem = self.board.rewind(body)
        self.said = (problem, now + 6) if problem else None
        self.until = now + BAR_S

    def move(self, way, now):
        """Left or right within the row."""
        if self.row != "flights" or self.menu:
            self.until = now + BAR_S
        if self.menu:
            most = len(self.options(now)[1]) - 1
            if self.menu == "top":
                self.item = max(0, min(most, self.item + way))
            else:
                self.choice = max(0, min(most, self.choice + way))
        elif self.row == "buttons":
            self.button = max(0, min(len(BUTTONS) - 1, self.button + way))
        elif self.row == "minutes":
            state = self.board.replay.state(now)["now"]
            self.tape({"at": (state["when"] if state else now) + way * (FAR_S if self.held > 6 else MINUTE_S)} if state or way < 0 else {"press": "forward"}, now)
        elif self.row == "hours":
            at = [h["at"] for h in self.board.replay.day(now)]
            here = self.hour if self.hour is not None else self.bar(now)["hour"]
            self.hour = at[max(0, min(len(at) - 1, (at.index(here) if here in at else len(at) - 1) + way))]
        else:
            order = self.flights()
            if not order:
                return
            was = self.board.open["hex"] if self.board.open else self.chosen(now)
            self.hex = order[(order.index(was) + way) % len(order)] if was in order else order[0 if way > 0 else -1]
            self.picked_until = now + PICK_S
            if self.board.open:
                self.board.show_flight(self.hex)

    def on_left(self, now):
        self.move(-1, now)

    def on_right(self, now):
        self.move(1, now)

    def on_down(self, now):
        if self.menu and now < self.until:
            return self.on_close(now)
        self.menu = None
        self.row = ROWS[min(len(ROWS) - 1, ROWS.index(self.row) + 1)] if now < self.until else "buttons"
        self.until = now + BAR_S

    def on_up(self, now):
        if self.row == "flights" or now >= self.until:
            if not self.menu or now >= self.until:
                self.menu, self.item, self.row = "top", 0, "flights"
            self.until = now + BAR_S
            return
        self.row = ROWS[max(0, ROWS.index(self.row) - 1)] if now < self.until else "flights"
        if self.row == "flights":
            self.until = 0
            if not self.hex:
                self.move(1, now)

    def choose(self, now):
        """OK in the menu."""
        board, self.until = self.board, now + BAR_S
        say = lambda words: setattr(self, "said", (words, now + 6))
        if self.menu == "top":
            what = MENU[self.item]
            if what in ("view", "range"):
                if what == "range" and not self.ranges(now):
                    return say("The list and the stats have no range")
                self.menu = what
                self.choice = self.options(now)[3] or 0
            elif what == "follow":
                problem = self.follow(now)
                if problem:
                    return say(problem)
                self.menu, self.until = None, 0
            else:
                event = next(iter(board.tracks.emergencies()), None)
                if not event:
                    return say("No emergency has been recorded yet")
                self.menu = None
                self.tape({"event": event["first"], "hex": event["hex"]}, now)
        elif self.menu == "view":
            problem = board.admin.change({"view": self.views()[self.choice][0]})
            if problem:
                return say(problem)
            self.menu, self.until, self.hex = None, 0, None
        else:
            key, choices = self.ranges(now) or (None, None)
            if not key:
                self.menu = "top"
                return
            problem = board.admin.change({key: choices[min(self.choice, len(choices) - 1)][0]})   # stays open, to try another
            if not problem and board.look[key] != board.cfg["look"][key]:
                problem = "Surprise me chooses the range for now"
            if problem:
                say(problem)

    def follow(self, now):
        """Follows the chosen flight, or ends that. Returns a problem, or None."""
        board, hexid = self.board, self.board.open["hex"] if self.board.open else self.chosen(now)
        if board.follow:
            return board.follow_flight(None, None)
        if board.replay.on:
            return "Return to live first"
        if not hexid:
            return "Choose a flight first: Back, then left or right"
        way = board.ways(hexid)
        return board.follow_flight(hexid, *way) if way else "Only flights to or from your airports can be followed"

    def on_ok(self, now):
        if self.menu and now < self.until:
            return self.choose(now)
        if self.row != "flights" and now < self.until:
            self.until = now + BAR_S
            if self.row == "buttons":
                self.tape({"press": BUTTONS[self.button]}, now)
            elif self.row == "minutes":
                self.tape({"press": "toggle"}, now)
            else:
                here = next((h for h in self.board.replay.day(now) if h["at"] == self.bar(now)["hour"]), None)
                if here and any(n is not None and n >= 0 for n in here["minutes"]):
                    self.tape({"at": here["at"]}, now)
                    self.hour = None
                    self.row = "minutes"
                else:
                    self.said = "No recording in that hour", now + 6
        elif self.board.open:
            self.board.show_flight(None)
        elif self.chosen(now):
            if not self.board.show_flight(self.hex):
                self.hex = None
        else:
            self.move(1, now)

    def on_close(self, now):
        """Back: closes one thing at a time, the top one first."""
        if self.menu and now < self.until:
            self.menu, self.until = ("top", now + BAR_S) if self.menu != "top" else (None, 0)
        elif self.board.open:
            self.board.show_flight(None)
            self.picked_until = now + PICK_S
        elif now < self.until:
            self.until, self.row = 0, "flights"
        elif self.board.view:
            self.board.show_logbook(None)
        else:
            self.hex = None

    def on_menu(self, now):
        if self.menu and now < self.until:
            self.menu, self.until = None, 0
        else:
            self.menu, self.item, self.row, self.until = "top", 0, "flights", now + BAR_S

    def on_play(self, now):
        if self.board.replay.on:
            return self.tape({"press": "play"}, now)
        self.menu, self.row, self.until = None, "buttons", now + BAR_S

    def on_toggle(self, now):
        self.tape({"press": "toggle"}, now)

    def on_pause(self, now):
        self.tape({"press": "pause"}, now)

    def on_forward(self, now):
        self.tape({"press": "forward"}, now)

    def on_back(self, now):
        self.tape({"press": "back"}, now)

    def on_live(self, now):
        self.tape({"press": "live"}, now)
        self.until, self.row = now + 3, "flights"
