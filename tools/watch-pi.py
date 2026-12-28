#!/usr/bin/env python3
"""A live page about a Pi, on your own computer:  python3 tools/watch-pi.py [NAME]     then open http://127.0.0.1:8767

NAME is how you sign in with ssh, without a password; flightpi if left out. It only reads. Nothing on the Pi is changed.
"""
import json, re, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST, PORT, EVERY = (sys.argv[1:] or ["flightpi"])[0], 8767, 4
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9@._-]*", HOST):
    sys.exit("That is not a name ssh can use.")
LINK = Path(tempfile.mkdtemp()) / "link"   # one sign-in is kept open and shared, which is easier on a small Pi
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
       "-o", "ControlMaster=auto", "-o", f"ControlPath={LINK}", "-o", "ControlPersist=30", HOST]
LOGS = {"setup": "-u flight-board-setup", "board": "-u flight-board", "antenna": "-u readsb",
        "updates": "-u flight-board-update -u flight-board-update-now", "everything": ""}
ASK = r'''
say() { printf '\n@@%s\n' "$1"; }
cd /opt/flight-board 2>/dev/null
say boot; cat /proc/sys/kernel/random/boot_id
say uptime; cat /proc/uptime
say load; cat /proc/loadavg; nproc
say memory; free -m | awk '/^Mem/ {print $7, $2}'
say disk; df -Pk / | awk 'NR==2 {print $4, $2}'
say temp; cat /sys/class/thermal/thermal_zone0/temp
say power; vcgencmd get_throttled
say model; tr -d '\0' < /proc/device-tree/model
say done; ls -a | grep -E '^\.(board|receiver|setup)-done$|^\.from-repo$'
say version; cat VERSION
say step; cat /run/flight-board-setup
say services; for s in flight-board flight-board-setup readsb flight-board-update.timer; do echo "$s $(systemctl is-active $s)"; done
say dongle; for d in /sys/bus/usb/devices/*/; do [ "$(cat $d/idVendor 2>/dev/null)" = 0bda ] && cat $d/manufacturer $d/product; done
say built; ls /usr/local/share/adsb-wiki/readsb-install/git/*.o /usr/local/share/adsb-wiki/readsb-install/git/*/*.o | wc -l
say busy; ps -eo args= | grep -E 'cc1 |^make|apt-get|dpkg|git clone|tar1090' | grep -v grep | head -3
say events; journalctl -u flight-board-setup --no-pager -o short-unix | grep -E 'setup.sh.*: (Connected|Getting|Installed version|Step [12]|Could not|Something went|Setup finished)' | tail -40
say board; curl -s -m 4 http://127.0.0.1:8090/api/board
say stats; cat /run/readsb/stats.json
say end
'''
state, lock = {"reachable": None, "seen": 0}, threading.Lock()
marks, boots = {}, []


def number(text, at=0):
    try:
        return float(text.split()[at])
    except (AttributeError, IndexError, ValueError):
        return None


def loads(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return {}


def steps(p):
    """Each step of the first setup: waiting, now, or done, with what is known about it."""
    done, board, setup = p["done"].split(), p["board_said"], "flight-board-setup active" in p["services"]
    finished = ".setup-done" in done
    built = int(number(p["built"]) or 0)
    hears = bool((p["stats"].get("last1min") or {}).get("messages"))
    past = [
        ("Start Raspberry Pi OS", True, p["model"] or "Running"),
        ("Show the board and admin page", bool(board), "Drawing on the display" if board.get("screen") else "The web page answers" if board else "Starting"),
        ("Connect to the internet", bool({"Connected", "Getting", "Step 1"} & set(marks)) or ".board-done" in done, "Connected" if "Connected" in marks or finished else "Waiting for a network cable or Wi-Fi"),
        ("Install the newest version", ".from-repo" in done, f"Version {p['version']}" if ".from-repo" in done else "Downloading"),
        ("Install the display software", ".board-done" in done, "Installed" if ".board-done" in done else "A few minutes"),
        ("Install the antenna software", ".receiver-done" in done, "Installed" if ".receiver-done" in done else f"Compiling: {built} parts built. One part alone takes about 6 minutes on a Pi 2" if "cc1" in p["busy"] else "Downloading and preparing" if not built else "Compiled. Installing the rest"),
        ("Restart once", finished and not setup and "readsb active" in p["services"], "Done" if finished and "readsb active" in p["services"] else "The display goes dark for about a minute"),
        ("Receive aircraft", hears, f"{board.get('panel', {}).get('tracking', 0)} aircraft heard now" if hears else "Starts after the restart"),
    ]
    out, open_step = [], True
    for i, (name, ok, note) in enumerate(past):
        status = "done" if ok else "now" if open_step else "waiting"
        open_step = open_step and ok
        out.append({"name": name, "status": status, "note": note if status != "waiting" else ""})
    return out


def look():
    r = subprocess.run(SSH + ["sh -s"], input=ASK, capture_output=True, text=True, timeout=25)
    if not r.stdout.rstrip().endswith("@@end"):   # half an answer, as when the Pi is just shutting down
        raise OSError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "no answer")
    p = {k: "" for k in re.findall(r"^say (\w+)", ASK, re.M)}
    p.update((a, b.strip()) for a, b in re.findall(r"@@(\w+)\n(.*?)(?=\n@@|\Z)", r.stdout, re.S))
    for line in p["events"].splitlines():
        t, _, words = line.partition(" ")
        words = words.split(": ", 1)[-1]
        key = next(k for k in ("Connected", "Getting", "Installed", "Step 1", "Step 2", "Could not", "Something", "Setup finished", words) if words.startswith(k))
        marks[key] = {"t": float(t), "words": words}
    if p["boot"] and p["boot"] not in boots:
        boots.append(p["boot"])
    p["board_said"], p["stats"] = loads(p["board"]), loads(p["stats"])
    minute, bits, b = p["stats"].get("last1min") or {}, re.search(r"0x([0-9a-f]+)", p["power"]), p["board_said"]
    bits = int(bits[1], 16) if bits else None
    return {
        "reachable": True, "seen": time.time(), "problem": None, "host": HOST, "steps": steps(p), "step": p["step"], "restarts": len(boots) - 1,
        "events": sorted(marks.values(), key=lambda m: m["t"])[-12:], "version": p["version"], "model": p["model"], "dongle": " ".join(p["dongle"].split("\n")),
        "services": dict(s.split() for s in p["services"].splitlines() if len(s.split()) == 2),
        "uptime": number(p["uptime"]), "busy": round(100 * (number(p["load"]) or 0) / (number(p["load"], -1) or 1)),
        "temp": round(number(p["temp"]) / 1000, 1) if number(p["temp"]) else None,
        "power": None if bits is None else "Weak now" if bits & 1 else "Weak earlier" if bits & 0x10000 else "Good",
        "memory": [number(p["memory"]), number(p["memory"], 1)], "disk": [number(p["disk"]), number(p["disk"], 1)],
        "rate": round(minute.get("messages", 0) / 60, 1) if minute else None, "status": b.get("status"), "tracking": (b.get("panel") or {}).get("tracking"),
        "flights": [{k: f.get(k) for k in ("flight", "airline", "type_name", "altitude", "distance")} for f in b.get("rows") or [] if f],
    }


def watch():
    while True:
        try:
            found = look()
        except (OSError, subprocess.SubprocessError) as e:
            found = {"reachable": False, "problem": "The Pi is not answering. It may be restarting." if isinstance(e, subprocess.TimeoutExpired) or "Permission" not in str(e) else "The Pi did not accept this computer's key."}
        with lock:
            state.update(found)
        time.sleep(EVERY)


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        path, _, query = self.path.partition("?")
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return self.reply(403, b"", "text/plain")
        if path == "/":
            return self.reply(200, Path(__file__).with_name("watch-pi.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/state":
            with lock:
                return self.reply(200, json.dumps({**state, "now": time.time()}).encode(), "application/json")
        if path == "/log" and query in LOGS:
            try:
                r = subprocess.run(SSH + [f"journalctl {LOGS[query]} -n 250 --no-pager -o short"], capture_output=True, text=True, timeout=20)
                return self.reply(200, re.sub(r"(--(?:lat|lon)[ =])[-0-9.]+", r"\1(hidden)", r.stdout or r.stderr or "Nothing recorded.").encode(), "text/plain; charset=utf-8")
            except subprocess.SubprocessError:
                return self.reply(200, "The Pi is not answering right now.".encode(), "text/plain; charset=utf-8")
        self.reply(404, b"", "text/plain")

    def reply(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    threading.Thread(target=watch, daemon=True).start()
    print(f"Watching {HOST}. Open http://127.0.0.1:{PORT}     Stop with Control-C.")
    ThreadingHTTPServer(("127.0.0.1", PORT), Page).serve_forever()
