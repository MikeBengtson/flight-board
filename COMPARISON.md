# How this board compares

Checked December 27, 2026, by reading each project's README and file list. Projects change, so follow the links for the latest. "Not mentioned" means its README doesn't say; it may still exist.

## In short

Most projects in this field are a map in a browser, a panel that shows one plane at a time, or a tool that logs and alerts. This one is a finished wall display: it takes one Raspberry Pi and one radio, shows several flights at once, and is run from a phone.

## What sets it apart

- **It follows a flight between an airport and your own sky.** Pick a flight at your airport, where positions come from the internet. The moment your own radio hears it, the display switches to the 3D airspace with its details open. It works the other way too, for flights bound for your airport. Online and radio positions are always told apart, and nothing is made up for the gap between them. None of the projects below mentions anything like it.
- **You see the radio at work.** Each aircraft has signal bars, as on a phone, that light up at the moment it sends something, and a silent aircraft fades. The bars take the colors of the style.
- **It looks like something you'd hang up.** The flight list is drawn as classic rows or as travel posters from the 1960s to the 2020s. The list, radar, 3D airspace and stats can each have a style of their own, and three memories keep combinations.
- **Everything is drawn on the Pi itself.** Radar and 3D airspace run on a Pi 2 from 2015, straight to the HDMI screen, with no browser and no desktop.
- **The phone is a remote, not a second screen.** Tap a flight and its details open on the phone and slide in on the display together.
- **A logbook for collectors.** Every type, aircraft and country your antenna has ever heard, with a **New** mark for a type's first visit and graphs of the last 24 hours.
- **It looks after itself.** A ready-made card image sets itself up. Updates run the board's own tests on your Pi before they are used, and the old version comes back if the new one fails.
- **Emergencies take over the display.** Squawk 7700 brings a red alert, the flight is followed, and the event is always recorded and can be played back.
- **It says where facts come from.** Flights come from your own antenna or a receiver you already run. When a route is a guess or can't be confirmed, the board says so. No account is needed.

## Side by side

| Project | What it is | Shows | Stronger than this board at |
|---|---|---|---|
| **This board** | Display for an HDMI screen, run from a phone | Several flights, radar, 3D airspace with terrain, an airport view, stats, a 24-hour DVR | |
| [joemeyer76/flight-board](https://github.com/joemeyer76/flight-board) | Touch screen for a Pi 4 | The plane overhead, sky map, weather | Touch, photo frame, forecast, sun and moon, e-ink, a printable manual. Its aircraft pictures are used here too |
| [gonzalu/FlightBoard](https://github.com/gonzalu/FlightBoard) | Dot-matrix panel in a browser, also by Chromecast | One flight at a time, or a radar with a tile for each aircraft | A true LED look, zooming radar, several receivers, filters, long-term receiver metrics |
| [regis57/ZenithBoard](https://github.com/regis57/ZenithBoard) | Receiver, network feeder and wall for a tablet | One flight at a time, dot matrix or split-flap | Feeding five networks, emergency and receiver alerts, Telegram, Bluesky, 22 languages in its console |
| [hook-365/adsb-3d](https://github.com/hook-365/adsb-3d) | 3D map in a browser, in Docker | Every aircraft over real terrain | Free movement in 3D, finer terrain, weather radar, alerts, VR |
| [ColinWaddell/FlightTracker](https://github.com/ColinWaddell/FlightTracker) | Small LED matrix on a Pi | What is overhead, or clock and weather | Hardware charm, a printable case, a larger community, its own card image |
| [TheFlightWall](https://github.com/AxisNimble/TheFlightWall_OSS) | Large LED wall with an ESP32 | Flights passing by | Size and presence. Needs online flight accounts |
| [Planefence](https://github.com/sdr-enthusiasts/docker-planefence) | Log and alerts for low, close aircraft, in Docker | Web tables | Notifications to many services, daily files, a query API, noise measuring |
| [tar1090](https://github.com/wiedehopf/tar1090) | The standard live map | Every aircraft on a map | Maps, trails, filters and years of wide use. It comes with this board |

## Where others are the better choice

- You want **alerts** for emergencies, military or a certain aircraft: ZenithBoard, adsb-3d or Planefence. This board has none built in.
- You want to **fly around freely in 3D**, or see weather radar: adsb-3d.
- You want to **feed tracking networks**: ZenithBoard or [Ultrafeeder](https://github.com/sdr-enthusiasts/docker-adsb-ultrafeeder). This board can read what they hear.
- You want **real LEDs** or a **touch screen**: the projects above that are built around them.
- You want something **widely tested**: this project is new and has run on one real Pi 2.

## Extending it

- **Plugins:** a Python file in `plugins/` gets the flights on screen once a second and can react to them. One that fails is skipped. [EXTEND.md](EXTEND.md) has a step-by-step guide and three working examples.
- **Helpers:** a program of your own can read `/api/board`, which gives everything on the screen as JSON.
- **Settings:** the look, units, ranges and airports are set on the phone or in one text file.
- **Not yet:** plugins can't add a view or a style of their own. That takes a change to the code; [the guide](EXTEND.md#change-the-board-itself) says where.

## Documentation

It has a [build guide](BUILD.md) that starts at the shopping list, a [help guide](HELP.md) for everyday use with [troubleshooting](HELP.md#troubleshooting), and a list of what has and [hasn't been tested](README.md#compatibility). ZenithBoard's wiki and joemeyer76's printable manual go further in their own ways, and ZenithBoard and gonzalu's FlightBoard have videos.
