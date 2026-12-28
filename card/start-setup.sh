#!/bin/sh
# Run by install.sh with the word "here" when the board is already copied. Otherwise it
# runs as administrator early in each start, and does its work only until setup is under way.
# Copies the board onto the Pi and starts a setup service, which keeps trying after a power cut or lost network until everything is installed.
set -e
[ ! -e /opt/flight-board/.setup-done ] || exit 0
[ ! -e /etc/systemd/system/multi-user.target.wants/flight-board-setup.service ] || exit 0
if [ "${1:-}" != here ]; then
  mkdir -p /opt/flight-board
  cp -r /boot/firmware/flight-board/. /opt/flight-board/
fi
chmod +x /opt/flight-board/*.sh /opt/flight-board/card/*.sh
cat > /etc/systemd/system/flight-board-setup.service <<'UNIT'
[Unit]
Description=Flight board first-time setup
# Not after the network: the web page must be up at once. The accounts must be made first, though.
After=cloud-init.service cloud-init-network.service
ConditionPathExists=!/opt/flight-board/.setup-done

[Service]
ExecStart=/opt/flight-board/card/setup.sh
Restart=on-failure
RestartSec=30

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable flight-board-setup
systemctl start --no-block flight-board-setup
