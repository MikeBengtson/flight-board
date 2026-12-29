"""A lasting record of every aircraft the receiver has identified, and of each visit it made.

A visit is one spell of being heard; it ends after 30 quiet minutes. An aircraft is "new" for the
whole of its first visit. Everything stays in one small file on the Pi.

A visit is called an "intercept" on screen. Types are grouped from the aircraft, so nothing is stored twice.
"""
import json
import sqlite3
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from .flyover import flown

GAP_S, SAVE_S, SETTLE, DAY_S = 1800, 15, 3, 86400
SORTS = {"recent": "last_seen DESC", "new": "first_seen DESC", "visits": "visits DESC, last_seen DESC",
         "closest": "closest IS NULL, closest", "farthest": "farthest DESC", "name": "name"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS aircraft (hex TEXT PRIMARY KEY, registration TEXT, type TEXT, type_name TEXT, picture TEXT,
  shape TEXT, airline TEXT, flight TEXT, first_seen REAL, last_seen REAL, visits INTEGER, closest REAL, farthest REAL, lowest INTEGER, best_signal REAL);
CREATE TABLE IF NOT EXISTS visits (id INTEGER PRIMARY KEY, hex TEXT, flight TEXT, origin TEXT, destination TEXT,
  start REAL, end REAL, closest REAL, farthest REAL, lowest INTEGER);
CREATE INDEX IF NOT EXISTS visits_hex ON visits (hex, start);
CREATE INDEX IF NOT EXISTS visits_end ON visits (end);
CREATE INDEX IF NOT EXISTS aircraft_last ON aircraft (last_seen);
"""
FIRST_FLIGHTS = json.loads((Path(__file__).parent / "first_flights.json").read_text())   # type -> date it first flew
COUNTRIES = json.loads((Path(__file__).parent / "countries.json").read_text())           # two-letter code -> name
# Where each country is. Turkey and Russia count as Europe, where their large airports are.
CONTINENTS = {
    "North America": "ag ai aw bb bl bm bq bs bz ca cr cu cw dm do gd gl gp gt hn ht jm kn ky lc mf mq ms mx ni pa pm pr sv sx tc tt us vc vg vi",
    "South America": "ar bo br cl co ec fk gf gs gy pe py sr uy ve",
    "Europe": "ad al at ax ba be bg by ch cy cz de dk ee es fi fo fr gb gg gi gr hr hu ie im is it je li lt lu lv mc md me mk mt nl no pl pt ro rs ru se si sj sk sm tr ua va xk",
    "Asia": "ae af am az bd bh bn bt cc cn cx ge hk id il in io iq ir jo jp kg kh kp kr kw kz la lb lk mm mn mo mv my np om ph pk ps qa sa sg sy th tj tl tm tw uz vn ye",
    "Africa": "ao bf bi bj bw cd cf cg ci cm cv dj dz eg eh er et ga gh gm gn gq gw ke km lr ls ly ma mg ml mr mu mw mz na ne ng re rw sc sd sh sl sn so ss st sz td tf tg tn tz ug yt za zm zw",
    "Oceania": "as au ck fj fm gu hm ki mh mp nc nf nr nu nz pf pg pn pw sb tk to tv um vu wf ws"}
CONTINENT = {code: name for name, codes in CONTINENTS.items() for code in codes.split()}
KEYS = ("registration", "type", "type_name", "picture", "shape", "airline", "flight", "kind", "year")
KINDS = ("commercial", "private", "military", "police")


def lesser(a, b):
    return b if a is None else a if b is None else min(a, b)


class Logbook:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;" + SCHEMA)
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(aircraft)")}
        for name, sort in (("kind", "TEXT"), ("year", "INTEGER")):   # added after the first logbooks were made
            if name not in have:
                self.db.execute(f"ALTER TABLE aircraft ADD COLUMN {name} {sort}")
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(visits)")}
        for name in ("origin_country", "destination_country", "origin_code", "destination_code"):
            if name not in have:
                self.db.execute(f"ALTER TABLE visits ADD COLUMN {name} TEXT")
        if "wait" not in have:
            self.db.execute("ALTER TABLE visits ADD COLUMN wait INTEGER")   # about how many seconds after takeoff it was first heard
        self.db.execute("CREATE INDEX IF NOT EXISTS visits_origin ON visits (origin_code, start)")
        self.db.create_function("country_name", 1, lambda code: COUNTRIES.get(code, str(code).upper()))
        self.lock = threading.Lock()
        self.live = {}      # hex -> the visit going on now
        self.saved = 0
        self.settled = False   # True once there is a day of history

    def see(self, planes, now=None):
        """Notes the aircraft heard this second. They need the names that lookup and pictures add."""
        now = now or time.time()
        with self.lock:
            for p in planes:
                v = self.live.get(p["hex"])
                if v and now - v["end"] > GAP_S:
                    self._save([v])
                    v = None
                if not v:
                    v = self.live[p["hex"]] = self._begin(p["hex"], now)
                v["end"], v["count"] = now, v["count"] + 1
                v["closest"] = lesser(v["closest"], p.get("distance"))
                if p.get("distance") is not None:
                    v["farthest"] = max(v["farthest"] or 0, p["distance"])
                if not p.get("ground"):
                    v["lowest"] = lesser(v["lowest"], p.get("altitude"))
                if p.get("signal") is not None:
                    v["signal"] = max(v["signal"] if v["signal"] is not None else -99, p["signal"])
                v.update({k: p[k] for k in KEYS if p.get(k)})
                if p.get("route"):
                    for k in ("origin", "destination"):
                        v[k], v[k + "_country"] = p["route"][k]["city"], p["route"][k].get("country")
                        v[k + "_code"] = p["route"][k].get("code")
                if v["spot"] is None and p.get("lat") is not None:
                    v["spot"] = p["lat"], p["lon"], p.get("altitude"), p.get("rate")
                if v["spot"] and p.get("route"):   # only the first position tells how long after takeoff it can be heard here
                    v["wait"], v["spot"] = flown(v["spot"], p["route"]["origin"]), False
                v["dirty"] = True
            if now - self.saved >= SAVE_S:
                self.saved = now
                self._save([v for v in self.live.values() if v["dirty"]])
                self.live = {h: v for h, v in self.live.items() if now - v["end"] <= GAP_S}

    def flush(self, every=2):
        """Brings the file up to date while somebody is reading it. Otherwise saves are spread out, to spare the SD card."""
        with self.lock:
            if time.time() - self.saved >= every:
                self.saved = time.time()
                self._save([v for v in self.live.values() if v["dirty"]])

    def _begin(self, hexid, now):
        """Picks up a visit that a restart interrupted, or starts another."""
        old = self.db.execute("SELECT * FROM visits WHERE hex=? ORDER BY start DESC LIMIT 1", (hexid,)).fetchone()
        blank = {"hex": hexid, "id": None, "start": now, "end": now, "count": 0, "closest": None, "farthest": None, "lowest": None, "signal": None,
                 "origin": None, "destination": None, "origin_country": None, "destination_country": None, "origin_code": None, "destination_code": None, "wait": None, "spot": None, "dirty": True, "first": old is None, **dict.fromkeys(KEYS)}
        if old and now - old["end"] <= GAP_S:
            only = self.db.execute("SELECT COUNT(*) FROM visits WHERE hex=?", (hexid,)).fetchone()[0] == 1
            blank.update({k: old[k] for k in ("id", "start", "end", "closest", "farthest", "lowest", "flight", "origin", "destination", "origin_country", "destination_country", "origin_code", "destination_code", "wait")},
                         count=SETTLE, first=only, spot=False)
        return blank

    @staticmethod
    def sure(v):
        """A visit that counts: heard a few times, and identified."""
        return v["count"] >= SETTLE and bool(v["flight"] or v["registration"] or v["type"])

    def _save(self, visits):
        """A single stray message can carry a wrong ID, so an aircraft counts once heard a few times and identified."""
        with self.db:
            for v in visits:
                v["dirty"] = False
                if not self.sure(v):
                    continue
                fresh = v["id"] is None
                row = [v[k] for k in ("hex", "flight", "origin", "destination", "start", "end", "closest", "farthest", "lowest", "origin_country", "destination_country", "origin_code", "destination_code", "wait")]
                if fresh:
                    v["id"] = self.db.execute("INSERT INTO visits (hex, flight, origin, destination, start, end, closest, farthest, lowest, "
                                              "origin_country, destination_country, origin_code, destination_code, wait) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row).lastrowid
                else:
                    self.db.execute("UPDATE visits SET hex=?, flight=?, origin=?, destination=?, start=?, end=?, closest=?, farthest=?, lowest=?, "
                                    "origin_country=?, destination_country=?, origin_code=?, destination_code=?, wait=COALESCE(?, wait) "
                                    "WHERE id=?", row + [v["id"]])
                self.db.execute(
                    "INSERT INTO aircraft (hex, registration, type, type_name, picture, shape, airline, flight, kind, year, first_seen, last_seen, "
                    "visits, closest, farthest, lowest, best_signal) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?) ON CONFLICT(hex) DO UPDATE SET "
                    + ", ".join(f"{k}=COALESCE(excluded.{k}, {k})" for k in KEYS) + ", last_seen=excluded.last_seen, visits=visits+?, "
                    "closest=MIN(COALESCE(closest, excluded.closest), COALESCE(excluded.closest, closest)), "
                    "farthest=MAX(COALESCE(farthest, 0), COALESCE(excluded.farthest, 0)), "
                    "lowest=MIN(COALESCE(lowest, excluded.lowest), COALESCE(excluded.lowest, lowest)), "
                    "best_signal=MAX(COALESCE(best_signal, -99), COALESCE(excluded.best_signal, -99))",
                    [v["hex"], *(v[k] for k in KEYS), v["start"], v["end"], v["closest"], v["farthest"], v["lowest"], v["signal"], int(fresh)])

    def correct(self, name):
        """Goes over the logged types again when a better aircraft database arrives. name(hex, type) gives the changes, or None."""
        with self.lock, self.db:
            for r in self.db.execute("SELECT hex, type FROM aircraft").fetchall():
                new = name(r["hex"], r["type"])
                if new:
                    self.db.execute("UPDATE aircraft SET " + ", ".join(f"{k}=?" for k in new) + " WHERE hex=?", [*new.values(), r["hex"]])
                    self.live.get(r["hex"], {}).update(new)

    def is_new(self, hexid):
        """True on an aircraft's first visit, once there is a day of history. Before that everything would be new."""
        v = self.live.get(hexid)
        if not self.settled:
            first = self.db.execute("SELECT MIN(first_seen) FROM aircraft").fetchone()[0]
            self.settled = first is not None and v is not None and v["end"] - first >= DAY_S
        return bool(self.settled and v and v["first"])

    def is_new_type(self, hexid):
        """True while this aircraft is on the visit that brought its type into the logbook. This is the New pill on the live board:
        near a big airport most single aircraft are heard for the first time, so marking those would mark nearly everything."""
        v = self.live.get(hexid)
        if not v or not v["type"] or not self.is_new(hexid):
            return False
        if v.get("judged") != v["type"]:   # asked every second, so the answer is kept
            first = self.db.execute("SELECT MIN(first_seen) FROM aircraft WHERE type=?", (v["type"],)).fetchone()[0]
            v["judged"], v["new_type"] = v["type"], first is None or first >= v["start"]
        return v["new_type"]

    def _match(self, words, fields):
        where, args = ["1"], []
        for word in str(words).split()[:6]:
            like = "%" + word.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
            where.append("(" + " OR ".join(f"{f} LIKE ? ESCAPE '\\'" for f in fields) + ")")
            args += [like] * len(fields)
        return where, args

    def _page(self, table, where, args, sort, offset, limit):
        """One page of rows and how many match in all."""
        sql = f" FROM ({table}) WHERE " + " AND ".join(where)
        with self.lock:
            total = self.db.execute("SELECT COUNT(*)" + sql, args).fetchone()[0]
            offset = max(0, min(int(offset), max(0, total - 1)))
            rows = self.db.execute(f"SELECT *{sql} ORDER BY {SORTS.get(sort, SORTS['recent'])}, id LIMIT ? OFFSET ?",
                                   args + [max(1, min(int(limit), 200)), offset]).fetchall()
        return {"total": total, "offset": offset, "rows": [dict(r) for r in rows]}

    def aircraft(self, words="", sort="recent", only_new=False, offset=0, limit=50, kind=None, use=None):
        where, args = self._match(words, ("registration", "hex", "type", "type_name", "airline", "flight", "kind"))
        if use in KINDS:
            where.append("kind = ?")
            args.append(use)
        if only_new:
            where.append("first_seen > ?")
            args.append(time.time() - 86400)
        if kind:
            where.append("type = ?")
            args.append(kind)
        found = self._page("SELECT *, hex AS id, COALESCE(registration, hex) AS name FROM aircraft", where, args, sort, offset, limit)
        for r in found["rows"]:
            r["new"] = self.is_new(r["hex"])
        return found

    TYPES = """SELECT type, type AS id, MAX(type_name) AS name, MAX(picture) AS picture, MAX(shape) AS shape, COUNT(*) AS aircraft,
        SUM(visits) AS visits, MIN(first_seen) AS first_seen, MAX(last_seen) AS last_seen, MIN(closest) AS closest,
        MAX(farthest) AS farthest, MIN(lowest) AS lowest, COUNT(DISTINCT airline) AS airlines FROM aircraft WHERE type IS NOT NULL GROUP BY type"""

    def types(self, words="", sort="recent", only_new=False, offset=0, limit=50):
        where, args = self._match(words, ("type", "name"))
        if only_new:
            where.append("first_seen > ?")
            args.append(time.time() - 86400)
        found = self._page(self.TYPES, where, args, sort, offset, limit)
        for r in found["rows"]:
            r["first_flew"] = FIRST_FLIGHTS.get(r["type"])
        return found

    def one_type(self, kind):
        with self.lock:
            t = self.db.execute(f"SELECT * FROM ({self.TYPES}) WHERE type=?", (kind,)).fetchone()
            if not t:
                return None
            ask = lambda sql: [dict(r) for r in self.db.execute(sql, (kind,))]
            first = ask("SELECT v.flight, v.origin, v.destination, v.start, a.registration, a.airline, a.hex FROM visits v JOIN aircraft a "
                        "USING (hex) WHERE a.type=? ORDER BY v.start LIMIT 1")
            by = ask("SELECT airline, COUNT(*) AS aircraft, SUM(visits) AS visits FROM aircraft WHERE type=? AND airline IS NOT NULL "
                     "GROUP BY airline ORDER BY visits DESC LIMIT 6")
            most = ask("SELECT hex, registration, visits FROM aircraft WHERE type=? ORDER BY visits DESC, last_seen DESC LIMIT 1")
            days = ask("SELECT COUNT(DISTINCT date(start, 'unixepoch', 'localtime')) AS n FROM visits JOIN aircraft USING (hex) WHERE type=?")
        return {**dict(t), "first_flew": FIRST_FLIGHTS.get(kind), "first": first[0] if first else None, "by_airline": by,
                "most": most[0], "days": days[0]["n"], "latest": self.aircraft(kind=kind, limit=6)["rows"]}

    # A visit counts once for each country at the ends of its route. Routes come from the internet, so not every flight has one.
    ENDS = """SELECT id, hex, flight, start, end, closest, farthest, lowest, origin_country AS code, origin AS city FROM visits WHERE origin_country IS NOT NULL
        UNION ALL SELECT id, hex, flight, start, end, closest, farthest, lowest, destination_country, destination FROM visits
        WHERE destination_country IS NOT NULL AND destination_country IS NOT origin_country"""
    LANDS = f"""SELECT e.code AS id, country_name(e.code) AS name, 'flags/' || e.code || '.png' AS picture, COUNT(*) AS visits, COUNT(DISTINCT e.hex) AS aircraft,
        MIN(e.start) AS first_seen, MAX(e.end) AS last_seen, MIN(e.closest) AS closest, MAX(e.farthest) AS farthest, MIN(e.lowest) AS lowest,
        COUNT(DISTINCT e.city) AS cities FROM ({ENDS}) e GROUP BY e.code"""

    def countries(self, words="", sort="recent", only_new=False, offset=0, limit=50):
        where, args = self._match(words, ("id", "name"))
        if only_new:
            where.append("first_seen > ?")
            args.append(time.time() - 86400)
        return self._page(self.LANDS, where, args, sort, offset, limit)

    def one_country(self, code):
        with self.lock:
            c = self.db.execute(f"SELECT * FROM ({self.LANDS}) WHERE id=?", (code,)).fetchone()
            if not c:
                return None
            ask = lambda sql: [dict(r) for r in self.db.execute(sql.replace("ENDS", f"({self.ENDS})"), (code,))]
            first = ask("SELECT e.flight, a.registration, a.airline FROM ENDS e JOIN aircraft a USING (hex) WHERE e.code=? ORDER BY e.start LIMIT 1")
            by = ask("SELECT a.airline, COUNT(DISTINCT e.hex) AS aircraft, COUNT(*) AS visits FROM ENDS e JOIN aircraft a USING (hex) "
                     "WHERE e.code=? AND a.airline IS NOT NULL GROUP BY a.airline ORDER BY visits DESC LIMIT 6")
            towns = ask("SELECT city, COUNT(*) AS visits FROM ENDS WHERE code=? GROUP BY city ORDER BY visits DESC, city LIMIT 6")
            days = ask("SELECT COUNT(DISTINCT date(start, 'unixepoch', 'localtime')) AS n FROM ENDS WHERE code=?")
            log = ask("SELECT v.hex, v.flight, v.origin, v.destination, v.start, v.end, v.closest FROM visits v WHERE ?1 IN (v.origin_country, v.destination_country) "
                      "ORDER BY v.start DESC LIMIT 12")
        return {**dict(c), "first": first[0] if first else None, "by_airline": by, "towns": towns, "days": days[0]["n"], "log": log}

    def one(self, hexid):
        with self.lock:
            a = self.db.execute("SELECT *, COALESCE(registration, hex) AS name FROM aircraft WHERE hex=?", (hexid,)).fetchone()
            visits = self.db.execute("SELECT flight, origin, destination, start, end, closest, farthest, lowest FROM visits WHERE hex=? "
                                     "ORDER BY start DESC LIMIT 30", (hexid,)).fetchall()
        return a and {**dict(a), "new": self.is_new(hexid), "first_flew": FIRST_FLIGHTS.get(a["type"]), "log": [dict(v) for v in visits]}

    def remembered(self, hexid):
        """An aircraft that is not heard now, with its latest flight here, in the form of one that is. None if it never was heard."""
        with self.lock:
            a = self.db.execute("SELECT * FROM aircraft WHERE hex=?", (hexid,)).fetchone()
            v = a and self.db.execute("SELECT * FROM visits WHERE hex=? ORDER BY start DESC LIMIT 1", (hexid,)).fetchone()
        if not a:
            return None
        v = dict(v) if v else {}
        end = lambda k: {"code": v.get(k + "_code") or "", "city": v[k], "flag": v.get(k + "_country"), "home": False}
        return {**dict.fromkeys(("altitude", "rate", "track", "speed", "distance", "bearing", "signal", "messages", "callsign", "owner", "journey", "alert", "lat", "lon")), "more": {}, "ground": False,
                **{k: a[k] for k in ("hex", *KEYS, "last_seen")}, "flight": v.get("flight") or a["flight"] or a["registration"] or hexid,
                "route": {k: end(k) for k in ("origin", "destination")} if v.get("origin") and v.get("destination") else None, "route_state": "unknown",
                "remembered": {k: v.get(k) for k in ("closest", "farthest", "lowest")}}

    def recent(self, now=None):
        """For the status panel: types first met since midnight, and the newest type in the logbook with when it came."""
        with self.lock:
            midnight = datetime.fromtimestamp(now or time.time()).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            fresh = self.db.execute("SELECT COUNT(*) FROM (SELECT MIN(first_seen) AS at FROM aircraft WHERE type IS NOT NULL GROUP BY type) WHERE at >= ?", (midnight,)).fetchone()[0]
            kind = self.db.execute("SELECT type_name, MIN(first_seen) AS at FROM aircraft WHERE type IS NOT NULL GROUP BY type ORDER BY at DESC LIMIT 1").fetchone()
        return {"new_types": fresh, "latest_type": kind and {"name": kind[0], "at": kind[1]}}

    def tally(self, home=(), city=None, heard=None, now=None):
        """How many flights came from and went to one airport, crossed a border, and how many aircraft were commercial and private.
        home: the airport's codes. city: its city, for visits from before codes were kept. heard: only aircraft with these IDs, as they are now; otherwise everything of the last 24 hours."""
        if heard is not None:
            some = [v for v in list(self.live.values()) if v["hex"] in heard and self.sure(v)]
        else:
            now = now or time.time()
            keys = "hex", "flight", "origin", "destination", "origin_country", "destination_country", "origin_code", "destination_code", "kind"
            with self.lock:   # what the file holds, and over it what is heard now. Saving first would wear out the SD card
                some = {v["id"]: v for v in self.db.execute("SELECT v.id, v.hex, v.flight, v.origin, v.destination, v.origin_country, v.destination_country, v.origin_code, "
                                                            "v.destination_code, a.kind FROM visits v LEFT JOIN aircraft a USING (hex) WHERE v.end > ? AND v.start <= ?", (now - DAY_S, now))}
                some.update({v["id"] or v["hex"]: v for v in self.live.values() if v["end"] > now - DAY_S and self.sure(v)})
            some = [dict(zip(keys, v)) for v in {tuple(v[k] for k in keys) for v in some.values()}]   # the same flight, heard twice, counts once
        kinds = Counter(k for _, k in {(v["hex"], v["kind"]) for v in some})
        at = lambda v, end: v[end + "_code"] in home if v[end + "_code"] else bool(city) and v[end] == city
        return {"arrivals": sum(at(v, "destination") for v in some), "departures": sum(at(v, "origin") and not at(v, "destination") for v in some),
                "international": sum(bool(v["origin_country"] and v["destination_country"]) and v["origin_country"] != v["destination_country"] for v in some),
                "commercial": kinds["commercial"], "private": kinds["private"]}

    def departures(self, codes, city, since):
        """Every visit since then of a flight that left this airport. city: for visits from before codes were kept."""
        marks = ",".join("?" * len(codes))
        with self.lock:
            return [dict(v) for v in self.db.execute(f"SELECT id, hex, flight, destination, destination_country, start, wait FROM visits WHERE start > ? AND (origin_code IN ({marks}) "
                                                     "OR origin_code IS NULL AND origin = ?) ORDER BY start", (since, *codes, city or ""))]

    def waited(self, found):
        """Adds the seconds since takeoff to visits that lack them. found: visit -> seconds."""
        with self.lock, self.db:
            self.db.executemany("UPDATE visits SET wait=? WHERE id=? AND wait IS NULL", [(s, i) for i, s in found.items()])

    def day(self, now=None):
        """The last 24 hours for the graphs. Each aircraft counts once in an hour, once in its kind and once in its model.

        Hours are those on the clock, so the last one is still going on. An hour before the logbook began is None, not 0.
        """
        now = now or time.time()
        top = datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0).timestamp()
        with self.lock:
            began = self.db.execute("SELECT MIN(start) FROM visits").fetchone()[0]
            seen = self.db.execute("SELECT hex, start, end FROM visits WHERE end >= ? AND start <= ?", (top - 23 * 3600, now)).fetchall()
            craft = self.db.execute("SELECT hex, kind, type, COALESCE(type_name, type) AS name, airline, first_seen FROM aircraft WHERE hex IN "
                                    "(SELECT hex FROM visits WHERE end > ? AND start <= ?)", (now - DAY_S, now)).fetchall()
            end = "visits v LEFT JOIN aircraft a USING (hex) WHERE v.end > ? AND v.start <= ? AND v."
            near, far = (self.db.execute(f"SELECT v.{c} AS miles, COALESCE(v.flight, a.registration, v.hex) AS name FROM {end}{c} IS NOT NULL ORDER BY v.{c} {way} LIMIT 1",
                                         (now - DAY_S, now)).fetchone() for c, way in (("closest", "ASC"), ("farthest", "DESC")))
            lands = self.db.execute("SELECT DISTINCT hex, flight, destination, origin_country, destination_country FROM visits WHERE end > ? AND start <= ?", (now - DAY_S, now)).fetchall()
            total = self.db.execute("SELECT COUNT(*) FROM aircraft").fetchone()[0]
        lines = Counter(c["airline"] for c in craft if c["airline"] and c["kind"] == "commercial")
        going = Counter(CONTINENT.get(v["destination_country"]) for v in lands)
        hours = []
        for start in (top - h * 3600 for h in range(23, -1, -1)):
            known = began is not None and began < start + 3600
            hours.append({"at": start, "hour": datetime.fromtimestamp(start).hour,
                          "aircraft": len({v["hex"] for v in seen if v["start"] < start + 3600 and v["end"] >= start}) if known else None})
        kinds, models = Counter(c["kind"] for c in craft), {}
        for c in craft:
            if c["type"]:
                models.setdefault(c["type"], [c["name"], 0])[1] += 1
        return {"hours": hours, "aircraft": len(craft), "kinds": {k: kinds[k] for k in KINDS}, "no_kind": kinds[None], "models": len(models),
                "new": sum((c["first_seen"] or 0) > now - DAY_S for c in craft), "total": total, "airlines": len(lines), "countries": len({c for v in lands for c in v[3:] if c}),
                "closest": near and dict(near), "farthest": far and dict(far),
                "continents": {c: going[c] for c in CONTINENTS}, "no_destination": going[None],
                "top_airlines": [{"name": n, "aircraft": k} for n, k in sorted(lines.items(), key=lambda m: (-m[1], m[0]))[:5]],
                "no_model": sum(not c["type"] for c in craft), "top": [{"name": n, "aircraft": k} for n, k in sorted(models.values(), key=lambda m: (-m[1], m[0]))[:10]]}

    def stats(self):
        with self.lock:
            get = lambda sql, *a: self.db.execute(sql, a).fetchone()
            day = time.time() - 86400
            n = get("SELECT COUNT(*), COUNT(DISTINCT type), COUNT(DISTINCT airline), SUM(visits), MIN(first_seen), MAX(farthest), "
                    "SUM(first_seen > ?) FROM aircraft", day)
            kind = get("SELECT type_name, SUM(visits) AS n FROM aircraft WHERE type IS NOT NULL GROUP BY type ORDER BY n DESC LIMIT 1")
            line = get("SELECT airline, SUM(visits) AS n FROM aircraft WHERE airline IS NOT NULL GROUP BY airline ORDER BY n DESC LIMIT 1")
            most = get("SELECT COALESCE(registration, hex), visits FROM aircraft ORDER BY visits DESC, last_seen DESC LIMIT 1")
            hour = get("SELECT strftime('%H', start, 'unixepoch', 'localtime') AS h, COUNT(*) AS n FROM visits GROUP BY h ORDER BY n DESC LIMIT 1")
            rare = get("SELECT type_name FROM aircraft WHERE type IS NOT NULL GROUP BY type ORDER BY SUM(visits), MAX(last_seen) DESC LIMIT 1")
            lands = get(f"SELECT COUNT(DISTINCT code) FROM ({self.ENDS})")
            uses = dict(self.db.execute("SELECT kind, COUNT(*) FROM aircraft WHERE kind IS NOT NULL GROUP BY kind").fetchall())
        pair = lambda r: r and {"name": r[0], "count": r[1]}
        return {"aircraft": n[0], "types": n[1], "airlines": n[2], "countries": lands[0], "visits": n[3] or 0, "since": n[4], "farthest": n[5], "new_today": n[6] or 0,
                "top_type": pair(kind), "top_airline": pair(line), "top_aircraft": pair(most), "busiest_hour": hour and int(hour[0]),
                "rarest_type": rare and rare[0], "uses": {k: uses.get(k, 0) for k in KINDS}}
