#!/usr/bin/env bash
# For a Raspberry Pi with a desktop, to show the board in a full-screen browser. Most people want install.sh.
# Run as your normal user, from this folder:   ./install-desktop.sh     This kind does not update itself.
#
# Small Pis, and any Pi without a desktop, draw straight to HDMI. Larger Pis with a desktop use
# the browser. To choose yourself:   ./install-desktop.sh direct   or   ./install-desktop.sh browser
set -euo pipefail
cd "$(dirname "$0")"
HERE=$PWD
[ "$(id -u)" -ne 0 ] || { echo "Run this without sudo. It asks for your password when needed."; exit 1; }

MODE=${1:-}
if [ -z "$MODE" ]; then
  MEMORY_MB=$(( $(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 1024 ))
  if command -v labwc >/dev/null && [ "$MEMORY_MB" -ge 1700 ]; then MODE=browser; else MODE=direct; fi
fi
case "$MODE" in direct|browser) ;; *) echo "Use: ./install-desktop.sh [direct|browser]"; exit 1 ;; esac
echo "Screen mode: $MODE"

sudo apt-get update
sudo apt-get install -y python3 python3-pil curl
if [ "$MODE" = browser ]; then
  command -v chromium >/dev/null || command -v chromium-browser >/dev/null || sudo apt-get install -y chromium
fi

if [ ! -f config.toml ]; then
  cp config.example.toml config.toml
  echo "Your location (right-click your house in an online map to copy it)."
  read -rp "  Latitude, such as 33.6407: " LAT
  read -rp "  Longitude, such as -84.4277: " LON
  python3 - "$LAT" "$LON" <<'PY'
import re, sys
lat, lon = map(float, sys.argv[1:3])
if not (-90 <= lat <= 90 and -180 <= lon <= 180):
    sys.exit("That is not a valid location. Delete config.toml and run this again.")
text = open("config.toml").read()
text = re.sub(r"(?m)^#? ?lat = .*", f"lat = {lat}", text)
text = re.sub(r"(?m)^#? ?lon = .*", f"lon = {lon}", text)
open("config.toml", "w").write(text)
PY
fi

if [ "$MODE" = direct ]; then
  FLAGS=" --screen"
  # Hide the text cursor and stop the console from blanking the screen.
  SCREEN_SETUP='SupplementaryGroups=video input
ExecStartPre=-+/bin/sh -c "TERM=linux setterm --blank 0 --powerdown 0 --cursor off --clear all > /dev/tty1"'
else
  FLAGS="" SCREEN_SETUP=""
fi
sudo tee /etc/systemd/system/flight-board.service >/dev/null <<UNIT
[Unit]
Description=Flight board
After=network.target readsb.service

[Service]
User=$(id -un)
WorkingDirectory=$HERE
$SCREEN_SETUP
ExecStart=/usr/bin/python3 -m board$FLAGS
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable flight-board

AUTOSTART="$HOME/.config/labwc/autostart"
if [ "$MODE" = direct ]; then
  sudo raspi-config nonint do_boot_behaviour B1   # start without the desktop
  sudo systemctl disable getty@tty1               # no login prompt over the board; SSH still works
  [ ! -f "$AUTOSTART" ] || sed -i "\\#$HERE/kiosk.sh#d" "$AUTOSTART"
else
  chmod +x kiosk.sh
  mkdir -p "$(dirname "$AUTOSTART")"
  touch "$AUTOSTART"
  grep -qF "$HERE/kiosk.sh" "$AUTOSTART" || echo "\"$HERE/kiosk.sh\" &" >> "$AUTOSTART"

  sudo raspi-config nonint do_boot_behaviour B4   # start the desktop without a login
  sudo raspi-config nonint do_blanking 1          # keep the screen on
fi

echo
echo "Done. Restart to see the board on the HDMI screen:  sudo reboot"
[ -e /run/readsb/aircraft.json ] || echo "No receiver yet, so it uses online data. For your antenna, run ./install-receiver.sh"
