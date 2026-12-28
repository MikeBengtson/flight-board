#!/usr/bin/env bash
# Gets the Pi online, and asks nothing if it already is:  network.sh [TERMINAL]
# Without internet it first uses wifi_name and wifi_password from flight-board.txt. If those are blank and the Pi has
# Wi-Fi, it asks on TERMINAL (/dev/tty over SSH, /dev/tty1 for a keyboard at the display). Passwords are never printed.
set -euo pipefail
ASK=${1:-}
TEXT=${FLIGHT_BOARD_TEXT:-/boot/firmware/flight-board.txt}
PROFILES=${FLIGHT_BOARD_PROFILES:-/etc/NetworkManager/system-connections}

online() { curl -fsS -m 8 -o /dev/null https://github.com 2>/dev/null || curl -fsS -m 8 -o /dev/null http://deb.debian.org 2>/dev/null; }
wifi() { nmcli -t -f DEVICE,TYPE device 2>/dev/null | awk -F: '$2 == "wifi" {print $1; exit}'; }
# Everything after the first = sign, because a password may hold any character.
line() { { grep -iE "^[[:space:]]*$1[[:space:]]*=" "$TEXT" 2>/dev/null || true; } | head -1 | tr -d '\r' | sed -E 's/^[^=]*=[[:space:]]*//; s/[[:space:]]+$//'; }
# NetworkManager's files use a backslash as a special sign.
plain() { printf '%s' "$1" | sed -E 's/\\/\\\\/g; s/^ /\\s/'; }

join() {   # NAME PASSWORD COUNTRY
  local FILE="$PROFILES/flight-board-wifi.nmconnection"
  command -v raspi-config >/dev/null && raspi-config nonint do_wifi_country "$3" >/dev/null 2>&1 || true   # Wi-Fi stays off until the country is known
  nmcli radio wifi on 2>/dev/null || true
  ( umask 077
    { printf '[connection]\nid=flight-board-wifi\ntype=wifi\n\n[wifi]\nmode=infrastructure\nssid=%s\n' "$(plain "$1")"
      [ -z "$2" ] || printf '\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=%s\n' "$(plain "$2")"
      printf '\n[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n'; } > "$FILE" )
  nmcli connection reload
  for _ in 1 2 3; do   # a radio that was just switched on needs a moment to find networks
    nmcli -w 40 connection up flight-board-wifi >/dev/null 2>&1 && return 0
    sleep 4
  done
  rm -f "$FILE"; nmcli connection reload; return 1
}

online && exit 0
CARD=$(wifi)
[ -n "$CARD" ] || { echo "No internet, and this Pi has no Wi-Fi. Plug in a network cable from your router."; exit 0; }

NAME=$(line wifi_name); PASSWORD=$(line wifi_password); COUNTRY=$(line wifi_country); COUNTRY=${COUNTRY:-US}
if [ -n "$NAME" ]; then
  if join "$NAME" "$PASSWORD" "$COUNTRY"; then
    echo "Connected to Wi-Fi."
    # The Pi remembers it now, so the password does not stay readable on the card.
    sed -i -E 's/^([[:space:]]*wifi_password[[:space:]]*=).*/\1/I' "$TEXT" || true
    exit 0
  fi
  echo "Could not join the Wi-Fi in flight-board.txt. Check its name and password."
fi
[ -n "$ASK" ] || exit 0

exec < "$ASK" > "$ASK" 2>&1
echo; echo "This Pi has no internet. Plug in a network cable, or choose your Wi-Fi."; echo
nmcli radio wifi on 2>/dev/null || true
nmcli device wifi rescan 2>/dev/null || true; sleep 4
nmcli -t -f SSID device wifi list 2>/dev/null | awk 'NF && !seen[$0]++' | head -12 | sed 's/^/   /' || true
for _ in 1 2 3; do
  # At the display nobody may be there, so give up after two minutes and go on waiting for a cable.
  echo; read -r -t 120 -p "Network name, or Enter to use a cable: " NAME || exit 0
  [ -n "$NAME" ] || exit 0
  read -rs -t 120 -p "Password, or Enter if it has none: " PASSWORD || exit 0; echo
  if [ -n "$PASSWORD" ] && { [ ${#PASSWORD} -lt 8 ] || [ ${#PASSWORD} -gt 63 ]; }; then echo "Wi-Fi passwords have 8 to 63 characters."; continue; fi
  read -r -t 60 -p "Country, two letters [$COUNTRY]: " WHERE || true
  [[ "${WHERE:-}" =~ ^[A-Za-z]{2}$ ]] && COUNTRY=${WHERE^^}
  echo "Connecting"
  if join "$NAME" "$PASSWORD" "$COUNTRY"; then echo "Connected."; exit 0; fi
  echo "That did not work. Check the name and password."
done
