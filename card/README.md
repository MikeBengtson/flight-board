# Flight board: set up from an SD card

Shows the flights over your house on a TV or monitor. After you prepare the card, the Raspberry Pi sets itself up.

New to this? The [build guide](../BUILD.md) goes from the parts to the first flight, one step at a time. This page is about the card itself.

## What you need

- Raspberry Pi 2, 3, 4, 5 or Zero 2 W with its power supply, and an 8 GB or larger microSD card
- A display with HDMI
- A network cable to your router, at least for the first start. The Pi 2 has no built-in Wi-Fi.
- An antenna and a USB dongle, which the board needs to show flights. See [which ones work](../README.md#compatibility). With [a receiver you already have](../BUILD.md#use-a-receiver-you-already-have), you need neither.

## Prepare the card

**With the finished image** (`flight-board.img.xz`, under Releases):

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer.
2. Choose your Pi, then **Use custom**, pick the file, and write it to your card.
3. With a network cable, you are done. For Wi-Fi, take the card out and plug it back in, open `flight-board.txt` on the drive called `bootfs`, and fill in `wifi_name` and `wifi_password`. The password is removed from that file once the Pi has joined.

This image has no username and no remote sign-in. If you want SSH, use the next way.

**With the official Raspberry Pi OS and the card kit** (made with `card/make-kit.sh`):

1. In Imager choose your Pi, then **Raspberry Pi OS (other)**, then **Raspberry Pi OS Lite (32-bit)**, then your card.
2. When it offers settings, choose a name, username, password, time zone and Wi-Fi, and turn on SSH if you want it. Write the card.
3. **Don't put the card in the Pi yet.** Take it out of the computer and plug it back in. A small drive called `bootfs` appears. If Windows offers to format another drive, choose Cancel.
4. Copy all three items of the kit onto that drive: `flight-board`, `flight-board.txt` and `vendor-data`. Eject the card.

Everything in `flight-board.txt` can stay blank. If you already have a receiver, type its address after `receiver =`.

## First start

1. Put the card in the Pi. Connect the display, network cable and dongle, then the power.
2. After a few minutes the display shows an address and a six-digit code. You can open that address on your phone at once, set your location, and watch the setup from there.
3. Wait. The display shows each step. The board first says "No aircraft data" while the antenna software installs, then the Pi restarts once and flights appear. Allow up to an hour on a Pi 2.
4. On the way, the Pi replaces the copy from the card with the newest published version. If it can't reach that, it uses the copy and updates itself later.

With no cable and no Wi-Fi in the text file, a Pi that has Wi-Fi asks on the display. Answer with a USB keyboard.

It is safe to unplug the Pi if something seems stuck. Setup carries on at the next start.

## See it on a phone or computer

On the same home network, open `http://NAME.local:8090`, where NAME is the name you gave the Pi in Imager, such as `http://flightpi.local:8090`. The finished image is named `flightpi`, or whatever you put in `board_name`. The page shows the same flights as the display, with their distance and direction from you. It is never open to the internet. To turn off this page and the admin page, set `web_page = off` in `flight-board.txt`.

If the name does not open, use the Pi's number from your router's device list, such as `http://192.168.1.20:8090`.

## Admin page on your phone

Open `http://NAME.local:8090/admin`, such as `http://flightpi.local:8090/admin`, or choose **Admin** at the bottom of the board's page. You can also scan the **Admin** code at the bottom of the display. The display shows a six-digit code for two minutes. Enter it once, and that phone stays paired for a year.

| Tab | What it does |
|---|---|
| Display | Chooses what is on the display and how it looks: views, styles, day or night, range, units and more. Opens or follows a flight. Every tap works at once and can be undone |
| DVR | Plays back any moment of the last 24 hours, or a recorded emergency |
| Logbook | Every aircraft and type ever heard, with search and details. Sends any of it to the display, and brings the live flights back. |
| Radio | Whether the dongle and antenna work, what to fix, signal strength, noise, messages per second, and how far you hear in each direction |
| Settings | Your location, your airports, the receiver, a FlightAware key for filed flight plans, and the time zone |
| System | Setup progress, temperature, power supply, memory, version and updates, a code to sign in with SSH, buttons to restart or shut down the Pi, and a practice alert |

The [help guide](../HELP.md#the-admin-page) shows each tab with pictures.

**Live board**, **Update location** and **Update the software** are at the top of every tab. One tap on the last one checks for a new version, downloads it, tests it and installs it. Update location finds you by address, town or ZIP code. What you type there is sent to OpenStreetMap.

The page never asks for a password. Five wrong codes lock pairing for ten minutes. It works on your home network only (or [through Tailscale](../HELP.md#use-it-away-from-home), if you add it), and at home the connection is not encrypted, so use it only on a network you trust.

A setting changed on the phone wins until you change the same line in `flight-board.txt`.

## Change settings on the card

Turn off the Pi, put the card in a computer, edit `flight-board.txt`, and start the Pi again.

## If something is wrong

| The display says | Do this |
|---|---|
| Set your location | Open the address on the display with your phone, or fill in `flight-board.txt` |
| Waiting for the internet | Check the network cable, or the Wi-Fi name and password in `flight-board.txt` |
| No aircraft data after setup has finished | Look at **Radio** on the admin page. Unplug the dongle, plug it back in, and restart the Pi |
| No aircraft data, with a receiver you already have | Check that the receiver is on. If its address has changed, choose it again under **Settings** |
| Nothing about the flight board at all | The three items were copied after the first start, or into a folder. Write the card again. |

Aircraft pictures are from [flight-board](https://github.com/joemeyer76/flight-board) by joemeyer76 (MIT License). Airline names and liveries belong to their owners. Online position data from adsb.fi is for personal, non-commercial use.
