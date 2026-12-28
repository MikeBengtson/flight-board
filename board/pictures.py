"""Finds the picture and readable name for an aircraft.

Order: one airframe's special paint, then the airline's paint on that type, then the type
without airline paint, then its family's base picture, then a simple drawing. Another airline's paint is never shown.
"""
import json
import re
from pathlib import Path

from .airframes import ARMED, DESIGNATIONS, US_MILITARY

HELICOPTER, LIGHT, JET = "helicopter", "light", "jet"
# Exact names where the picture index has none.
NAMES = {
    "DH8D": "De Havilland Dash 8-400", "B350": "King Air 350", "B712": "Boeing 717-200", "B764": "Boeing 767-400ER", "B763": "Boeing 767-300ER",
    "B739": "Boeing 737-900ER", "B744": "Boeing 747-400", "A306": "Airbus A300-600",
    "E135": "Embraer ERJ-135", "E145": "Embraer ERJ-145", "E45X": "Embraer ERJ-145XR",
    "MD11": "McDonnell Douglas MD-11", "MD88": "McDonnell Douglas MD-88", "GA6C": "Gulfstream G600",
    "GA5C": "Gulfstream G500", "GLF6": "Gulfstream G650", "B733": "Boeing 737-300",
}


# Close relatives, for types without a picture of their own. The name shown is always the real one.
SIMILAR = {"BE30": "B350", "BE10": "BE9L", "BE9T": "BE9L", "CL64": "CL60", "C25M": "C25A", "C525": "C25A", "C82R": "C182", "C82S": "C182", "C72R": "C172",
           "C177": "C172", "P28T": "P28R", "P32R": "PA32", "P32T": "PA32", "PA36": "PA32", "BE33": "BE35", "BE55": "BE58", "R135": "K35R", "C135": "K35R", "K35E": "K35R",
           "F18H": "F18S", "UH1Y": "B412", "GLF3": "GLF4", "TBM8": "TBM9", "S22T": "SR22", "B190": "B350",
           "C425": "B350", "C441": "B350", "C408": "B350", "BE22": "PC12", "EA50": "E50P", "WW24": "CL35", "G150": "CL35", "HA4T": "H25B", "E35L": "CRJ2", "A30B": "A332"}
# The base picture of each family, for any other version of it: a 747-200 looks like a 747. The first match counts.
FAMILIES = [(re.compile(a), b) for a, b in (
    (r"A19N|A318|A319|A320", "A20N"), (r"A321", "A21N"), (r"A3[013]\d", "A332"), (r"A34\d", "A343"), (r"A35\w", "A359"), (r"A38\d", "A388"),
    (r"B3XM", "B39M"), (r"B73", "B738"), (r"B74|BLCF", "B744"), (r"B75", "B752"), (r"B76", "B764"), (r"B77", "B77W"), (r"B78", "B789"), (r"BCS", "BCS3"),
    (r"MD[89]|DC9|B71", "B712"), (r"E13|E14|E45|CRJ", "CRJ2"), (r"E17|E75", "E75L"), (r"E19|E29", "E190"), (r"DH8[ABCD]", "DH8D"), (r"AT[47]", "AT76"),
    (r"F900|FA50|FA[78]X", "FA7X"), (r"FA[12]0|FA6X", "F2TH"), (r"C750", "C700"), (r"C65", "C680"), (r"C5[05]|C56", "C560"), (r"C25\w|C51|C52\d|PRM1", "C25A"),
    (r"BE40|H25|HS25", "H25B"), (r"G280|GALX|ASTR|E54|E55\d|CL3", "CL35"), (r"E50P", "E50P"), (r"E55", "E55P"), (r"LJ[23]", "LJ35"), (r"LJ", "LJ45"), (r"CL[56]", "CL60"),
    (r"GA[5-8]C|GLF", "GLF6"), (r"GL[5-8X]", "GLEX"), (r"BE[3-6][056]|BE95|BE18|BE76|C3[0-4]\d|T3[0-4]\d|C4[012]\d|PA23|AEST|AC[56]", "BE58"), (r"BE[123]\d", "BE36"), (r"BE9|BE20", "BE9L"), (r"P46", "PA46"), (r"P28", "P28A"), (r"PA3[014]", "PA34"), (r"PA32|P32|PA24|NAVI", "PA32"), (r"PA1\d|PA2[02]|TAYB|TF|CH7|BL8|HUSK|L8|AR11|C1[024]0|S108|CC1|SCOU", "PA18"), (r"PA38", "P28A"),
    (r"C15\d", "C152"), (r"C1[78]\w|C77R", "C172"), (r"C82", "C182"), (r"[CT]20[5-7]|P206", "C206"), (r"[CT]210", "C210"), (r"RV", "RV7"), (r"SR2\d|S22", "SR22"), (r"M20", "M20P"), (r"TBM\d", "TBM9"), (r"DA4", "DA40"), (r"DA6", "DA42"),
    (r"C130", "C130"), (r"R135|K35|C135", "K35R"), (r"H60|S70|UH60", "H60"), (r"F18", "F18S"), (r"EC[23]", "EC35"), (r"B06|B40", "B407"), (r"R[24]4", "R44"))]
# Company words that only make a name longer.
WORDY = [(re.compile(a), b) for a, b in ((r"^Raytheon Aircraft Company\b", "Raytheon"), (r"^Hawker Beechcraft Corp(oration)?( Hawker)?\b", "Hawker"),
         (r"^Gulfstream Aerospace\b", "Gulfstream"), (r"\bGVIII-(?=G\d)", ""), (r"\bE(MB|RJ)-?\d+ (?=Praetor|Phenom|Legacy|Lineage)", ""))]


def tidy(name):
    """BOMBARDIER CRJ900 -> Bombardier CRJ900. Short words such as MAX, ATR and TBM are initials and stay."""
    if not name:
        return name
    name = " ".join(w if (len(w) < 4 and w not in ("AIR", "JET")) or not w.replace("-", "").isalpha() or not w.isupper() else w.title() for w in name.split())
    for long, short in WORDY:
        name = long.sub(short, name)
    return name


class Pictures:
    def __init__(self, folder):
        try:
            self.index = json.loads((Path(folder) / "index.json").read_text())
        except (OSError, ValueError):
            self.index = {"registration": {}, "airline": {}, "type": {}, "model": {}}

    def base(self, t):
        """The plain picture of the family this type belongs to."""
        return next((self.index["type"].get(name) for family, name in FAMILIES if family.match(t or "")), None)

    def describe(self, p):
        t, i = p["type"], self.index
        special = i["registration"].get(p["registration"] or "")
        if special and special["type"] == t:
            name = special["file"]
        else:
            name = i["airline"].get(f"{t}|{(p['callsign'] or '')[:3]}") or i["type"].get(t) or i["type"].get(SIMILAR.get(t)) or self.base(t)
        p["picture"] = f"art/{name}" if name else None
        built = p.get("built") or ""
        p["shape"] = HELICOPTER if built[:1] in ("H", "G") else LIGHT if built[-1:] in ("P", "T") else JET if built else {"A7": HELICOPTER, "A1": LIGHT}.get(p["category"], JET)
        p["type_name"] = NAMES.get(t) or tidy(i["model"].get(t)) or tidy(p.get("model")) or t or "Type not known yet"
        if p.get("kind") == ARMED and t in DESIGNATIONS and US_MILITARY[0] <= int(p["hex"], 16) <= US_MILITARY[1]:
            p["type_name"] = DESIGNATIONS[t]
        return p
