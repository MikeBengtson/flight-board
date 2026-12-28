#!/usr/bin/env bash
# The part of install.sh that runs as administrator. Asks what is missing, copies the board and starts its setup.
set -euo pipefail
FROM=$(cd "$(dirname "$0")/.." && pwd)
BOARD=/opt/flight-board
TEXT=/boot/firmware/flight-board.txt
if { : < /dev/tty; } 2>/dev/null; then ASK=/dev/tty; else ASK=; fi

if [ -f /etc/systemd/system/flight-board.service ] && ! grep -q "WorkingDirectory=$BOARD\$" /etc/systemd/system/flight-board.service; then
  echo "This Pi already runs a flight board from another folder, set up by hand. Remove that one first: sudo systemctl disable --now flight-board && sudo rm /etc/systemd/system/flight-board.service"
  exit 1
fi

# During a card's first start the network and name are already settled, and setup carries on by itself afterward.
DURING_SETUP=${FLIGHT_BOARD_SETUP:-}
[ -n "$DURING_SETUP" ] || bash "$FROM/card/network.sh" "$ASK"

if [ -z "$DURING_SETUP" ] && [ "$(hostname)" = raspberrypi ]; then
  NAME=flightpi
  if [ -n "$ASK" ]; then read -rp "Name for this Pi on your network [flightpi]: " NAME < "$ASK" || true; fi
  bash "$FROM/card/rename.sh" "${NAME:-flightpi}"
fi

mkdir -p "$BOARD" /boot/firmware
[ -n "$DURING_SETUP" ] || systemctl stop flight-board 2>/dev/null || true
OWN=$(mktemp)
[ ! -f "$BOARD/web/custom.css" ] || cp "$BOARD/web/custom.css" "$OWN"
[ "$FROM" != "$BOARD" ] || { echo "Run this from the folder you downloaded, not from $BOARD."; exit 1; }
for PART in "$FROM"/*; do
  NAME=$(basename "$PART")
  case "$NAME" in config.toml|admin.json|logbook|logos|cache.sqlite*|antenna_results.csv|trial|design|docs|dist|update.json|private-words.txt) continue ;; esac
  [ "$NAME" = plugins ] || rm -rf "${BOARD:?}/$NAME"
  cp -r "$PART" "$BOARD/"
done
[ ! -s "$OWN" ] || cp "$OWN" "$BOARD/web/custom.css"
rm -f "$OWN"
[ -f "$TEXT" ] || cp "$FROM/card/flight-board.txt" "$TEXT"
chmod +x "$BOARD"/*.sh "$BOARD"/card/*.sh
[ -z "$DURING_SETUP" ] || exit 0
[ -f "$BOARD/.receiver-done" ] || (cd "$BOARD" && bash card/receiver.sh "$ASK")
echo "$FROM" > "$BOARD/.from-repo"   # already the version to use
if [ -f "$BOARD/.setup-done" ]; then
  id flightboard >/dev/null 2>&1 && chown -R flightboard: "$BOARD"
  bash "$BOARD/card/services.sh"
  systemctl restart flight-board
  echo "Updated. The board is running again."
else
  sh "$BOARD/card/start-setup.sh" here
  echo
  echo "Setup is running and carries on by itself, for up to an hour on a Pi 2, or a few minutes without a radio. With a radio, the Pi restarts once at the end."
  echo "Follow it on your phone:   http://$(hostname).local:8090/admin   (the code is on the display)"
  echo "or here:                   journalctl -fu flight-board-setup"
fi
