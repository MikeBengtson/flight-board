#!/usr/bin/env python3
"""Compares antennas fairly.

Traffic changes minute to minute, so counting aircraft alone is misleading. This measures what
share of the aircraft known to be in the air nearby (from adsb.lol) your antenna also hears.

  python3 tools/antenna_test.py --check                    is the receiver working?
  python3 tools/antenna_test.py "whip, office window"      test the antenna plugged in now
  python3 tools/antenna_test.py --results                  compare all tests so far
"""
import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from board.__main__ import load_config  # noqa: E402
from board.feeds import ONLINE, get_json, read_receiver  # noqa: E402
from board.aircraft import parse  # noqa: E402
from board.geo import NM_PER_MI, distance_nm  # noqa: E402

RESULTS = ROOT / "antenna_results.csv"
FIELDS = ["when", "antenna", "minutes", "heard_percent", "heard_percent_far", "farthest_mi", "aircraft_at_once", "strong_percent"]
NEAR_MI, FAR_MI = 30, 80


def miles(cfg, p):
    loc = cfg["location"]
    return distance_nm(loc["lat"], loc["lon"], p["lat"], p["lon"]) / NM_PER_MI


def flying(cfg, planes, limit):
    return {p["hex"]: miles(cfg, p) for p in planes
            if not p["ground"] and not p["hex"].startswith("~") and miles(cfg, p) <= limit}


def share(pairs):
    heard, total = sum(a for a, _ in pairs), sum(b for _, b in pairs)
    return round(100 * heard / total, 1) if total else None


def strong(source):
    """Share of messages arriving at near-full strength. Above 5% usually means too much gain."""
    try:
        stats = json.loads((Path(source).parent / "stats.json").read_text())["last5min"]["local"]
        accepted = sum(stats["accepted"])
        return round(100 * stats["strong_signals"] / accepted, 1) if accepted else None
    except (OSError, KeyError, ValueError, TypeError):
        return None


def test(cfg, name, minutes):
    source, loc = cfg["data"]["receiver"], cfg["location"]
    url = ONLINE[0][1].format(lat=loc["lat"], lon=loc["lon"], nm=round(FAR_MI * NM_PER_MI))
    near, far, counts, farthest = [], [], [], 0
    end = time.time() + minutes * 60
    while time.time() < end:
        mine = flying(cfg, read_receiver(source), 400)
        counts.append(len(mine))
        farthest = max([farthest, *mine.values()])
        try:
            known = flying(cfg, parse(get_json(url)), FAR_MI)
            for bucket, low, high in ((near, 0, NEAR_MI), (far, NEAR_MI, FAR_MI)):
                group = [h for h, d in known.items() if low <= d < high]
                bucket.append((sum(h in mine for h in group), len(group)))
        except Exception as e:
            print(f"\n  online comparison skipped once: {e}")
        print(f"\r  {max(0, end - time.time()) / 60:4.1f} min left, hearing {len(mine)} aircraft ", end="", flush=True)
        time.sleep(min(15, max(0, end - time.time())))
    print()
    row = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "antenna": name, "minutes": minutes,
           "heard_percent": share(near), "heard_percent_far": share(far), "farthest_mi": round(farthest),
           "aircraft_at_once": round(sum(counts) / len(counts), 1), "strong_percent": strong(source)}
    new = not RESULTS.exists()
    with RESULTS.open("a", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: "" if v is None else v for k, v in row.items()})


def results():
    if not RESULTS.exists():
        return print("No tests yet.")
    with RESULTS.open(newline="") as f:
        rows = list(csv.DictReader(f))
    score = lambda r: (float(r["heard_percent"] or 0), float(r["heard_percent_far"] or 0))
    print(f"{'Antenna':32} {'<' + str(NEAR_MI) + ' mi':>8} {str(NEAR_MI) + '-' + str(FAR_MI) + ' mi':>9} {'Farthest':>9} {'At once':>8} {'Strong':>7}")
    for r in sorted(rows, key=score, reverse=True):
        pct = lambda k: r[k] + "%" if r[k] else "-"
        print(f"{r['antenna'][:32]:32} {pct('heard_percent'):>8} {pct('heard_percent_far'):>9} "
              f"{r['farthest_mi'] + ' mi':>9} {r['aircraft_at_once']:>8} {pct('strong_percent'):>7}")
    print("\nBest first. The percentages are the share of known aircraft your antenna heard.")
    print("Strong above 5% means the gain is too high: lower it with  sudo readsb-gain 38.6")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("antenna", nargs="?", help="a name for this antenna and its position")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--results", action="store_true")
    a = ap.parse_args()
    cfg = load_config(ROOT / "config.toml")
    if cfg["location"]["lat"] is None:
        sys.exit("Set your location in flight-board.txt on the SD card first, then restart the Pi.")
    if a.results:
        return results()
    try:
        planes = read_receiver(cfg["data"]["receiver"])
    except Exception as e:
        sys.exit(f"The receiver is not giving data: {e}\nTry: systemctl status readsb")
    if a.check or not a.antenna:
        far = max((miles(cfg, p) for p in planes), default=0)
        return print(f"Receiver is working: {len(planes)} aircraft with positions, farthest {far:.0f} miles.")
    test(cfg, a.antenna, a.minutes)
    results()


if __name__ == "__main__":
    main()
