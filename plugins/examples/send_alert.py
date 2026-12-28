"""Sends a short message to a web address when a military flight comes within a few miles.

To use it, copy it one folder up, into plugins/, fill in ADDRESS there, set ON to True, and restart the board.
ADDRESS can be any service that takes a plain text POST, such as an ntfy topic. Treat it like a password.
"""
import logging
import queue
import threading
import time
import urllib.request

ON = False
ADDRESS = "https://example.com/your-secret-topic"
MILES = 10
AGAIN_S = 3600       # no second message about the same aircraft within this time
log = logging.getLogger("board.plugins.send_alert")
told, waiting = {}, queue.Queue(maxsize=20)


def send(words):
    request = urllib.request.Request(ADDRESS, data=words.encode(), headers={"Content-Type": "text/plain; charset=utf-8", "User-Agent": "flight-board-plugin"})
    urllib.request.urlopen(request, timeout=10).close()


def work():
    while True:
        words = waiting.get()
        try:
            send(words)
        except Exception as e:   # no internet, for example. The board goes on either way.
            log.warning("the message was not sent: %s", type(e).__name__)   # the address stays out of the messages


def on_flights(flights, config):
    if not ON:
        return
    now = time.time()
    for f in flights:
        if f["kind"] == "military" and f["distance"] <= MILES and now - told.get(f["hex"], 0) > AGAIN_S:
            told[f["hex"]] = now
            try:
                waiting.put_nowait(f'{f["flight"]}, {f["type_name"]}, {f["distance"]:.1f} miles away')
            except queue.Full:
                pass


threading.Thread(target=work, daemon=True).start()   # sending can take seconds, so it never happens inside on_flights
