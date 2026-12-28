"""Surprise me: another view, style and set of colors every few minutes. Needs no Pillow.

What the owner chose is never changed. While this mode is on, wear() lays the current surprise over it.
"""
import random
import threading

from . import look

GRACE_S = 30   # a surprise stays at least this long after somebody has looked at something else
ERAS = list(look.ERAS)


class Surprise:
    def __init__(self, chance=None):
        self.chance = chance or random.Random()
        self.lock = threading.Lock()   # a phone can ask for one while the board deals
        self.decks, self.last, self.on, self.since = {}, {}, {}, 0

    def deal(self, deck, cards):
        """The next card of a shuffled deck, so nothing comes back before the others have had their turn, and never twice in a row."""
        left = self.decks.setdefault(deck, [])
        card = next((c for c in left if c in cards and (c != self.last.get(deck) or len(cards) == 1)), None)
        if card is None:
            left[:] = [c for c in left if c not in cards] + self.chance.sample(cards, len(cards))
            card = next(c for c in left if c in cards and (c != self.last.get(deck) or len(cards) == 1))
        left.remove(card)
        self.last[deck] = card
        return card

    def next(self, now, places=()):
        """Picks the next surprise. places: which of the owner's airports can be shown, by their number on the list."""
        with self.lock:
            self.on, self.since = self._pick(places), now

    def _pick(self, places):
        view = self.deal("view", ["list", "radar", "airspace", "stats"] + (["airport"] if places else []))
        on = {"view": view}
        if view in ("list", "airport"):
            on["mode"] = self.deal("mode", list(look.CHOICES["mode"][1]))
        if view == "airport":   # it always looks up to date, so it has no decade
            on["airport_shown"] = self.deal("place", [str(p) for p in places])
            on["airport_range"] = self.deal("near", ["5", "10", "20", "40"])
        else:
            style = self.deal("style", ERAS + (["classic"] if view in ("list", "stats") else []))
            on["style" if view == "list" else f"{view}_style"] = style
            if view in ("list", "stats"):
                on["palette" if view == "list" else "stats_palette"] = self.deal(style, [str(i + 1) for i in range(len(look.PALETTES[style]))])
        if view == "airspace":
            on["airspace_tilt"] = self.deal("tilt", list(look.CHOICES["airspace_tilt"][1]))
        return on

    def begin(self, chosen, now, places=()):
        """The first surprise after the mode is chosen differs from what was on the display."""
        view = chosen["view"]
        self.last["view"] = view
        self.last["style"] = look.worn(chosen, view)["style"] if view in ("list", "radar", "airspace", "stats") else None
        self.next(now, places)

    def step(self, chosen, now, held, places=()):
        """Moves on when it is time. held: somebody is looking at one flight, the logbook, a replay or an alert, so the display stays."""
        if chosen["view"] != "surprise":
            self.on = {}
            return
        every = int(chosen["surprise_minutes"]) * 60
        if held:
            self.since = max(self.since, now - every + GRACE_S)
        elif not self.on or now - self.since >= every or now < self.since - 60 or self.on["view"] == "airport" and not places:
            self.next(now, places)

    def wear(self, chosen):
        """What the display shows: the owner's choices with the surprise on top."""
        return look.tidy({**chosen, "view": "list", **self.on}) if chosen["view"] == "surprise" else chosen

    def words(self):
        """The surprise in a few words, for the phone."""
        on, view = self.on, self.on.get("view")
        style = on.get("style") or on.get(f"{view}_style")
        color = on.get("palette") or on.get("stats_palette")
        parts = [look.CHOICES["view"][1].get(view), style and look.CHOICES["style"][1][style], color and look.PALETTES[style][int(color) - 1],
                 "mode" in on and style != "classic" and look.CHOICES["mode"][1][on["mode"]], "airspace_tilt" in on and f"{look.CHOICES['airspace_tilt'][1][on['airspace_tilt']].lower()} tilt"]
        return ", ".join(p for p in parts if p)
