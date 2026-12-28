"""Turns receiver or online records into one plain dictionary per aircraft."""
import math
import re

AIRLINE_CALLSIGN = re.compile(r"^[A-Z]{3}\d")


def number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return v


def text(v):
    return v.strip().upper() if isinstance(v, str) and v.strip() else None


def parse(payload, unplaced=False):
    """readsb, dump1090, adsb.lol and adsb.fi all use this record format.

    Aircraft without a recent position are left out, unless unplaced is set for the logbook. They have lat None.
    """
    out = []
    records = payload.get("aircraft") or payload.get("ac") or []
    for r in records if isinstance(records, list) else []:
        if not isinstance(r, dict):
            continue
        lat, lon, hexid = number(r.get("lat")), number(r.get("lon")), text(r.get("hex"))
        seen = number(r.get("seen_pos"))
        if not hexid or hexid.startswith("~"):   # ~ marks a made-up ID, such as a ground vehicle's
            continue
        if lat is None or lon is None or (seen is not None and seen > 30) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            heard = number(r.get("seen"))
            if not unplaced or (heard is not None and heard > 30):
                continue
            lat = lon = None
        ground = r.get("alt_baro") == "ground"
        alt = number(r.get("alt_baro"))
        if alt is None:
            alt = number(r.get("alt_geom"))
        rate = number(r.get("baro_rate"))
        if rate is None:
            rate = number(r.get("geom_rate"))
        track = number(r.get("track"))
        # True airspeed is only sent when an air traffic radar asks the aircraft for it.
        # Everything broadcasts ground speed, so that is the fallback.
        tas = number(r.get("tas"))
        out.append({
            "hex": hexid, "lat": lat, "lon": lon, "callsign": text(r.get("flight")),
            "ground": ground, "altitude": alt, "rate": rate,
            "track": track if track is not None else number(r.get("true_heading")),
            "speed": tas if tas is not None else number(r.get("gs")),
            "speed_kind": "airspeed" if tas is not None else "ground",
            "type": text(r.get("t")), "registration": text(r.get("r")),
            "category": text(r.get("category")), "signal": number(r.get("rssi")), "messages": number(r.get("messages")),
            "more": {"age": number(r.get("seen")), "ias": number(r.get("ias")), "mach": number(r.get("mach")), "squawk": text(r.get("squawk")),
                     "selected": number(r.get("nav_altitude_mcp")), "wind": number(r.get("ws")), "wind_from": number(r.get("wd")), "oat": number(r.get("oat")),
                     "toward": number(r.get("nav_heading")), "gps": number(r.get("alt_geom")), "placed": seen, "from": text(r.get("type"))},
        })
    return out


def is_airline(callsign):
    return bool(callsign and AIRLINE_CALLSIGN.match(callsign))
