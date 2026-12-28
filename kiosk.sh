#!/usr/bin/env bash
# Opens the board full screen once it is ready. Started by the desktop at login.
cd "$(dirname "$0")" || exit 1
PORT=$(python3 -c 'from board.__main__ import *; print(load_config(ROOT / "config.toml")["server"]["port"])')
URL="http://127.0.0.1:$PORT/"
until curl -fs -o /dev/null "$URL"; do sleep 1; done
BROWSER=$(command -v chromium || command -v chromium-browser)
exec "$BROWSER" --kiosk --noerrdialogs --disable-infobars --no-first-run --password-store=basic \
  --user-data-dir="$HOME/.config/flight-board-browser" "$URL"
