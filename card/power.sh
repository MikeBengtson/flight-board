#!/bin/sh
# Run as administrator by flight-board-power.service when the admin page asks. Three words are accepted, nothing else.
WANT=$(head -c 20 /run/flight-board/action 2>/dev/null)
rm -f /run/flight-board/action
case "$WANT" in
  restart-pi) systemctl reboot ;;
  shut-down) systemctl poweroff ;;
  update) systemctl start --no-block flight-board-update-now ;;
esac
