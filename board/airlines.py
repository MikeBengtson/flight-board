"""Common airlines. Others get their name from the route lookup."""

# ICAO code: (name, IATA code used in flight numbers)
AIRLINES = {
    "DAL": ("Delta Air Lines", "DL"), "EDV": ("Endeavor Air", "9E"), "SKW": ("SkyWest Airlines", "OO"),
    "RPA": ("Republic Airways", "YX"), "SWA": ("Southwest Airlines", "WN"), "FFT": ("Frontier Airlines", "F9"),
    "AAL": ("American Airlines", "AA"), "UAL": ("United Airlines", "UA"), "JBU": ("JetBlue", "B6"),
    "ASA": ("Alaska Airlines", "AS"), "AAY": ("Allegiant Air", "G4"), "ENY": ("Envoy Air", "MQ"),
    "JIA": ("PSA Airlines", "OH"), "PDT": ("Piedmont Airlines", "PT"), "GJS": ("GoJet Airlines", "G7"),
    "ASH": ("Mesa Airlines", "YV"), "MXY": ("Breeze Airways", "MX"), "SCX": ("Sun Country Airlines", "SY"),
    "FDX": ("FedEx", "FX"), "UPS": ("UPS Airlines", "5X"), "GTI": ("Atlas Air", "5Y"),
    "ATN": ("Air Transport International", "8C"), "ABX": ("ABX Air", "GB"),
    "BAW": ("British Airways", "BA"), "VIR": ("Virgin Atlantic", "VS"), "AFR": ("Air France", "AF"),
    "KLM": ("KLM", "KL"), "DLH": ("Lufthansa", "LH"), "KAL": ("Korean Air", "KE"),
    "QTR": ("Qatar Airways", "QR"), "THY": ("Turkish Airlines", "TK"), "ETH": ("Ethiopian Airlines", "ET"),
    "AMX": ("Aeromexico", "AM"), "ACA": ("Air Canada", "AC"), "WJA": ("WestJet", "WS"),
    "CMP": ("Copa Airlines", "CM"), "LAN": ("LATAM Airlines", "LA"), "EJA": ("NetJets", None),
    "LXJ": ("Flexjet", None), "VJA": ("Vista America", None),
    "VJT": ("VistaJet", None), "JTL": ("Jet Linx", None), "WUP": ("Wheels Up", None), "CNS": ("PlaneSense", None), "XOJ": ("XOJET", None),
    "JSX": ("JSX", "XE"),
}


PRIVATE_FLEETS = {"EJA", "LXJ", "VJA", "VJT", "JTL", "WUP", "CNS", "XOJ"}   # shared and chartered business jets


def lookup(code):
    return AIRLINES.get(code, (None, None))


def flight_number(callsign, iata):
    """DAL2802 -> DL 2802. Callsigns such as DAL12AB are not flight numbers, so they stay as sent."""
    tail = callsign[3:]
    return f"{iata} {int(tail)}" if iata and tail.isdigit() else callsign
