"""Finds and reads a receiver that somebody already has: one that runs on this Pi, or on another device at home.

readsb, tar1090, PiAware, ADSB.im and Ultrafeeder all publish the same files. Only home addresses are ever asked.
  python3 -m board.receivers            lists what answers at home
  python3 -m board.receivers ADDRESS    checks one address
"""
import ipaddress
import json
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .feeds import get_json

OWN = "/run/readsb/aircraft.json"      # the radio that this board's own setup installs
FILES = OWN, "/run/dump1090-fa/aircraft.json", "/run/dump1090-mutability/aircraft.json", "/run/adsb-feeder-ultrafeeder/readsb/aircraft.json"
PATHS = "/tar1090/data/", "/data/", "/skyaware/data/", "/dump1090-fa/data/", "/dump1090/data/"
PORTS = 80, 8080
HOME = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "100.64.0.0/10")]
FRESH_S, RETRY_S = 30, 20
ADDRESS = re.compile(r"(?:http://)?([a-z0-9](?:[a-z0-9.-]{0,98}[a-z0-9])?)(?::(\d{1,5}))?(/[\w./-]{0,120})?", re.I)


def tidy(value):
    """(address, problem). Blank is the board's own radio, "here" a receiver that already runs on this Pi."""
    value = value.strip()
    if value.lower() in ("", "here"):
        return value.lower(), None
    found = ADDRESS.fullmatch(value)
    if not found or found[2] and not 0 < int(found[2]) < 65536 or ".." in value:
        return None, "That is not an address on your network. Use one such as 192.168.1.50 or piaware.local."
    return value[7:] if value.lower().startswith("http://") else value, None


def at_home(host):
    """The number of a device at home, or None. Nothing outside the home network is asked."""
    try:
        for *_, (number, *_) in socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM):
            if any(ipaddress.ip_address(number) in n for n in HOME):
                return number
    except (OSError, UnicodeError):
        pass
    return None


def good(data):
    return isinstance(data, dict) and isinstance(data.get("aircraft"), list) and isinstance(data.get("now"), (int, float))


def places(address):
    """The web folders to try for an address, most likely first."""
    host, port, path = ADDRESS.fullmatch(address).groups()
    number = at_home(host)
    if not number:
        return []
    folder = path and re.sub(r"[^/]*\.\w+$", "", path).rstrip("/") + "/"
    paths = [folder, folder + "data/", *(p for p in PATHS if p != folder)] if folder and folder != "/" else PATHS
    return [f"http://{number}:{p}{q}" for p in ([port] if port else PORTS) for q in paths]


def find(address, get=None):
    """The aircraft.json of a receiver, or None: a file on this Pi, or a web address."""
    get = get or get_json
    if address == "here":
        for file in FILES:
            try:
                if good(json.loads(Path(file).read_text())):
                    return file
            except (OSError, ValueError):
                pass
        address = "127.0.0.1"
    dead = set()
    for folder in places(address):
        door = folder.split("/")[2]
        if door in dead:
            continue
        try:
            if good(get(folder + "aircraft.json", 3)):
                return folder + "aircraft.json"
        except Exception as e:   # not here; a door that is shut is not knocked on again
            if isinstance(e, OSError) and not hasattr(e, "code") and type(e).__name__ != "NotFound":
                dead.add(door)
    return None


class Finder:
    """Remembers where a receiver was found, and looks again when it stops answering, for its number may have changed."""

    def __init__(self):
        self.known, self.tried = {}, {}

    def __call__(self, address):
        if address not in self.known:
            if time.time() - self.tried.get(address, 0) < RETRY_S:
                raise RuntimeError(f"no receiver answers at {address}")
            self.tried[address] = time.time()
            found = find(address)
            if not found:
                raise RuntimeError(f"no receiver answers at {address}")
            self.known[address] = found
        return self.known[address]

    def lost(self, address):
        self.known.pop(address, None)


def describe(address, get=None):
    """What a receiver hears now, for people to recognize it, or None if nothing answers."""
    get = get or get_json
    where = find(address, get)
    if not where:
        return None
    read = (lambda name: get(where.rsplit("/", 1)[0] + "/" + name, 3)) if where.startswith("http") else (lambda name: json.loads(Path(where).with_name(name).read_text()))
    try:
        data = read("aircraft.json")
    except Exception:
        return None
    try:
        about = read("receiver.json")
    except Exception:
        about = {}
    about = about if isinstance(about, dict) else {}
    lat, lon = (about.get(k) if isinstance(about.get(k), (int, float)) and not isinstance(about.get(k), bool) else None for k in ("lat", "lon"))
    placed = lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0)
    return {"address": address, "aircraft": len(data["aircraft"]), "fresh": abs(time.time() - data["now"]) < FRESH_S,
            "software": str(about.get("version") or "")[:40], "latitude": round(lat, 4) if placed else None, "longitude": round(lon, 4) if placed else None}


def is_open(number, port):
    try:
        socket.create_connection((number, port), .5).close()
        return True
    except OSError:
        return False


def name_of(number):
    try:
        return socket.gethostbyaddr(number)[0].split(".")[0][:40]
    except OSError:
        return None


def search(own_number):
    """Every receiver that answers on this Pi or on the same home network. Takes a few seconds; only run when somebody asks."""
    here = describe("here")
    found = [{**here, "name": "This Pi"}] if here else []
    if own_number and any(ipaddress.ip_address(own_number) in n for n in HOME):
        near = [str(n) for n in ipaddress.ip_network(own_number + "/24", strict=False).hosts() if str(n) != own_number]
        with ThreadPoolExecutor(48) as many:
            doors = [(n, p) for p in PORTS for n in near]
            open_ones = [f"{n}:{p}" for (n, p), yes in zip(doors, many.map(lambda d: is_open(*d), doors)) if yes]
            seen = set()
            for one in many.map(describe, open_ones):
                number = one and one["address"].split(":")[0]
                if one and number not in seen:   # the same receiver often answers at two doors
                    seen.add(number)
                    name, door = name_of(number), one["address"][len(number):].removesuffix(":80")
                    known = name and at_home(name + ".local") == number   # a name stays when the number changes
                    found.append({**one, "address": (name + ".local" if known else number) + door, "name": name})
    return found


if __name__ == "__main__":
    if len(sys.argv) > 1:
        address, problem = tidy(sys.argv[1])
        one = None if problem else describe(address)
        found = [one] if one else []
    else:
        from .admin import address as own
        found = search(own()[1])
    for one in found:
        print(one["address"], one["aircraft"], one.get("name") or "", sep="\t")
    sys.exit(not found)
