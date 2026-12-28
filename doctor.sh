#!/usr/bin/env bash
# Checks the whole setup and prints a report to share when asking for help. Changes nothing.
#   ./doctor.sh
# Your exact location, passwords and network addresses are left out.
cd "$(dirname "$0")" || exit 1
ok()   { echo "OK    $*"; }
bad()  { echo "CHECK $*"; }
part() { echo; echo "== $*"; }

part "Raspberry Pi"
{ tr -d "\0" < /proc/device-tree/model; } 2>/dev/null || echo -n "Not a Raspberry Pi"; echo
. /etc/os-release; echo "$PRETTY_NAME, $(uname -m), $(python3 --version 2>&1)"
free -m | awk '/^Mem/ {print "Memory: " $7 " MB available of " $2 " MB"}'
df -h . | awk 'NR==2 {print "Disk: " $4 " free"}'
if command -v vcgencmd >/dev/null; then
  T=$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2)
  if [ "$T" = 0x0 ]; then ok "power supply"; else bad "power or heat warning ($T): try a stronger power supply"; fi
fi

part "Receiver"
FEEDER=$(python3 -c 'from board.__main__ import *; print(load_config(ROOT / "config.toml")["data"].get("feeder") or "")' 2>/dev/null)
if [ -n "$FEEDER" ]; then
  if HEARD=$(python3 -m board.receivers "$FEEDER"); then ok "the receiver you already had answers and hears $(echo "$HEARD" | cut -f2) aircraft"
  else bad "the receiver you already had does not answer: check that it is on, or choose it again on the admin page under Settings"; fi
else
D=$(python3 -c 'from board.radio import dongle; print(dongle() or "")' 2>/dev/null)
if [ -n "$D" ]; then ok "dongle: $D"; else bad "no supported dongle found on USB"; fi
TUNER=$(journalctl -b -u readsb --no-pager -o cat 2>/dev/null | grep -oE 'Found .* tuner' | tail -1)
case "$TUNER" in
  *FC0012*|*2580*) bad "$TUNER: this one can't tune to 1090 MHz, so it can't hear aircraft. Use another dongle" ;;
  ?*) ok "$TUNER" ;;
esac
if lsmod 2>/dev/null | grep -q dvb_usb_rtl28xxu; then bad "the TV driver is loaded and can take the dongle: restart the Pi"; fi
if systemctl is-active -q readsb 2>/dev/null; then ok "readsb is running"; else bad "readsb is not running: run ./install-receiver.sh"; fi
python3 tools/antenna_test.py --check 2>&1 | sed 's/^/      /'
fi

part "Internet"
for U in https://api.adsb.lol/v2/point/33.64/-84.43/5 https://api.adsbdb.com/v0/airline/DAL; do
  C=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$U")
  if [ "$C" = 200 ]; then ok "${U#https://}"; else bad "${U#https://} answered $C"; fi
done

part "Board"
if [ -f config.toml ]; then ok "config.toml exists"
elif [ -f /boot/firmware/flight-board.txt ]; then ok "settings come from the SD card"
else bad "no config.toml: run ./install.sh"; fi
if [ -f /etc/systemd/system/flight-board-setup.service ]; then
  if [ -f .setup-done ]; then ok "first-time setup finished"; else bad "first-time setup has not finished: journalctl -u flight-board-setup"; fi
fi
if systemctl is-active -q flight-board 2>/dev/null; then ok "flight-board is running"; else bad "flight-board is not running"; fi
if [ -r /sys/class/graphics/fb0/virtual_size ]; then
  ok "HDMI screen $(cat /sys/class/graphics/fb0/virtual_size), $(cat /sys/class/graphics/fb0/bits_per_pixel)-bit"
else bad "no HDMI screen found: connect it before turning the Pi on"; fi
python3 - <<'PY'
import json, urllib.request
try:
    from board.__main__ import ROOT, load_config
    port = load_config(ROOT / "config.toml")["server"]["port"]
    s = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/board", timeout=5))
    print(f"OK    status {s['status']}, data from {s.get('source')}, {sum(map(bool, s['rows']))} flights on screen")
except Exception as e:
    print(f"CHECK the board did not answer: {e}")
PY

part "Recent messages"
for SVC in flight-board readsb; do
  echo "-- $SVC"
  journalctl -u "$SVC" -n 15 --no-pager -o cat 2>&1 |
    sed -E 's/(--(lat|lon)[ =])[-0-9.]+/\1(hidden)/g; s/-?[0-9]{1,3}\.[0-9]{3,}/(hidden)/g; s/([0-9]{1,3}\.){3}[0-9]{1,3}/(address)/g'
done
