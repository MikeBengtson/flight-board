#!/usr/bin/env bash
# Settles where aircraft come from: this Pi's own radio, or a receiver that somebody already has.
#   card/receiver.sh [/dev/tty]      asks only if a keyboard is given and nothing is chosen yet
# FLIGHT_BOARD_FEEDER=ADDRESS answers without a question; FLIGHT_BOARD_FEEDER=none means this Pi's own radio.
# Run it from the board's folder. It writes one line, "receiver =", in flight-board.txt, and only while that line is blank.
set -euo pipefail
ASK=${1:-}
TEXT=${FLIGHT_BOARD_TEXT:-/boot/firmware/flight-board.txt}

keep() {
  if grep -qiE '^[[:space:]]*receiver[[:space:]]*=' "$TEXT"; then
    sed -i.old -E "s|^[[:space:]]*[Rr][Ee][Cc][Ee][Ii][Vv][Ee][Rr][[:space:]]*=.*|receiver = $1|" "$TEXT" && rm -f "$TEXT.old"
  else
    printf '\n# A receiver that is already running: its address, or "here" for this Pi.\nreceiver = %s\n' "$1" >> "$TEXT"
  fi
}
# Only characters that an address can have, so nothing typed here can harm the settings file.
hears() { [[ "$1" =~ ^[A-Za-z0-9.:/_-]+$ ]] && python3 -m board.receivers "$1" 2>/dev/null; }

[ -f "$TEXT" ] || exit 0
! grep -qiE '^[[:space:]]*receiver[[:space:]]*=[[:space:]]*[^[:space:]#]' "$TEXT" || exit 0
WANT=${FLIGHT_BOARD_FEEDER:-}
[ "$WANT" != none ] || exit 0

if [ -n "$WANT" ]; then
  hears "$WANT" >/dev/null || echo "Nothing answers at $WANT yet. The board keeps trying. You can change it later on the admin page, under Settings."
  [[ "$WANT" =~ ^[A-Za-z0-9.:/_-]+$ ]] || { echo "That is not an address."; exit 1; }
  keep "$WANT"; exit 0
fi

# Installing a second decoder would take the dongle away from one that already runs here, so that one is used.
if hears here >/dev/null; then
  echo "This Pi already runs a receiver. The board will show what it hears, and leaves it as it is."
  keep here; exit 0
fi
[ -n "$ASK" ] || exit 0

echo
echo "Does another device at home already receive aircraft, such as PiAware, ADSB.im or tar1090?"
while true; do
  read -rp "Type its address, \"find\" to look for it, or press Enter to use a radio in this Pi: " WANT < "$ASK" || exit 0
  case "$WANT" in
    "") exit 0 ;;
    find|FIND|Find)
      echo "Looking on your network. This takes a few seconds."
      python3 -m board.receivers | awk -F'\t' '{printf "   %s   hears %s aircraft   %s\n", $1, $2, $3}' || true
      echo "Type one of the addresses above. If there is none, check that the receiver is on." ;;
    *)
      if HEARD=$(hears "$WANT"); then
        echo "Found it. It hears $(echo "$HEARD" | cut -f2) aircraft now."
        keep "$WANT"; exit 0
      fi
      echo "No receiver answers at that address." ;;
  esac
done
