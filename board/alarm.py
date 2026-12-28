"""Watches for aircraft that report an emergency: squawk 7700. Needs no Pillow.

Only what the board's own radio hears counts, and one reading is not enough: the code must still be there when more messages
have come in.
"""
CODE = "7700"
SURE_S = 2           # and it must have been there for this long
OVER_S = 15          # another code for this long, and the emergency is over
GONE_S = 120         # not heard for this long
DRILL_S = 60


class Alarms:
    def __init__(self):
        self.seen, self.active, self.practice = {}, {}, None

    def drill(self, hexid, now):
        """A practice alert for one flight. It is never recorded."""
        self.practice = {"hex": hexid, "until": now + DRILL_S}

    def note(self, planes, now):
        """Marks aircraft in an emergency with "alert": True, or "drill" for practice. Returns those whose emergency has just begun."""
        new = []
        for p in planes:
            key, code, count = p["hex"], (p.get("more") or {}).get("squawk"), p.get("messages")
            if code == CODE:
                a = self.active.get(key)
                if a:
                    a["last"] = a["heard"] = now
                    continue
                first = self.seen.setdefault(key, (now, count))
                if now - first[0] >= SURE_S and (count is None or count != first[1]):
                    self.active[key] = {"hex": key, "first": first[0], "last": now, "heard": now}
                    new.append(key)
            else:
                if code:
                    self.seen.pop(key, None)
                if key in self.active:
                    self.active[key]["heard"] = now
                    if not code:
                        self.active[key]["last"] = now   # it did not say anything else
        self.active = {k: a for k, a in self.active.items() if now - a["last"] <= (OVER_S if a["heard"] > a["last"] else GONE_S)}
        self.seen = {k: v for k, v in self.seen.items() if now - v[0] < 600}
        if self.practice and now > self.practice["until"]:
            self.practice = None
        for p in planes:
            if p["hex"] in self.active:
                p["alert"] = True
            elif self.practice and p["hex"] == self.practice["hex"]:
                p["alert"] = "drill"
        return new
