"""Turns part of the logbook into one plain page: a title, facts, and rows of words. The HDMI screen
and the browser both draw this, so they always say the same thing."""
import time
from datetime import date


def day(t):
    return time.strftime("%b %-d, %Y", time.localtime(t)) if t else "–"


def moment(t):
    """Today shows the time; earlier dates show the day too."""
    if not t:
        return "–"
    at, now = time.localtime(t), time.localtime()
    clock = time.strftime("%-I:%M %p", at)
    if at[:3] == now[:3]:
        return f"Today, {clock}"
    return time.strftime("%b %-d, " if at.tm_year == now.tm_year else "%b %-d %Y, ", at) + clock


def flew(text, short=False):
    """When a type first flew. Some dates are known only to the month or year."""
    if not text:
        return None
    if len(text) == 4:
        return text
    d = date.fromisoformat(text if len(text) == 10 else text + "-01")
    month = f"{d:%b}" if short else f"{d:%B}"
    return f"{month} {d.day}, {d.year}" if len(text) == 10 else f"{month} {d.year}"


def miles(v):
    return "–" if v is None else f"{v:.1f} mi" if v < 10 else f"{v:,.0f} mi"


def feet(v):
    return "–" if v is None else f"{round(v):,} ft"


def times(n):
    return f"{n:,}"


def trip(v):
    return f"{v['origin']} to {v['destination']}" if v.get("origin") else ""


def kind_facts(t):
    first, most = t["first"], t["most"]
    facts = [("Type first flew", flew(t["first_flew"]) or "Not known"), ("First intercept", moment(t["first_seen"])),
             ("Latest intercept", moment(t["last_seen"])), ("Total intercepts", times(t["visits"])),
             ("Different aircraft", times(t["aircraft"])), ("Days heard", times(t["days"]))]
    if first:
        facts.append(("First heard on", " ".join(x for x in (first["airline"], first["flight"] or first["registration"]) if x)))
    facts += [("Closest", miles(t["closest"])), ("Farthest", miles(t["farthest"] or None)), ("Lowest", feet(t["lowest"])),
              ("Heard most", f"{most['registration'] or most['hex']}, {times(most['visits'])}")]
    if t["by_airline"]:
        facts.append(("Top airline", f"{t['by_airline'][0]['airline']}, {times(t['by_airline'][0]['visits'])}"))
    return facts


def country_facts(c):
    first = c["first"]
    facts = [("First intercept", moment(c["first_seen"])), ("Latest intercept", moment(c["last_seen"])), ("Total intercepts", times(c["visits"])),
             ("Different aircraft", times(c["aircraft"])), ("Days heard", times(c["days"])), ("Different cities", times(c["cities"]))]
    if first:
        facts.append(("First heard on", " ".join(x for x in (first["airline"], first["flight"] or first["registration"]) if x)))
    if c["towns"]:
        facts.append(("Top city", f"{c['towns'][0]['city']}, {times(c['towns'][0]['visits'])}"))
    if c["by_airline"]:
        facts.append(("Top airline", f"{c['by_airline'][0]['airline']}, {times(c['by_airline'][0]['visits'])}"))
    return facts + [("Closest", miles(c["closest"])), ("Farthest", miles(c["farthest"] or None)), ("Lowest", feet(c["lowest"]))]


def craft_facts(a):
    facts = [("Type", a["type_name"] or "Not known"), ("Flown by", a["airline"] or "Private owner"), ("First intercept", moment(a["first_seen"])),
             ("Latest intercept", moment(a["last_seen"])), ("Total intercepts", times(a["visits"])), ("Closest", miles(a["closest"])),
             ("Farthest", miles(a["farthest"] or None)), ("Lowest", feet(a["lowest"]))]
    if a["best_signal"] is not None and a["best_signal"] > -99:
        facts.append(("Strongest signal", f"{a['best_signal']:.1f} dB"))
    facts += [("Built", str(a["year"] or "Not known")), ("Type first flew", flew(a["first_flew"]) or "Not known"), ("Aircraft ID", a["hex"])]
    return facts


def row(r, cells):
    return {"picture": r.get("picture"), "shape": r.get("shape") or "jet", "new": bool(r.get("new")), "kind": r.get("kind"), "cells": cells}


def page(book, v, limit):
    book.flush()
    if v["id"] and v["view"] == "types":
        t = book.one_type(v["id"])
        if t:
            return {"title": t["name"] or t["type"], "note": "Aircraft type", "picture": t["picture"], "shape": t["shape"], "facts": kind_facts(t),
                    "heads": ["Latest aircraft", "Airline", "Latest intercept", "Intercepts"],
                    "rows": [row(a, [a["name"], a["airline"] or "Private", moment(a["last_seen"]), times(a["visits"])]) for a in t["latest"][:4]]}
    elif v["id"] and v["view"] == "countries":
        c = book.one_country(v["id"])
        if c:
            return {"title": c["name"], "note": "Country", "picture": c["picture"], "shape": "jet", "facts": country_facts(c),
                    "heads": ["Intercept", "Flight", "Route", "Closest"],
                    "rows": [row({}, [moment(x["start"]), x["flight"] or "–", trip(x) or "–", miles(x["closest"])]) for x in c["log"][:4]]}
    elif v["id"]:
        a = book.one(v["id"])
        if a:
            return {"title": a["name"], "note": "Aircraft", "new": a["new"], "kind": a["kind"], "picture": a["picture"], "shape": a["shape"], "facts": craft_facts(a),
                    "heads": ["Intercept", "Flight", "Route", "Closest"],
                    "rows": [row({}, [moment(x["start"]), x["flight"] or "–", trip(x) or "–", miles(x["closest"])]) for x in a["log"][:4]]}
    what = dict(words=v["words"], sort=v["sort"], only_new=v["only_new"], offset=v["offset"], limit=limit)
    if v["view"] == "aircraft":
        what["use"] = v.get("use")
    if v["view"] == "types":
        found = book.types(**what)
        heads = ["Aircraft type", "First flew", "First intercept", "Latest intercept", "Aircraft", "Intercepts"]
        rows = [row(t, [t["name"] or t["type"], flew(t["first_flew"], short=True) or "–", day(t["first_seen"]), moment(t["last_seen"]), times(t["aircraft"]),
                        times(t["visits"])]) for t in found["rows"]]
    elif v["view"] == "countries":
        found = book.countries(**what)
        heads = ["Country", "Cities", "First intercept", "Latest intercept", "Aircraft", "Intercepts"]
        rows = [row(c, [c["name"], times(c["cities"]), day(c["first_seen"]), moment(c["last_seen"]), times(c["aircraft"]), times(c["visits"])])
                for c in found["rows"]]
    else:
        found = book.aircraft(**what)
        heads = ["Aircraft", "Type", "Airline", "First intercept", "Latest intercept", "Intercepts"]
        rows = [row(a, [a["name"], a["type_name"] or "Not known", a["airline"] or "Private", day(a["first_seen"]), moment(a["last_seen"]),
                        times(a["visits"])]) for a in found["rows"]]
    last = min(found["offset"] + limit, found["total"])
    unit = v["view"]
    note = f"{found['offset'] + 1} to {last} of {found['total']:,} {unit}" if found["total"] else "Nothing recorded yet" if not v["words"] else "Nothing matches"
    return {"title": "Logbook", "note": note, "heads": heads, "rows": rows}
