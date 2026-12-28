#!/usr/bin/env python3
"""Makes web/art/right/: every airline picture facing right, with its name readable and lying along the body.

    python3 tools/turn-pictures.py [NAME ...]

Run it on a computer after adding a picture with words on it, and after saying where they are in web/art/lettering.json.
It measures the roofline and the row of windows, straightens that part of the body, lifts off only the letters, repairs
the paint behind them, and puts them back mirrored, so that mirroring the whole picture makes them right. The windows and
doors stay where they are. Where a name is painted across the windows, that stretch of the body is turned with it. Names on tails, and on aircraft without a window row, are turned as a whole patch instead.
"""
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
from board.livery import LETTERED, patched  # noqa: E402

ART, OUT, K = ROOT / "web" / "art", ROOT / "web" / "art" / "right", 3
lum = lambda p: (p[0] * 3 + p[1] * 6 + p[2]) / 10
far = lambda p, q: max(abs(p[0] - q[0]), abs(p[1] - q[1]), abs(p[2] - q[2]))


def line(points, tol):
    """(slope, height at x = 0, how many points) of the straight line most points agree on."""
    rnd, best = random.Random(1), []
    for _ in range(500 if len(points) > 3 else 0):
        (a, b), (c, d) = rnd.sample(points, 2)
        if abs(c - a) < 15 or abs(s := (d - b) / (c - a)) > .2:
            continue
        near = [p for p in points if abs(p[1] - b - s * (p[0] - a)) < tol]
        if len(near) > len(best):
            best = near
    if len(best) < 4:
        return None
    mx, my = sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    s = sum((x - mx) * (y - my) for x, y in best) / sum((x - mx) ** 2 for x, y in best)
    return s, my - s * mx, len(best)


def pieces(on):
    """Groups of touching dots. on: a set of (x, y)."""
    left, out = set(on), []
    while left:
        todo = [left.pop()]
        group = []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1), (x + 1, y + 1), (x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1)):
                if q in left:
                    left.discard(q)
                    todo.append(q)
        out.append(group)
    return out


def body(im, region):
    """The roofline and the window row near the words, or None where one can't be seen."""
    cx, cy, ex, _, _, fy = region
    px, (w, h) = im.load(), im.size
    x0, x1 = cx - ex, cx + ex
    roof = []
    for x in range(max(0, int(x0) + 4), min(w, int(x1) + 60)):
        y = next((y for y in range(max(0, int(cy - 60)), int(cy)) if px[x, y][3] > 200), None)
        if y is not None:
            roof.append((x, y))
    dark = {(x, y) for x in range(max(0, int(x0) - 8), min(w, int(x1) + 110)) for y in range(max(0, int(cy) - 28), min(h, int(cy) + 40)) if px[x, y][3] > 200 and lum(px[x, y]) < 95}
    row = []
    for group in pieces(dark):
        xs, ys = [p[0] for p in group], [p[1] for p in group]
        if 3 <= max(ys) - min(ys) + 1 <= 9 and 2 <= max(xs) - min(xs) + 1 <= 6 and len(group) >= 6:
            row.append((sum(xs) / len(xs), sum(ys) / len(ys)))
    return line(roof, 1), line(row, .8)


def relaid(im, region, tell=None):
    """The picture, still facing left, with the words mirrored in place. None if the body can't be measured."""
    roof, row = body(im, region)
    cx, cy, ex, ey, _, fy = region
    whole = False
    if not roof:
        return None
    if not row or not 5 < (row[0] - roof[0]) * cx + row[1] - roof[1] < 60:   # no window row to see: go by the words' own slope
        whole, row = True, (ey / ex, cy + fy - ey / ex * cx)
        if row[0] * cx + row[1] - roof[0] * cx - roof[1] < 5:
            return None
    px, (w, h) = im.load(), im.size
    top, low = (lambda x: roof[0] * x + roof[1]), (lambda x: row[0] * x + row[1])
    gap = low(cx) - top(cx)
    x0, x1 = cx - ex - 1.5, cx + ex + 1.5
    left = max(1, int(x0) - 26)
    wide_, high = (min(w - 2, int(x1) + 26) - left) * K, round(max(1.35, (cy + fy + 3 - top(cx)) / gap + .1, 1 + 7 / gap) * gap * K)
    place = lambda u, v: (left + u / K, top(left + u / K) + (low(left + u / K) - top(left + u / K)) * v / (gap * K))

    def look(get, x, y, most):
        x, y = min(max(x, 0), most[0] - 1.001), min(max(y, 0), most[1] - 1.001)
        i, j = int(x), int(y)
        a, b, c, d = get(i, j), get(i + 1, j), get(i, j + 1), get(i + 1, j + 1)
        p, q = x - i, y - j
        return tuple(a[n] * (1 - p) * (1 - q) + b[n] * p * (1 - q) + c[n] * (1 - p) * q + d[n] * p * q for n in range(3))

    flat = [[look(lambda i, j: px[i, j], *place(u, v), (w, h)) for u in range(wide_)] for v in range(high)]
    u0, u1 = (x0 - left) * K, (x1 - left) * K
    slant = (ey / ex - (roof[0] + row[0]) / 2) if ex else 0
    mid_v = (cy - top(cx)) * K
    in_words = lambda u, v: u0 <= u <= u1 and abs(v - mid_v - slant * (u - (u0 + u1) / 2)) <= (fy + 2.5) * K
    # Is the paint lighter than the words, or darker? The words cover less than half.
    some = sorted(lum(flat[v][u]) for v in range(0, high, 2) for u in range(max(0, int(u0)), min(wide_, int(u1)), 3) if in_words(u, v))
    if not some:
        return None
    middle = some[len(some) // 2]
    light = sum(some) / len(some) < middle + 2 or middle > 140
    # The bare paint of every row, a stretch at a time.
    step, paint = 10 * K, []
    for v in range(high):
        spots = []
        for u in range(0, wide_ + step, step):
            near = sorted(flat[v][max(0, u - 26 * K):u + 26 * K:2], key=lum)
            near = near[int(len(near) * .72):int(len(near) * .92) + 1] if light else near[int(len(near) * .15):int(len(near) * .4) + 1]
            spots.append(tuple(sum(p[n] for p in near) / len(near) for n in range(3)))
        paint.append([tuple(spots[u // step][n] + (spots[u // step + 1][n] - spots[u // step][n]) * (u % step) / step for n in range(3)) for u in range(wide_)])
    marked = {(u, v) for v in range(high) for u in range(wide_) if far(flat[v][u], paint[v][u]) > 26}
    # Now the paint again, more exactly: only from dots with nothing on them.
    clear = lambda u, v: not any((u + i, v + j) in marked for i in (-3, 0, 3) for j in (-3, 0, 3))
    better = []
    for v in range(high):
        free = [u for u in range(0, wide_, 2) if clear(u, v)]
        spots = {}
        for u in range(0, wide_ + step, step):
            near = [flat[v][x] for x in free if abs(x - u) <= 14 * K]
            if len(near) >= 6:
                spots[u] = tuple(sum(p[n] for p in near) / len(near) for n in range(3))
        better.append(spots)
    for v in range(high):
        spots, rows = {}, [w for w in sorted(range(max(0, v - 9), min(high, v + 10)), key=lambda w: abs(w - v)) if better[w]]
        for u in range(0, wide_ + step, step):
            row_ = next((w for w in rows[:5] if u in better[w]), None)
            known = better[row_] if row_ is not None else better[rows[0]] if rows else {}
            if known:
                spots[u] = known[min(known, key=lambda k: abs(k - u))]
        if spots:
            paint[v] = [tuple(spots[u // step * step][n] + (spots[(u // step + 1) * step][n] - spots[u // step * step][n]) * (u % step) / step for n in range(3)) for u in range(wide_)]
    line_v = gap * K
    words, windows, others = [], set(), []
    for group in pieces(marked):
        us, vs = [p[0] for p in group], [p[1] for p in group]
        a, b, c, d = min(us), max(us), min(vs), max(vs)
        inside = sum(in_words(u, v) for u, v in group) / len(group)
        if b - a < 7.5 * K and d - c < 10 * K and abs((c + d) / 2 - line_v) < 2.6 * K and (d - c) < 1.1 * 10 * K:
            windows.update(group)
            others.append((a, b, group))
        elif inside > .8 and len(group) > 12 and a >= u0 - 3 * K and b <= u1 + 3 * K:
            words.append((a, b, c, d, group))
        else:
            others.append((a, b, group))
    if not words:
        return None
    # A word drawn at a slight angle to the body is straightened.
    tall = max(d - c for _, _, c, d, _ in words)
    feet = [((a + b) / 2, d, c) for a, b, c, d, _ in words if d - c > .55 * tall and b - a < 2.2 * tall]
    lean = 0
    if len(feet) >= 4:
        slopes = lambda n: sorted((q[n] - p[n]) / (q[0] - p[0]) for i, p in enumerate(feet) for q in feet[i + 1:] if q[0] - p[0] > 4 * K)
        both = [s[len(s) // 2] for s in (slopes(1), slopes(2)) if s]
        lean = sum(both) / len(both) if both else 0
        lean = max(-.08, min(.08, lean))
    a, b = min(g[0] for g in words), max(g[1] for g in words)
    text = {p for g in words for p in g[4]}
    all_ = [q for q in marked if u0 + 3 * K < q[0] < u1 - 3 * K and in_words(*q) and q not in windows]
    v0, v1 = max(0, mid_v - (fy + 2) * K), min(high - 1, mid_v + (fy + 2) * K)
    high_v, low_v = mid_v - (fy - 2) * K, mid_v + (fy - 2) * K
    on_row = not whole and high_v < line_v + 3 * K and low_v > line_v - 3 * K
    across = on_row or whole or sum(q in text for q in all_) < .93 * len(all_)
    strange = set()
    if across:   # the name is painted over the windows, so that whole stretch of the body is turned
        a, b, lean = u0 + K, u1 - K, 0
        if not whole:   # and never half a window
            if on_row or high_v < line_v and low_v > line_v - 5 * K:
                v0, v1 = min(v0, line_v - 6 * K), max(v1, line_v + 6 * K)
            elif mid_v < line_v:
                v1 = min(v1, line_v - 5 * K)
            else:
                v0 = max(v0, line_v + 5 * K)
            v0, v1 = max(0, v0), min(high - 1, v1)
    shift = 0 if across else 1.5 * K   # a little more room beside the door, which is on the nose side
    centre = (a + b + shift) / 2
    grown = lambda dots, n: {(u + i, v + j) for u, v in dots for i in range(-n, n + 1) for j in range(-n, n + 1) if 0 <= u + i < wide_ and 0 <= v + j < high}
    soft = grown(text, K) - windows
    near = grown(text, K)
    if across:   # a door or window that is only partly in that stretch stays as it was
        strange = grown({q for c, d, group in others if (c < a < d or c < b < d) and sum(a <= x[0] <= b for x in group) < .6 * len(group) for q in group}, K)

    def cubic(x, y):
        """One smooth but sharp sample of the original."""
        i, j = math.floor(x), math.floor(y)
        k = lambda t: (1.5 * t - 2.5) * t * t + 1 if (t := abs(t)) < 1 else ((-.5 * t + 2.5) * t - 4) * t + 2 if t < 2 else 0
        tot = [0, 0, 0]
        for m in range(-1, 3):
            q = k(y - j - m)
            for n in range(-1, 3):
                c, f = px[min(w - 1, max(0, i + n)), min(h - 1, max(0, j + m))], q * k(x - i - n)
                for o in range(3):
                    tot[o] += c[o] * f
        return tot

    out = im.copy()
    pen = out.load()
    for x in range(left, left + wide_ // K):
        deep = low(x) - top(x)
        for y in range(max(0, int(top(x))), min(h, int(top(x) + deep * high / line_v) + 1)):
            u, v = (x - left) * K, (y - top(x)) / deep * line_v
            if not 0 <= v < high - 1 or not px[x, y][3]:
                continue
            here, old, was = (round(u), round(v)), 2 * centre - u, px[x, y]
            oldv = v + lean * (centre - u)
            there = round(old), round(oldv)
            fits = 0 <= there[0] < wide_ and 0 <= there[1] < high
            if across:
                edge = min(u - a, b - u, v - v0, v1 - v) / K + .5
                if edge <= 0 or not fits or here in strange and there not in text:
                    continue
                got, keep = cubic(*place(old, oldv)), min(1, edge / 1.5)
                if there in strange:
                    got = paint[here[1]][here[0]]
                got = [got[n] * keep + was[n] * (1 - keep) for n in range(3)]
            elif fits and there in near and there not in windows and here not in windows:
                p, q = paint[here[1]][here[0]], paint[there[1]][there[0]]
                got = [g + p[n] - q[n] for n, g in enumerate(cubic(*place(old, oldv)))]
            elif here in soft:
                got = paint[here[1]][here[0]]
            else:
                continue
            pen[x, y] = tuple(round(max(0, min(255, g))) for g in got) + (was[3],)
    if tell is not None:
        tell.append(f"{'across' if across else 'letters'} lean {lean:+.3f} words {len(words)} body {(roof[0] + row[0]) / 2:+.3f}")
    return out


def make(name):
    with Image.open(ART / f"{name}.webp") as im:
        im = im.convert("RGBA")
    notes, done = [], None
    if "-" in name:
        done = relaid(im, LETTERED[name][0], notes)
    out = patched(done or im, LETTERED[name][1:] if done else LETTERED[name])
    OUT.mkdir(exist_ok=True)
    out.save(OUT / f"{name}.webp", quality=88, method=6, alpha_quality=95)
    return name, notes[0] if notes else "whole patch"


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        for name, note in pool.map(make, sys.argv[1:] or sorted(LETTERED)):
            print(f"{name:10} {note}")
