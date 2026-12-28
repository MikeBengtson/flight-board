#!/usr/bin/env python3
"""A helper: a program of its own that asks the board what is on screen and announces the nearest flight.

    python3 nearest_flight.py                                  the board on this computer
    python3 nearest_flight.py http://flightpi.local:8090       a board on your home network
    python3 nearest_flight.py http://flightpi.local:8090 --say say     speak it on a Mac (on Linux, --say espeak)
"""
import argparse
import json
import shlex
import subprocess
import time
import urllib.request


def nearest(state):
    """The nearest flight on screen, or None. rows has a None for every free place."""
    return min((f for f in state["rows"] if f), key=lambda f: f["distance"], default=None) if state["status"] == "ok" else None


def words(f):
    """Leaves out what is not known instead of guessing it."""
    route = f["route"]
    return ", ".join(x for x in (f["airline"], f["flight"], f["type_name"], route and "from {} to {}".format(*(end["city"] or end["code"] for end in (route["origin"], route["destination"]))), f'{f["distance"]:.1f} miles away') if x)


def main():
    ap = argparse.ArgumentParser(description="Announces the nearest flight on the board.")
    ap.add_argument("board", nargs="?", default="http://127.0.0.1:8090")
    ap.add_argument("--say", help="a program that gets the words, such as say or espeak")
    ap.add_argument("--every", type=float, default=5, help="seconds between questions")
    ap.add_argument("--once", action="store_true", help="answer once and stop")
    args = ap.parse_args()
    last = None
    while True:
        try:
            with urllib.request.urlopen(args.board.rstrip("/") + "/api/board", timeout=10) as answer:
                f = nearest(json.load(answer))
        except (OSError, ValueError) as e:   # the board restarts now and then: ask again later
            print("The board is not answering:", e, flush=True)
            f = None
        if f and f["hex"] != last:
            last = f["hex"]
            print(words(f), flush=True)
            if args.say:
                subprocess.run([*shlex.split(args.say), words(f)], check=False)
        if args.once:
            return
        time.sleep(args.every)


if __name__ == "__main__":
    main()
