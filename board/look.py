"""Every choice about how the board looks. Used by the settings, the admin page and the drawing code. Needs no Pillow."""
import math
from datetime import datetime, timezone

ERAS = {"1960s": "60", "1970s": "70", "1980s": "80", "1990s": "90", "2000s": "00", "2010s": "10", "2020s": "20"}
PALETTES = {"classic": ["Night sky", "Evergreen", "Plum"],
            "1960s": ["Jet age", "Riviera", "Orchid"], "1970s": ["Harvest", "Avocado", "Pacific", "Miami"], "1980s": ["Neon", "Laser", "Sunset"],
            "1990s": ["Teal", "Grape", "Citrus"], "2000s": ["Aqua", "Meadow", "Violet"], "2010s": ["Mint", "Ocean", "Coral"], "2020s": ["Aurora", "Dawn", "Forest"]}
# setting: (words for people, {value: words}, what it starts as)
CHOICES = {
    "style": ("Style", {"classic": "Classic", **{e: e for e in ERAS}}, "classic"),
    "mode": ("Amount of detail", {"elegant": "Elegant", "casual": "Casual", "dense": "Dense"}, "casual"),
    "palette": ("Colors", {str(i): str(i) for i in range(1, 5)}, "1"),
    "light": ("Day or night", {"day": "Day", "sun": "Follow the sun", "night": "Night"}, "sun"),
    "screen": ("Screen", {"landscape": "Landscape", "portrait-left": "Portrait, turned left", "portrait-right": "Portrait, turned right", "upside-down": "Upside down"}, "landscape"),
    "view": ("On the display", {"list": "Flight list", "radar": "Radar", "airspace": "3D airspace", "airport": "Airport", "stats": "Stats", "turns": "Take turns", "surprise": "Surprise me"}, "list"),
    "surprise_minutes": ("A new surprise every", {str(m): f"{m} min" for m in (1, 2, 5, 10, 15, 30, 60)}, "5"),
    "radar_style": ("Radar style", {"match": "Same as the flight list", **{e: e for e in ERAS}}, "match"),
    "airspace_style": ("3D airspace style", {"match": "Same as the flight list", **{e: e for e in ERAS}}, "match"),
    "stats_style": ("Stats style", {"match": "Same as the flight list", "classic": "Classic", **{e: e for e in ERAS}}, "match"),
    "stats_palette": ("Stats colors", {str(i): str(i) for i in range(1, 5)}, "1"),
    "radar_range": ("Radar range", {"auto": "Automatic", **{str(r): str(r) for r in (5, 10, 15, 25, 35, 50, 75, 100, 150, 200, 250)}}, "auto"),
    "airport_shown": ("Which airport", {str(i): str(i) for i in range(1, 7)}, "1"),   # its place in the owner's list
    "airport_range": ("Airport range", {"2": "On the ground", **{str(r): str(r) for r in (5, 10, 20, 40)}}, "10"),
    "airspace_tilt": ("Tilt", {"low": "Low", "medium": "Medium", "high": "High"}, "medium"),
    "radar_labels": ("Radar labels", {"full": "Full", "brief": "Short", "off": "None"}, "full"),
    "show": ("Flights listed", {"all": "Everything heard", "overhead": "Only overhead"}, "all"),
    "order": ("Order", {"newest": "Newest first", "nearest": "Nearest first"}, "newest"),
    "distance_unit": ("Distance", {"mi": "Miles", "km": "Kilometers", "nm": "Nautical miles"}, "mi"),
    "altitude_unit": ("Altitude", {"ft": "Feet", "m": "Meters"}, "ft"),
    "speed_unit": ("Speed", {"kt": "Knots", "mph": "Miles per hour", "km/h": "Kilometers per hour"}, "kt"),
    "temperature_unit": ("Temperature", {"F": "Fahrenheit", "C": "Celsius"}, "F"),
    "clock_hours": ("Clock", {"12": "12-hour", "24": "24-hour"}, "12"),
    "qr_codes": ("QR codes", {"timed": "Take turns", "on": "Always both", "off": "Never"}, "timed"),
    **{name: (words, {"on": "On", "off": "Off"}, "on") for name, words in (
        ("weather", "Weather at the destination"), ("new_pill", "New pill"), ("kind_pill", "Commercial, private, military and police"),
        ("status_panel", "Status panel"), ("radar_map", "Map on the ground"), ("radar_terrain", "Terrain"), ("radar_sweep", "Radar beam"), ("radar_trails", "Radar trails"), ("radio_signs", "Live radio signs"), ("unit_turns", "Switch between units"), ("homebound", "Mark flights of your airports"), ("signal_line", "Signal details in small type"))},
}
STYLING = "style", "palette", "mode", "radar_style", "airspace_style", "stats_style", "stats_palette"   # what a memory keeps
MEMORIES = 3
SCREEN = [n for n in CHOICES if n not in ("show", "order", "surprise_minutes")]   # what changes a finished picture
DEFAULTS = {n: c[2] for n, c in CHOICES.items()}
VIEWS = "list", "radar", "airspace"   # these take turns
VIEW_S = 60         # how long each view stays when they take turns
MOST, ROOMY = 16, 8     # rows that Classic can show, and up to how many it shows with everything
UNITS_S = 10        # how long each unit stays when they take turns
PARTNER = {"distance_unit": {"mi": "km", "km": "mi", "nm": "mi"}, "altitude_unit": {"ft": "m", "m": "ft"}, "speed_unit": {"kt": "mph", "mph": "kt", "km/h": "kt"}}
QR_CYCLE_S = 120   # one round of taking turns: half without a code, a quarter with each
FEW = 3, 5   # posters need room
MONTHLY = 500, 1000   # flight plan lookups in a month: at first, and the most. FlightAware gives $5 free, at half a cent each


def rows_for(look, rows):
    """The decade styles fit three to five flights. Classic fits up to sixteen."""
    return rows if look["style"] == "classic" else max(FEW[0], min(FEW[1], rows))


def view_now(look, now):
    """What fills the display: the flight list, the radar, the 3D airspace or the stats."""
    return look["view"] if look["view"] != "turns" else VIEWS[int(now // VIEW_S) % len(VIEWS)]


def other_units(look, now):
    """True while the numbers of the flights stand in the partner of the chosen unit: knots and mph, miles and kilometers, feet and meters."""
    return look["unit_turns"] == "on" and int(now // UNITS_S) % 2 == 1


def units(look, turned):
    """The look with the units that show now. Scales, rings and ranges keep the chosen ones, so ask only for the readings of a flight."""
    return {**look, **{k: pairs[look[k]] for k, pairs in PARTNER.items()}} if turned else look


def codes_now(look, now, pairing=False):
    """Which QR codes are on screen. While a pairing code shows, the admin one stays, because that is what it is for."""
    if look["qr_codes"] != "timed":
        return ["live", "admin"] if look["qr_codes"] == "on" else []
    part = now % QR_CYCLE_S / QR_CYCLE_S
    return ["admin"] if pairing or part >= .75 else ["live"] if part >= .5 else []


def tidy(look):
    """Fills in what is missing and drops what does not exist."""
    look = {n: ("on" if v else "off") if isinstance(v, bool) else str(v) for n, v in look.items()}   # config.toml may say true or 2
    out = {n: look[n] if look.get(n) in c[1] else c[2] for n, c in CHOICES.items()}
    if int(out["palette"]) > len(PALETTES[out["style"]]):
        out["palette"] = "1"
    if look.get("airspace_style") not in CHOICES["airspace_style"][1]:   # the radar's style was once for both
        out["airspace_style"] = out["radar_style"]
    if out["stats_style"] != "match" and int(out["stats_palette"]) > len(PALETTES[out["stats_style"]]):
        out["stats_palette"] = "1"
    return out


def worn(look, view):
    """The look of one display. Each can have its own style; one that has none follows the flight list."""
    look = tidy(look)
    own = "2020s" if view == "airport" else look.get(f"{view}_style", "match")   # an airport looks as it is today, so its view never goes back in time
    if own != "match":
        look["style"], look["palette"] = own, look["stats_palette"] if view == "stats" else "1"
    return {**look, "radar_style": "match", "airspace_style": "match", "stats_style": "match", "stats_palette": "1"}


def sun_up(lat, lon, now):
    """True from sunrise to sunset. Good to a few minutes, which is enough to pick a color."""
    t = datetime.fromtimestamp(now, timezone.utc)
    day = 2 * math.pi / 365 * (t.timetuple().tm_yday - 1 + (t.hour - 12) / 24)
    tilt = .006918 - .399912 * math.cos(day) + .070257 * math.sin(day) - .006758 * math.cos(2 * day) + .000907 * math.sin(2 * day)
    late = 229.18 * (.000075 + .001868 * math.cos(day) - .032077 * math.sin(day) - .014615 * math.cos(2 * day) - .040849 * math.sin(2 * day))
    hour = math.radians((t.hour * 60 + t.minute + late + 4 * lon) / 4 - 180)
    height = math.sin(math.radians(lat)) * math.sin(tilt) + math.cos(math.radians(lat)) * math.cos(tilt) * math.cos(hour)
    return height > math.sin(math.radians(-.83))


def is_night(look, loc, now):
    if look["light"] != "sun" or loc["lat"] is None:
        return look["light"] == "night"
    return not sun_up(loc["lat"], loc["lon"], now)
