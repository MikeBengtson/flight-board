"""Who is behind an aircraft ID: type, registration, build year, military or not, and a company owner.

Uses the free aircraft database that the receiver's own author publishes (kept by Mictronics). It is one
file of about 9 MB, fetched in the background and refreshed monthly, so lookups work without the internet.
"""
import csv
import gzip
import io
import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("board.airframes")
BASE = "https://raw.githubusercontent.com/wiedehopf/tar1090-db"
AIRCRAFT, TYPES = BASE + "/csv/aircraft.csv.gz", BASE + "/master/db/icao_aircraft_types2.js"
KEEP_S, RETRY_S, LIMIT = 30 * 86400, 1800, 60_000_000

# Blocks of aircraft IDs that countries set aside for their armed forces.
MILITARY = ((0xADF7C8, 0xAFFFFF), (0xC20000, 0xC3FFFF), (0x43C000, 0x43CFFF), (0x3B0000, 0x3BFFFF))
US_MILITARY = MILITARY[0]
# The names these types carry in US service. Series letters are left off, because the database does not give them.
DESIGNATIONS = {
    "BE20": "C-12 Huron", "B350": "C-12 Huron", "BE30": "C-12 Huron", "B190": "C-12J Huron", "C560": "UC-35 Citation", "GLF2": "VC-11 Gulfstream II",
    "GLF3": "C-20 Gulfstream III", "GLF4": "C-20 Gulfstream IV", "GLF5": "C-37 Gulfstream V", "LJ35": "C-21 Learjet", "B737": "C-40 Clipper",
    "B752": "C-32", "BE40": "T-1 Jayhawk", "BE9L": "T-44 Pegasus", "SW4": "C-26 Metroliner", "CN35": "HC-144 Ocean Sentry", "C27J": "C-27J Spartan",
    "PC12": "U-28 Draco", "DHC6": "UV-18 Twin Otter", "SR20": "T-53 Kadet", "D328": "C-146 Wolfhound", "GLEX": "E-11 BACN", "B06": "TH-57 Sea Ranger",
    "A119": "TH-73 Thrasher", "EC45": "UH-72 Lakota", "AS65": "MH-65 Dolphin", "A139": "MH-139 Grey Wolf", "H60": "H-60 Black Hawk", "S61": "VH-3 Sea King",
    "S92": "VH-92 Patriot", "H47": "CH-47 Chinook", "H64": "AH-64 Apache", "H53": "CH-53 Sea Stallion", "H53S": "CH-53 Super Stallion", "UH1Y": "UH-1Y Venom",
    "HAWK": "T-45 Goshawk", "TEX2": "T-6 Texan II", "T38": "T-38 Talon", "R135": "RC-135", "DC10": "KC-10 Extender", "Q4": "RQ-4 Global Hawk", "Q9": "MQ-9 Reaper",
    "C17": "C-17 Globemaster III", "C5M": "C-5M Super Galaxy", "C130": "C-130 Hercules", "C30J": "C-130J Super Hercules", "K35R": "KC-135 Stratotanker",
    "K46A": "KC-46 Pegasus", "P8": "P-8 Poseidon", "P3": "P-3 Orion", "E3TF": "E-3 Sentry", "E6": "E-6 Mercury", "E2": "E-2 Hawkeye", "C2": "C-2 Greyhound",
    "F15": "F-15 Eagle", "F16": "F-16 Fighting Falcon", "F18H": "F/A-18 Hornet", "F18S": "F/A-18 Super Hornet", "F22": "F-22 Raptor", "F35": "F-35 Lightning II",
    "F5": "F-5 Tiger II", "A10": "A-10 Thunderbolt II", "B52": "B-52 Stratofortress", "B1": "B-1 Lancer", "B2": "B-2 Spirit", "U2": "U-2 Dragon Lady", "V22": "V-22 Osprey",
}
CALLSIGNS = {"RCH": "US Air Force", "SAM": "US Air Force", "PAT": "US Army", "CNV": "US Navy", "CGX": "US Coast Guard"}
WORDS = {"NAVY": "US Navy", "ARMY": "US Army", "COAST": "US Coast Guard", "COASTG": "US Coast Guard", "GUARD": "US military", "EVAC": "US Air Force"}
AIR_FORCE = {"C17", "C5M", "K35R", "R135", "K46A", "F15", "F16", "F22", "A10", "B52", "B1", "B2", "U2", "E3TF", "T38", "DC10", "BE40", "Q4", "Q9"}
ARMY, NAVY = {"H64", "H47", "EC45"}, {"F18S", "F18H", "P8", "P3", "E6", "E2", "C2", "HAWK", "A119", "B06"}
COMPANY = re.compile(r"\b(LLC|L L C|INC|CORP|CORPORATION|CO|COMPANY|LTD|LP|LLP|UNIVERSITY|AVIATION|AIRWAYS|STATE OF|CITY OF|COUNTY|DEPARTMENT|DEPT|POLICE|SHERIFF|PATROL)\b")
POLICE = re.compile(r"\b(POLICE|SHERIFFS?|SHERIFF'S|HIGHWAY PATROL|STATE PATROL|STATE TROOPERS?|LAW ENFORCEMENT|PUBLIC SAFETY|DEPARTMENT OF JUSTICE|"
                    r"DEPT OF JUSTICE|CUSTOMS (AND|&) BORDER|HOMELAND SECURITY|BORDER PATROL)\b")
TOWN = re.compile(r"\b(CITY|COUNTY|TOWN|STATE) OF\b|\bCOUNTY\b")   # owns police aircraft whose tail numbers end in PD, SO or SP
AIRLINE_OWNER = re.compile(r"\bAIR ?LINES?\b|\bAIRWAYS\b|\bALLEGIANT\b|\bFEDERAL EXPRESS\b|\bUNITED PARCEL\b|\bJETBLUE\b")
AIRLINER = re.compile(r"A(19N|2[01]N|30|31|32|33|34|35|38)|B(7[0-8]|3[789]M|CS|46)|CRJ|E(1[3479]|7[05]|[29]9)|AT[47]|DH8|MD[189]|DC[189]|SF34|SU95")
COMMERCIAL, PRIVATE, ARMED, POLICED = "commercial", "private", "military", "police"
SMALL = {"OF", "AND", "THE", "FOR"}


def military(hexid):
    try:
        n = int(hexid, 16)
    except ValueError:
        return False
    return any(a <= n <= b for a, b in MILITARY)


def operator(p):
    """The service flying a military aircraft, as far as its callsign, serial number or type tells."""
    try:
        american = US_MILITARY[0] <= int(p["hex"], 16) <= US_MILITARY[1]
    except ValueError:
        american = False
    if not american:
        return "Military"
    cs, serial, kind = p["callsign"] or "", p["registration"] or "", p["type"]
    if cs[:3] in CALLSIGNS and cs[3:4].isdigit():
        return CALLSIGNS[cs[:3]]
    word = re.match(r"[A-Z]*", cs)[0]
    if word in WORDS:
        return WORDS[word]
    if re.fullmatch(r"\d{4}", serial):
        return "US Coast Guard"
    if kind in NAVY or re.fullmatch(r"\d{6}", serial):
        return "US Navy"
    return "US Air Force" if kind in AIR_FORCE else "US Army" if kind in ARMY else "US military"


def company(name, asked_for_privacy):
    """A company owner's name, tidied. Private people are never named, nor anyone who asked trackers for privacy."""
    if not name or asked_for_privacy or not COMPANY.search(name.upper()) or "TRUST" in name.upper():
        return None
    out = [w.lower() if i and w in SMALL else w if (len(w) <= 3 and w not in ("AIR", "INC", "CO", "JET")) or not w.isalpha() else w.capitalize() for i, w in enumerate(name.upper().split(",")[0].split())]
    tidy = " ".join(out)[:60]
    return re.sub(r" (Inc|Co|LLC|Corp)$", "", tidy) if AIRLINE_OWNER.search(tidy.upper()) else tidy   # "Delta Air Lines", as its flights are named


def unnamed(p):
    """The kind of flight when no airline flight number has been heard. None if it is too soon to say."""
    if not AIRLINER.match(p["type"] or ""):
        return PRIVATE
    if AIRLINE_OWNER.search((p.get("owner") or "").upper()):
        return COMMERCIAL
    return PRIVATE if p["callsign"] else None   # an airliner that has not sent its flight number yet


def police(owner, registration):
    owner = (owner or "").upper()
    return bool(POLICE.search(owner) or TOWN.search(owner) and re.search(r"\d(PD|SO|SP)$", registration or ""))


def possible(built, p):
    """False if this aircraft is doing what its listed type cannot, so the listing must be wrong.

    built is the ICAO code for wings, engine count and engine kind: L1P is a landplane with one piston engine."""
    if not built:
        return True
    high, fast = p.get("altitude") or 0, p.get("speed") or 0
    if p.get("ground"):
        return True
    if built[0] in "HG" and (high > 25000 or fast > 260):
        return False
    if built[-1] == "P" and (high > 31000 or fast > 420):
        return False
    return not (built[-1] == "P" and p.get("category") in ("A4", "A5"))


class Airframes:
    def __init__(self, path, online=True):
        self.path, self.lock, self.db = Path(path), threading.Lock(), None
        self.fresh = False   # set when a new database arrives, so the logbook can correct itself
        self._open()
        if online:
            threading.Thread(target=self._keep_current, daemon=True).start()

    def _open(self):
        if not self.path.exists():
            return
        try:
            db = sqlite3.connect(self.path, check_same_thread=False)
            db.execute("SELECT hex FROM aircraft LIMIT 1").fetchone()
        except sqlite3.Error:
            return
        with self.lock:
            old, self.db = self.db, db
        if old:
            old.close()
        self.fresh = True

    def _keep_current(self):
        while True:
            age = time.time() - self.path.stat().st_mtime if self.db and self.path.exists() else None
            if age is None or age > KEEP_S:
                try:
                    self.load(self._fetch(AIRCRAFT), self._fetch(TYPES))
                    log.info("aircraft database is up to date")
                except Exception as e:
                    log.warning("aircraft database: %s", e)
                    time.sleep(RETRY_S)
                    continue
            time.sleep(3600)

    @staticmethod
    def _fetch(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "home-flight-board"}), timeout=60) as r:
            data = r.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("the file is far larger than expected")
        return data

    def load(self, aircraft, types):
        """Builds a new database beside the old one, then swaps, so a failure keeps what we had."""
        kinds = json.loads(gzip.decompress(types) if types[:2] == b"\x1f\x8b" else types)
        temp = self.path.with_suffix(".new")
        temp.unlink(missing_ok=True)
        db = sqlite3.connect(temp)
        try:
            db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE types (type TEXT PRIMARY KEY, name TEXT, built TEXT) WITHOUT ROWID;"
                             "CREATE TABLE aircraft (hex TEXT PRIMARY KEY, registration TEXT, type TEXT, flags TEXT, model TEXT, year TEXT, owner TEXT) WITHOUT ROWID;")
            db.executemany("INSERT OR REPLACE INTO types VALUES (?,?,?)", ((k, v[0], v[1]) for k, v in kinds.items()))
            with gzip.open(io.BytesIO(aircraft), "rt", encoding="utf-8", errors="replace", newline="") as f:
                rows = (r[:7] for r in csv.reader(f, delimiter=";", quoting=csv.QUOTE_NONE) if len(r) >= 7)
                db.executemany("INSERT OR REPLACE INTO aircraft VALUES (?,?,?,?,?,?,?)", rows)
            if db.execute("SELECT COUNT(*) FROM aircraft").fetchone()[0] < 1000 and len(aircraft) > 1_000_000:
                raise ValueError("the file could not be read")
            db.commit()
        finally:
            db.close()
        os.replace(temp, self.path)
        self._open()

    def get(self, hexid):
        with self.lock:
            r = self.db and self.db.execute("SELECT registration, type, flags, model, year, owner FROM aircraft WHERE hex=?", (hexid,)).fetchone()
        if not r:
            return None
        flags = (r[2] or "").ljust(4, "0")
        year = int(r[4]) if (r[4] or "").isdigit() and 1900 < int(r[4]) < 2100 else None
        return {"registration": r[0] or None, "type": r[1] or None, "military": flags[0] == "1", "model": r[3] or None, "year": year,
                "owner": company(r[5], "1" in flags[2:4]), "police": "1" not in flags[2:4] and police(r[5], r[0])}

    def best(self, listed, p):
        """The type to believe, from another source's answer and this database. The other source is often more exact
        about the version, but keeps old owners of a registration, so a different kind of airplane is not believed."""
        mine = self.get(p["hex"]) or {}
        a, b = (listed if self.believable(listed, p) else None), (mine.get("type") if self.believable(mine.get("type"), p) else None)
        if a and b and self.kind(a)[1] != self.kind(b)[1]:
            return b
        return a or b

    def believable(self, code, p):
        return bool(code) and possible(self.kind(code)[1], p)

    def kind(self, code):
        """(maker and model, build code) for an ICAO type such as E55P."""
        with self.lock:
            r = self.db and code and self.db.execute("SELECT name, built FROM types WHERE type=?", (code,)).fetchone()
        return r or (None, None)
