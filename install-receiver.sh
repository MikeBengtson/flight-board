#!/usr/bin/env bash
# Installs readsb, the program that turns the RTL-SDR's radio signal into aircraft data.
# It downloads and runs wiedehopf's installer: https://github.com/wiedehopf/adsb-scripts
set -euo pipefail
cd "$(dirname "$0")"
SCRIPT=$(mktemp)
trap 'rm -f "$SCRIPT"' EXIT
curl -fsSL -o "$SCRIPT" https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh
echo "Downloaded the readsb installer. It runs as administrator."
read -rp "Run it now? [y/N] " OK
[[ "$OK" =~ ^[Yy] ]] || { echo "Nothing was installed."; exit 0; }
sudo bash "$SCRIPT"
read -r LAT LON < <(python3 -c 'from board.__main__ import *; l = load_config(ROOT / "config.toml")["location"]; print(l["lat"], l["lon"])')
[ "$LAT" = None ] || sudo readsb-set-location "$LAT" "$LON"
sudo readsb-gain auto
echo
[ ! -f .setup-done ] || sudo touch .receiver-done
echo "Done. Restart now:  sudo reboot"
echo "Then check it with: python3 tools/antenna_test.py --check"
