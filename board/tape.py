"""The recorder's bar on the display: live or recorded, the time and speed, the buttons, the hours, and the minutes of one hour."""
import time
from datetime import datetime

from PIL import Image, ImageDraw


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def hatch(d, box, color, step):
    """Slanted lines: nothing was recorded here."""
    x, y, r, b = box
    high, at = b - y, x - (b - y)
    while at < r:
        a, c = max(x, at), min(r, at + high)
        d.line([(a, b - (a - at)), (c, b - (c - at))], fill=color)
        at += step


def icon(d, name, x, y, s, fill):
    """One of the signs of a tape recorder, s tall, around its middle."""
    h = s / 2
    if name in ("forward", "back"):
        way = 1 if name == "forward" else -1
        for k in (-1, 0):
            a = x + (k * .8 if way > 0 else -k * .8) * s
            d.polygon([(a, y - h), (a, y + h), (a + way * s * .8, y)], fill=fill)
    elif name == "play":
        d.polygon([(x - s * .38, y - h), (x - s * .38, y + h), (x + s * .5, y)], fill=fill)
    else:
        for a in (-.38, .1):
            d.rectangle([x + a * s, y - h, x + (a + .28) * s, y + h], fill=fill)


def panel(paint, bar, clock):
    """The bar as a picture, as large as the panel along the bottom."""
    W, H = paint.w, paint.foot
    im = Image.new("RGB", (W, H), paint.bg)
    d, edge = ImageDraw.Draw(im), W * .016
    d.line([(0, 0), (W, 0)], fill=paint.rule, width=2)
    f = H / 2 if paint.upright else H
    if bar.get("menu"):
        menu(paint, d, bar, clock, (edge, 0, W - edge, H))
    elif paint.upright:
        controls(paint, d, bar, clock, (edge, 0, W - edge, f))
        hours(paint, d, bar, (edge, f, W - edge, 2 * f))
    else:
        middle = W * .37
        controls(paint, d, bar, clock, (edge, 0, middle - edge, f))
        hours(paint, d, bar, (middle, 0, W - edge, f))
    return im


def menu(paint, d, bar, clock, box):
    """The choices that a remote can make: a row of keys, two rows where they don't fit in one."""
    x, y, right, low = box
    title, items, at, used = bar["menu"]
    f = low - y
    head = f * (.17 if paint.upright else .2)
    word = "LIVE" if bar["live"] else "RECORDED"
    paint.text(d, x, y + head * 1.25, title, head, paint.fg, True)
    a = x + d.textlength(title, font=paint.font(head, True)) + f * .15
    say = f"{word}  {clock if bar['live'] else bar['clock']}" + ("" if bar["live"] else f"  {bar['how']}")
    px = head * (.5 if paint.upright and bar["note"] and not bar["live"] else .8)   # an upright display has less room beside a note
    paint.text(d, right, y + head * 1.25, say, px, paint.mark, True, anchor="rs")
    room = right - d.textlength(say, font=paint.font(px, True)) - f * .12 - a
    paint.fitted(d, a, y + head * 1.25, bar["note"] or "OK chooses. Back closes.", head * .72, paint.mark if bar["note"] else paint.dim, room)
    rows = 2 if len(items) > (4 if paint.upright else 12) or paint.upright and items[0][1] else 1
    each, gap, top = -(-len(items) // rows), f * .05, y + head * 1.75
    tall, wide = (low - f * .06 - top - gap * (rows - 1)) / rows, (right - x - gap * (each - 1)) / each
    for n, (words, value) in enumerate(items):
        a, b = x + n % each * (wide + gap), top + n // each * (tall + gap)
        on = n == at
        ink = paint.bg if on else paint.fg
        d.rounded_rectangle([a, b, a + wide, b + tall], min(tall, wide) * .16, fill=paint.mark if on else mix(paint.bg, paint.fg, .1), outline=paint.mark if n == used and not on else None, width=max(2, round(f * .018)))
        middle, room = a + wide / 2, wide * .9
        for line, size, color, bold, drop in ((words, tall * (.3 if value else .36), ink, True, .42 if value else .62), (value, tall * .25, ink if on else paint.dim, False, .78)):
            if not line:
                continue
            while size > 8 and d.textlength(line, font=paint.font(size, bold)) > room:
                size -= .5
            paint.text(d, middle, b + tall * drop, line, size, color, bold, anchor="ms")


def controls(paint, d, bar, clock, box):
    x, y, right, low = box
    f, long = low - y, lambda w, px, bold=False: d.textlength(w, font=paint.font(px, bold))
    row, at = bar["focus"] or (None, None)
    word, px = "LIVE" if bar["live"] else "RECORDED", f * .15
    wide = long(word, px, True) + f * .2
    if bar["live"]:
        d.rounded_rectangle([x, y + f * .1, x + wide, y + f * .34], f * .05, outline=paint.mark, width=max(1, round(f * .015)))
    else:
        d.rounded_rectangle([x, y + f * .1, x + wide, y + f * .34], f * .05, fill=paint.mark)
    paint.text(d, x + f * .1, y + f * .275, word, px, paint.mark if bar["live"] else paint.bg, True)
    a = x + wide + f * .16
    when = clock if bar["live"] else bar["clock"]
    paint.fitted(d, a, y + f * .33, when, f * .3, paint.fg, right - a, True)
    how = "normal speed" if bar["live"] else ", ".join(w for w in (bar["name"], bar["how"]) if w)
    # the buttons, and under them what there is to say
    s, gap = f * .3, f * .09
    b = y + f * .58
    for n, name in enumerate(("back", "play" if bar["paused"] or bar["speed"] != 1 else "pause", "forward", "live")):
        fast = {"back": -1, "forward": 1}.get(name, 0) * bar["speed"] > 1
        w = f * .62 if name != "live" else long("Live", f * .16, True) + f * .36
        on = row == "buttons" and at == n
        fill = paint.mark if on else mix(paint.bg, paint.fg, .1)
        d.rounded_rectangle([x, b - s / 2, x + w, b + s / 2], f * .06, fill=fill, outline=paint.mark if fast and not on else None, width=max(1, round(f * .015)))
        ink = paint.bg if on else paint.mark if fast else paint.fg
        if name == "live":
            paint.text(d, x + w / 2, b + f * .055, "Live", f * .16, ink, True, anchor="ms")
        elif fast and not bar["paused"]:
            icon(d, name, x + w * .3, b, s * .4, ink)
            paint.text(d, x + w * .72, b + f * .055, f"{abs(bar['speed'])}x", f * .15, ink, True, anchor="ms")
        else:
            icon(d, name, x + w / 2, b, s * .46, ink)
        x += w + gap
    paint.fitted(d, x + gap, b + f * .055, how, f * .16, paint.fg, right - x - gap, True)
    note = bar["note"] or ("" if not bar["live"] else "OK chooses, Back closes. Up from the flights: menu.")
    paint.fitted(d, box[0], y + f * .9, note, f * .13, paint.mark if bar["note"] else paint.dim, right - box[0])


def hours(paint, d, bar, box):
    x, y, right, low = box
    f, slots = low - y, bar["hours"]
    row, dim, rule = (bar["focus"] or (None,))[0], paint.dim, paint.rule
    step, top, base = (right - x) / len(slots), y + f * .1, y + f * .42
    most = max([n for h in slots for n in h["minutes"] if n is not None] + [1])
    px = f * .125
    while px > 6 and max(d.textlength(h["label"], font=paint.font(px)) for h in slots) > step * .94:
        px -= .5
    for n, h in enumerate(slots):   # one slice for each hour: its time, and how busy it was
        a, b, here = x + n * step + 1, x + (n + 1) * step - 1, h["at"] == bar["hour"]
        d.rectangle([a, top, b, base], fill=mix(paint.bg, paint.mark, .32 if here else 0) if here else mix(paint.bg, paint.fg, .06), outline=paint.mark if here and row == "hours" else None, width=max(2, round(f * .02)))
        known, rise = [m for m in h["minutes"] if m is not None and m >= 0], base - top - f * .16
        if not known:
            hatch(d, (a, top + f * .15, b, base), rule, max(4, f * .05))
        else:
            each = (b - a - 2) / 12
            for k in range(12):   # five minutes for each little column
                part = [m for m in h["minutes"][k * 5:k * 5 + 5] if m is not None and m >= 0]
                if part and max(part):
                    tall = max(1, max(part) / most * rise)
                    d.rectangle([a + 1 + k * each, base - tall, a + 1 + (k + .7) * each, base], fill=mix(paint.bg, paint.mark, .9 if here else .55))
        paint.text(d, (a + b) / 2, top + px * 1.02, h["label"], px, paint.fg if here else dim, here, anchor="ms")
    h = next((h for h in slots if h["at"] == bar["hour"]), slots[-1])
    lead = f * .28
    left, top, base = x + lead, y + f * .5, y + f * .84
    each, most = (right - left) / 60, max([m for m in h["minutes"] if m is not None] + [4])
    paint.text(d, left - f * .06, top + f * .1, str(most), f * .11, dim, anchor="rs")
    paint.text(d, left - f * .06, base, "0", f * .11, dim, anchor="rs")
    spans, k = [], 0   # stretches without a recording, and those before the board kept count
    while k < len(h["minutes"]):
        m, n = h["minutes"][k], k
        while n < len(h["minutes"]) and h["minutes"][n] == m and (m is None or m < 0):
            n += 1
        if n > k:
            spans.append((k, n, "No recording" if m is None else "Nothing known"))
        elif m:
            d.rectangle([left + k * each + 1, base - m / most * (base - top), left + (k + 1) * each - 1, base], fill=mix(paint.bg, paint.mark, .8))
        k = max(n, k + 1)
    for a, b, words in spans:
        area = left + a * each, top, left + b * each, base
        hatch(d, area, rule, max(5, f * .06))
        size = f * .13
        if d.textlength(words, font=paint.font(size)) < area[2] - area[0] - f * .1:
            cx, half = (area[0] + area[2]) / 2, d.textlength(words, font=paint.font(size)) / 2 + f * .05
            d.rectangle([cx - half, (top + base) / 2 - size * .75, cx + half, (top + base) / 2 + size * .6], fill=paint.bg)
            paint.text(d, cx, (top + base) / 2 + size * .33, words, size, dim, anchor="ms")
    d.line([(left, base), (right, base)], fill=mix(paint.bg, paint.fg, .45))
    t = datetime.fromtimestamp(h["at"])
    say = lambda k: time.strftime("%H:%M" if ":" in h["label"] else "%I:%M", time.localtime(t.timestamp() + k * 60)).lstrip("0" if ":" not in h["label"] else "")
    for k, anchor in ((0, "ls"), (15, "ms"), (30, "ms"), (45, "ms")):
        paint.text(d, left + k * each, low - f * .03, say(k), f * .11, dim, anchor=anchor)
    paint.text(d, right, low - f * .03, "Aircraft per minute", f * .11, dim, anchor="rs")
    p = left + max(0, min(60, (bar["when"] - h["at"]) / 60)) * each
    if h["at"] <= bar["when"] < h["at"] + 3600:
        on = row == "minutes"
        q, ink = f * (.05 if on else .032), paint.fg
        d.line([(p, top - f * .02), (p, base + f * .02)], fill=ink, width=max(2, round(f * .02)))
        d.ellipse([p - q, base - q, p + q, base + q], fill=paint.mark if on else ink, outline=ink, width=max(1, round(f * .012)))
