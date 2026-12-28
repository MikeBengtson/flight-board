#!/usr/bin/env bash
# First-time setup, run by flight-board-setup.service. Safe to run again: finished steps are skipped.
# Watch it with:   journalctl -fu flight-board-setup
set -euo pipefail
cd /opt/flight-board
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -o DPkg::Lock::Timeout=900 -o Acquire::Retries=5)

say() {
  echo "$*"
  echo "$*" > /run/flight-board-setup   # shown on the admin page
  # Once the board can draw on the screen, leave the screen to it.
  [ -f .board-done ] || printf '\033[2J\033[H\n\n   Setting up your flight board\n\n   %s\n\n   %s\n' "$*" "$(cat /run/flight-board/phone 2>/dev/null)" > /dev/tty1 2>/dev/null || true
}
trap 'say "Something went wrong. Trying again in 30 seconds. Check the network cable."' ERR

# The board needs no login on the screen. This also hides the "create a user" question that
# Raspberry Pi OS asks when no user was chosen while writing the card.
systemctl disable --now getty@tty1 userconfig 2>/dev/null || true
chvt 1 2>/dev/null || true

id flightboard >/dev/null 2>&1 || useradd --system --home-dir /opt/flight-board --shell /usr/sbin/nologin flightboard
chown -R flightboard: /opt/flight-board

# The web page starts first, before anything is downloaded, so a phone can follow along and set the
# location. It needs only the Python that comes with Raspberry Pi OS. The screen joins in after step 1.
bash card/services.sh
systemctl start flight-board flight-board-power.path
for _ in $(seq 40); do [ -s /run/flight-board/phone ] && break; sleep 1; done

TEXT=/boot/firmware/flight-board.txt
NAME=$({ grep -iE '^[[:space:]]*board_name[[:space:]]*=' "$TEXT" 2>/dev/null || true; } | head -1 | tr -d '\r' | sed -E 's/^[^=]*=//; s/#.*//; s/^[[:space:]]+//; s/[[:space:]]+$//')
# Nobody is asked for a name here. One from flight-board.txt is used, or flightpi if the Pi still has the standard one.
if [ -n "$NAME" ]; then bash card/rename.sh "$NAME"; elif [ "$(hostname)" = raspberrypi ]; then bash card/rename.sh flightpi; fi

WAIT="Waiting for the internet. Plug in a network cable, or put your Wi-Fi in flight-board.txt."
online() { curl -fsS -m 10 -o /dev/null https://github.com 2>/dev/null || curl -fsS -m 10 -o /dev/null http://deb.debian.org 2>/dev/null; }
say "$WAIT"
for _ in $(seq 6); do online && break; sleep 5; done   # a cable needs a moment
until online; do
  SCREEN=; [ -f .board-done ] || SCREEN=/dev/tty1   # a keyboard at the display can answer until the board draws there
  bash card/network.sh "$SCREEN" || true
  say "$WAIT"
  sleep 5
done
say "Connected. Setting the clock."
# A Pi has no clock of its own, and downloads fail until the time is right.
for _ in $(seq 60); do
  [ "$(timedatectl show -p NTPSynchronized --value)" = yes ] && break
  sleep 5
done

if [ ! -f .from-repo ]; then
  # The card brings a copy so that the web page is up at once. What gets installed is the published version, by the same
  # installer that people run on a Pi of their own. If that can't be reached, the copy is used and updates itself later.
  say "Getting the newest version."
  FROM=$(python3 -c 'from board.__main__ import *; print(load_config(ROOT / "config.toml")["updates"]["from"])')
  GET=$(mktemp)
  if curl -fsSL --retry 3 -o "$GET" "$FROM/install.sh" && FLIGHT_BOARD_FROM="$FROM" FLIGHT_BOARD_SETUP=1 bash "$GET" </dev/null; then
    echo "Installed version $(cat VERSION) from $FROM"
    echo "$FROM" > .from-repo
    systemctl restart flight-board
    exec bash card/setup.sh   # carry on with the setup that came with it
  fi
  echo "Could not install from $FROM. Using version $(cat VERSION) from the card."
  echo "card" > .from-repo
fi

if [ ! -f .board-done ]; then
  say "Step 1: installing the display. This takes a few minutes."
  "${APT[@]}" update
  "${APT[@]}" install python3 python3-pil curl wget
  touch .board-done
  systemctl restart flight-board
fi

# A receiver that somebody already has needs no software here. One that already runs on this Pi must be left alone.
[ -f .receiver-done ] || [ -f .radio-begun ] || bash card/receiver.sh
FEEDER=$(python3 -c 'from board.__main__ import *; print(load_config(ROOT / "config.toml")["data"].get("feeder") or "")')
if [ -n "$FEEDER" ]; then
  say "Using the receiver that you already have."
elif [ ! -f .receiver-done ]; then
  touch .radio-begun
  # The board shows "No aircraft data" until this finishes.
  say "Step 2: installing the antenna software."
  SCRIPT=$(mktemp)
  curl -fsSL --retry 5 -o "$SCRIPT" https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh
  bash "$SCRIPT" </dev/null
  rm -f "$SCRIPT"
  command -v readsb >/dev/null
  readsb-gain auto || true
  LOCATION=$(python3 -c 'from board.__main__ import *; l = load_config(ROOT / "config.toml")["location"]; print(l["lat"], l["lon"]) if l["lat"] is not None else None')
  # shellcheck disable=SC2086
  [ -z "$LOCATION" ] || readsb-set-location $LOCATION || true
  touch .receiver-done
fi

touch .setup-done
systemctl disable flight-board-setup
systemctl enable flight-board-update.timer   # from now on the board keeps itself up to date
if [ -n "$FEEDER" ]; then
  systemctl start flight-board-update.timer
  systemctl restart flight-board
  echo "Setup finished."
  exit 0
fi
echo "Setup finished. Restarting once so the antenna is picked up."
systemctl reboot
