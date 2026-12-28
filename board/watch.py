"""What somebody does at the display with only a remote or a keyboard: choose a flight, open it, and use the recorder.

There are four rows, from top to bottom: the flights, the buttons, the minutes of one hour, and the hours. Up and down move
between them, left and right within one. The browser's page (web/watch.js) works the same way, but each page chooses for itself.
"""
import logging
import threading
import time

BAR_S, PICK_S = 15, 60     # how long the bar and a chosen flight stay after the last key
MINUTE_S, FAR_S = 60, 300  # one step along the minutes, and one while the key is held down
ROWS = "flights", "buttons", "minutes", "hours"
BUTTONS = "back", "toggle", "forward", "live"
log = logging.getLogger("board.watch")


class Watch:
    def __init__(self, board):
        self.board, self.lock = board, threading.RLock()
        self.row, self.hex, self.button, self.hour = "flights", None, 1, None
        self.until, self.picked_until, self.said = 0, 0, None
        self.held, self.last = 0, (None, 0)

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

    def bar(self, now):
        """The recorder's bar for the display, or None while it is hidden. It always shows during playback."""
        board = self.board
        with self.lock:
            state = board.replay.state(now, board.look)["now"]
            shows = now < self.until
            if not shows:
                self.row, self.hour = "flights", None
                if not state:
                    return None
            when, hours = state["when"] if state else now, board.replay.day(now, board.look)
            at = self.hour if self.hour is not None and self.row == "hours" else when
            slot = next((h for h in reversed(hours) if h["at"] <= at), hours[0])
            said = self.said[0] if self.said and now < self.said[1] else None
            return {"live": state is None, "clock": state["clock"] if state else None, "how": state["how"] if state else None, "paused": bool(state and state["paused"]), "speed": state["speed"] if state else 1,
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
        problem = self.board.rewind(body)
        self.said = (problem, now + 6) if problem else None
        self.until = now + BAR_S

    def move(self, way, now):
        """Left or right within the row."""
        if self.row != "flights":
            self.until = now + BAR_S
        if self.row == "buttons":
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
        self.row = ROWS[min(len(ROWS) - 1, ROWS.index(self.row) + 1)] if now < self.until else "buttons"
        self.until = now + BAR_S

    def on_up(self, now):
        self.row = ROWS[max(0, ROWS.index(self.row) - 1)] if now < self.until else "flights"
        if self.row == "flights":
            self.until = 0
            if not self.hex:
                self.move(1, now)

    def on_ok(self, now):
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
        if self.board.open:
            self.board.show_flight(None)
            self.picked_until = now + PICK_S
        elif now < self.until:
            self.until, self.row = 0, "flights"
        elif self.board.view:
            self.board.show_logbook(None)
        else:
            self.hex = None

    def on_menu(self, now):
        if now < self.until:
            self.until, self.row = 0, "flights"
        else:
            self.until, self.row = now + BAR_S, "buttons"

    def on_play(self, now):
        self.tape({"press": "play"}, now) if self.board.replay.on else self.on_menu(now)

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
