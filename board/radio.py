"""What the receiver and the Pi are doing, for the admin page. Reads files only; changes nothing."""
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import time
from collections import deque
from pathlib import Path

from . import feeds
from .geo import NM_PER_MI, bearing, distance_nm

EVERY_S, KEEP_S = 10, 3600
SECTORS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
SETUP_DONE, SETUP_STEP = Path("/opt/flight-board/.setup-done"), Path("/run/flight-board-setup")


def read_json(path):
    try:
        found = json.loads(Path(path).read_text())
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def read_text(path):
    try:
        return Path(path).read_text(errors="replace").strip("\0\n ")
    except OSError:
        return None


def number(value, digits=1):
    return round(value, digits) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def part(data, *names):
    for name in names:
        data = data.get(name) if isinstance(data, dict) else None
    return data


def period(stats, name):
    """One of readsb's statistics periods in plain terms. Anything it does not report is None."""
    p = stats.get(name) or {}
    local = p.get("local") or {}
    accepted = local.get("accepted")
    good = sum(accepted) if isinstance(accepted, list) else None
    seconds = (p.get("end") or 0) - (p.get("start") or 0)
    messages = p.get("messages")
    demod = [part(p, "cpu", k) for k in ("demod", "reader", "background")]
    tried = local.get("modes")
    share = lambda n, of: round(100 * n / of, 1) if n is not None and of else None
    return {
        "seconds": number(seconds, 0),
        "messages_per_second": number(messages / seconds) if messages is not None and seconds > 0 else None,
        "signal_db": number(local.get("signal")), "noise_db": number(local.get("noise")),
        "peak_db": number(local.get("peak_signal")),
        "strong_percent": share(local.get("strong_signals"), good),
        "repaired_percent": share(sum(accepted[1:]), good) if good else None,
        "bad_percent": share(local.get("bad"), tried), "unknown": local.get("unknown_icao"),
        "dropped": next((local[k] for k in ("samples_dropped", "blocks_dropped") if k in local), None),
        "lost": local.get("samples_lost"),
        "cpu_percent": round(sum(x or 0 for x in demod) / seconds / 10, 1) if any(demod) and seconds > 0 else None,
        "positions": part(p, "cpr", "global_ok"), "positions_rejected": part(p, "cpr", "global_bad"),
        "tracks": part(p, "tracks", "all"), "single_message_tracks": part(p, "tracks", "single_message"),
    }


def librtlsdr():
    """The library that drives the dongle, the same one readsb uses. It knows every supported model."""
    for name in ("librtlsdr.so.0", "librtlsdr.so.2", "/opt/homebrew/lib/librtlsdr.dylib", "/usr/local/lib/librtlsdr.dylib"):
        try:
            library = ctypes.CDLL(name)
            library.rtlsdr_get_device_name.restype = ctypes.c_char_p
            return library
        except (OSError, AttributeError):
            pass
    return None


def dongle(root="/sys/bus/usb/devices", library=None):
    """The first supported dongle, or None. Only looks at what is plugged in, so it never disturbs the radio."""
    library = library or librtlsdr()
    known = None
    if library:
        if not library.rtlsdr_get_device_count():
            return None
        known = (library.rtlsdr_get_device_name(0) or b"").decode(errors="replace")
        if known and not known.startswith("Generic"):
            return known
    for vendor in Path(root).glob("*/idVendor"):   # the common ones carry a better name themselves, such as Blog V4
        if read_text(vendor) == "0bda" and read_text(vendor.with_name("idProduct")) in ("2832", "2838"):
            maker, name = (read_text(vendor.with_name(n)) for n in ("manufacturer", "product"))
            return " ".join(x for x in (maker, name) if x) or known or "RTL-SDR"
    return known


def gain(path="/etc/default/readsb"):
    found = re.search(r"^[^#\n]*--gain[ =]([^\s\"]+)", read_text(path) or "", re.M)
    if not found:
        return None
    value = found[1]
    return "Automatic" if value.startswith("auto") else "Highest (tuner's own control)" if value == "-10" else f"{value} dB"


def service(name):
    try:
        return subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True, timeout=4).stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def power():
    """The Pi's own record of a weak supply or overheating: (now, since start)."""
    raw = read_text("/sys/devices/platform/soc/soc:firmware/get_throttled")
    try:
        bits = int(raw, 16)
    except (TypeError, ValueError):
        return None
    words = ((0, "Weak power supply"), (1, "Slowed down"), (2, "Slowed down"), (3, "Too hot"))
    pick = lambda shift: sorted({w for b, w in words if bits >> (b + shift) & 1})
    return {"now": pick(0), "since_start": pick(16)}


def sign_in(passwd="/etc/passwd", port=22):
    """The account for signing in over SSH: the first one a person made. None if there is none, or SSH is off."""
    try:
        socket.create_connection(("127.0.0.1", port), 1).close()
    except OSError:
        return None
    for line in (read_text(passwd) or "").splitlines():
        part = line.split(":")
        if len(part) == 7 and part[2].isdigit() and 1000 <= int(part[2]) < 60000 and re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", part[0]) \
                and not part[6].endswith(("nologin", "false")):
            return part[0]
    return None


def system():
    memory = dict(re.findall(r"^(\w+):\s+(\d+)", read_text("/proc/meminfo") or "", re.M))
    heat, up = read_text("/sys/class/thermal/thermal_zone0/temp"), read_text("/proc/uptime")
    disk = shutil.disk_usage("/")
    return {
        "model": read_text("/proc/device-tree/model"),
        "temperature_c": round(int(heat) / 1000) if heat and heat.isdigit() else None,
        "power": power(), "uptime_s": int(float(up.split()[0])) if up else None,
        "load": [round(x, 2) for x in os.getloadavg()], "cores": os.cpu_count(),
        "memory_free_mb": int(memory["MemAvailable"]) // 1024 if "MemAvailable" in memory else None,
        "memory_mb": int(memory["MemTotal"]) // 1024 if "MemTotal" in memory else None,
        "disk_free_gb": round(disk.free / 1e9, 1),
        "setup": None if SETUP_DONE.exists() else read_text(SETUP_STEP),
        "time": time.strftime("%-I:%M:%S %p, %a %b %-d"),
    }


class Radio:
    def __init__(self, cfg):
        self.cfg = cfg
        self.where = lambda: self.cfg["data"]["receiver"]   # a file, or a web address of a receiver at home
        self.services = (0, {})
        self.start()

    def start(self):
        """Forgets what was measured. Another receiver has another antenna."""
        self.began, self.next = time.time(), 0
        self.history = deque(maxlen=KEEP_S // EVERY_S)
        self.last = None                    # (time, message counter)
        self.reach = {}                     # sector -> farthest miles since then

    def read(self, name):
        """One of the receiver's files: aircraft.json, stats.json or receiver.json. Empty if it can't be had."""
        try:
            where = self.where()
            if not where.startswith("http"):
                return read_json(Path(where).with_name(name))
            when, last = feeds.LAST.get(where, (0, None))
            if name == "aircraft.json" and time.time() - when < 5:   # the board has just asked for it
                return last
            found = feeds.get_json(where.rsplit("/", 1)[0] + "/" + name, 3)
            return found if isinstance(found, dict) else {}
        except Exception:
            return {}

    def planes(self, data, now):
        loc, out = self.cfg["location"], []
        for a in data.get("aircraft") or []:
            if not isinstance(a, dict):
                continue
            p = {"name": (a.get("flight") or "").strip() or a.get("r") or a.get("hex"), "hex": a.get("hex"),
                 "signal_db": number(a.get("rssi")), "messages": a.get("messages"), "seen_s": number(a.get("seen")),
                 "altitude": a.get("alt_baro"), "miles": None, "sector": None}
            if None not in (loc["lat"], loc["lon"], a.get("lat"), a.get("lon")):
                here = (loc["lat"], loc["lon"], a["lat"], a["lon"])
                p["miles"] = round(distance_nm(*here) / NM_PER_MI, 1)
                p["sector"] = SECTORS[round(bearing(*here) / 45) % 8]
            out.append(p)
        return out

    def sample(self, now=None):
        """Called about once a second; does its work every ten seconds."""
        now = now or time.time()
        if now < self.next:
            return
        self.next = now + EVERY_S
        data = self.read("aircraft.json")
        if not data or now - (number(data.get("now")) or 0) > 30:
            self.last = None
            self.history.append({"t": int(now), "rate": None, "aircraft": None})
            return
        rate, total = None, data.get("messages")
        if self.last and isinstance(total, (int, float)) and total >= self.last[1] and data["now"] > self.last[0]:
            rate = round((total - self.last[1]) / (data["now"] - self.last[0]), 1)
        self.last = (data["now"], total) if isinstance(total, (int, float)) else None
        planes = self.planes(data, now)
        self.history.append({"t": int(now), "rate": rate, "aircraft": len(planes)})
        for p in planes:
            if p["miles"] is not None and (p["seen_s"] or 0) < 60:
                self.reach[p["sector"]] = max(self.reach.get(p["sector"], 0), p["miles"])

    def report(self):
        now, feeder = time.time(), self.cfg["data"].get("feeder") or None
        data = self.read("aircraft.json")
        stats = self.read("stats.json") if data else {}
        planes = self.planes(data, now)
        stamp = number(data.get("now"))
        if now - self.services[0] > 5:
            self.services = (now, {n: service(n) for n in ("readsb", "flight-board-setup")})
        age = None if stamp is None else round(max(0, now - stamp), 1)
        live = age is not None and age < 30
        levels = [p["signal_db"] for p in planes if p["signal_db"] is not None]
        bands = [(-3, 0), (-9, -3), (-15, -9), (-21, -15), (-27, -21), (-99, -27)]
        report = {
            "feeder": feeder, "dongle": None if feeder else dongle(), "decoder": None if feeder else self.services[1].get("readsb"),
            "version": self.read("receiver.json").get("version") if data else None,
            "gain": None if feeder else gain(), "gain_db": number(stats.get("gain_db")), "frequency_error_ppm": number(stats.get("estimated_ppm")),
            "frequency_mhz": 1090, "data_age_s": age, "live": live,
            "rate_now": next((h["rate"] for h in reversed(self.history) if h["rate"] is not None), None) if live else None,
            "aircraft": len(planes) if live else 0, "with_position": sum(p["miles"] is not None for p in planes) if live else 0,
            "farthest_now": max((p["miles"] for p in planes if p["miles"] is not None), default=None) if live else None,
            "farthest": max(self.reach.values(), default=None), "since_s": int(now - self.began),
            "reach": [{"sector": s, "miles": self.reach.get(s)} for s in SECTORS],
            "levels": [{"from": a, "to": b, "count": sum(a <= x < b or (b == 0 and x >= 0) for x in levels)} for a, b in bands],
            "periods": {n: period(stats, k) for n, k in (("1 min", "last1min"), ("5 min", "last5min"), ("15 min", "last15min"), ("Total", "total"))},
            "history": list(self.history),
            "planes": sorted(planes, key=lambda p: (p["signal_db"] is None, -(p["signal_db"] or 0)))[:60] if live else [],
        }
        report["advice"] = advice(report, power(), setting_up=self.services[1].get("flight-board-setup") in ("active", "activating"))
        return report


def advice(r, supply, setting_up=False):
    """Plain next steps, most important first. An empty list means all is well."""
    out, five = [], r["periods"]["5 min"]
    if supply and supply["now"]:
        out.append("The power supply is too weak or the Pi is too hot. Use a 5 V, 2 A or stronger supply.")
    if not r["live"]:
        if r.get("feeder"):
            return out + ["The receiver software on this Pi has stopped sending data. Restart the Pi." if r["feeder"] == "here" else
                          f"The receiver at {r['feeder']} is not answering. Check that it is on. If its address has changed, choose it again under Settings."]
        if setting_up:
            return out + ["The antenna software is still installing. This can take up to an hour on a Pi 2."]
        if not r["dongle"]:
            return out + ["No receiver dongle is found. Unplug it, plug it back in, and wait a minute."]
        if not r["decoder"] or r["decoder"] == "inactive" and not Path("/etc/default/readsb").exists():
            return out + ["The antenna software is not installed on this Pi. Sign in and run /opt/flight-board/install-receiver.sh, or choose another receiver under Settings."]
        return out + ["The receiver software has stopped sending data. Restart the Pi."]
    if not r["dongle"] and not r.get("feeder"):
        out.append("No receiver dongle is found on USB.")
    if not r["aircraft"]:
        out.append("No aircraft are heard. Check that the antenna is screwed on, and move it near a window.")
    if (five["strong_percent"] or 0) > 5:
        out.append("Too many signals arrive at full strength. The gain is too high, which can hide weaker aircraft.")
    if (five["dropped"] or 0) > 0 or (five["lost"] or 0) > 0:
        out.append("Some radio data was lost in the last 5 minutes. The Pi may be too busy, or the USB connection is loose.")
    return out
