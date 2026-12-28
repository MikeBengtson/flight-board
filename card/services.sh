#!/usr/bin/env bash
# Writes the system services. Run by first-time setup, and again by every update, so changes here reach boards already in use.
set -euo pipefail
cat > /etc/systemd/system/flight-board.service <<'UNIT'
[Unit]
Description=Flight board
After=network.target readsb.service

[Service]
User=flightboard
SupplementaryGroups=video input
WorkingDirectory=/opt/flight-board
RuntimeDirectory=flight-board
RuntimeDirectoryMode=0750
# If the power went during an update, the old version comes back first.
ExecStartPre=-+/bin/sh -c "[ ! -e .updating ] || sh .undo.sh /opt/flight-board"
ExecStartPre=-+/bin/sh -c "TERM=linux setterm --blank 0 --powerdown 0 --cursor off --clear all > /dev/tty1"
ExecStart=/usr/bin/python3 -m board --screen
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/flight-board-power.path <<'UNIT'
[Unit]
Description=Restart or shut down when the flight board's admin page asks

[Path]
PathExists=/run/flight-board/action

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/flight-board-power.service <<'UNIT'
[Unit]
Description=Restart or shut down the Pi for the flight board

[Service]
Type=oneshot
ExecStart=/opt/flight-board/card/power.sh
UNIT
cat > /etc/systemd/system/flight-board-update.service <<'UNIT'
[Unit]
Description=Check for a new flight board version, and install it if updates are on
After=network-online.target flight-board.service
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/opt/flight-board
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 -m board.update
TimeoutStartSec=3600
UNIT
sed -e 's/-m board.update$/-m board.update --now/' -e 's/^Description=.*/Description=Install a new flight board version because the admin page asked/' \
  /etc/systemd/system/flight-board-update.service > /etc/systemd/system/flight-board-update-now.service
cat > /etc/systemd/system/flight-board-update.timer <<'UNIT'
[Unit]
Description=Look for a new flight board version every 15 minutes

[Timer]
OnCalendar=*:0/15
RandomizedDelaySec=2min
AccuracySec=1min

[Install]
WantedBy=timers.target
UNIT
# Linux would otherwise use these dongles as TV receivers. Takes effect at the next start.
mkdir -p /etc/modprobe.d
printf 'blacklist dvb_usb_rtl28xxu\nblacklist rtl2832_sdr\n' > /etc/modprobe.d/flight-board-dongle.conf
systemctl daemon-reload
systemctl enable flight-board flight-board-power.path
[ ! -f /opt/flight-board/.setup-done ] || { systemctl enable flight-board-update.timer; systemctl restart flight-board-update.timer; }   # restarted, so new times count at once
