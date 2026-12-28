"""Writes down military flights and rare types, once each, in note_rare.txt next to this file.

To use it, copy it one folder up, into plugins/, and restart the board.
"""
import logging
import time
from pathlib import Path

RARE = {"A388", "A124", "A3ST", "B744", "B748", "CONC", "DC3", "MD11", "B29", "B52", "C5M"}   # type codes, as in type
AGAIN_S = 6 * 3600   # the same aircraft is written down again after this long
NOTES = Path(__file__).with_suffix(".txt")
log = logging.getLogger("board.plugins.note_rare")
seen = {}            # aircraft -> when it was last on screen


def on_flights(flights, config):
    now = time.time()
    for f in flights:
        if f["kind"] != "military" and f["type"] not in RARE:
            continue
        new = now - seen.get(f["hex"], 0) > AGAIN_S
        seen[f["hex"]] = now
        if new:
            line = f'{time.strftime("%Y-%m-%d %H:%M")}  {f["flight"]}  {f["type_name"]}  {f["distance"]:.1f} mi'
            with NOTES.open("a", encoding="utf-8") as out:
                out.write(line + "\n")
            log.info("%s", line)
