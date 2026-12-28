#!/usr/bin/env bash
# Runs the whole board on a Mac with the RTL-SDR plugged into it: live radio, board and admin page.
# Needs the decoder once: brew install readsb
# Then: tools/try-on-mac.sh          Stop with Control-C.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v readsb >/dev/null || { echo "The decoder is not installed. Run: brew install readsb"; exit 1; }
DIR=$PWD/trial
mkdir -p "$DIR"
# Open to the home network like the Pi, so that a phone can use the QR codes. Only home addresses are answered.
[ -f "$DIR/config.toml" ] || printf '[server]\nhost = "0.0.0.0"\n\n[data]\nreceiver = "%s/aircraft.json"\n' "$DIR" > "$DIR/config.toml"
rm -f "$DIR"/{aircraft,stats,receiver}.json
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
readsb --device-type rtlsdr --gain auto --write-json "$DIR" --write-json-every 1 --quiet > "$DIR/readsb.log" 2>&1 &
RADIO=$!
for _ in $(seq 15); do [ -s "$DIR/aircraft.json" ] && break; sleep 1; done
kill -0 $RADIO 2>/dev/null || { echo "The radio did not start. Is the dongle plugged in?"; tail -5 "$DIR/readsb.log"; exit 1; }
echo "Board:  http://127.0.0.1:8090        Admin:  http://127.0.0.1:8090/admin (the code appears on the board)"
python3 -m board --config "$DIR/config.toml"
