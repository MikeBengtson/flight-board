#!/usr/bin/env bash
# Gives the Pi its name on the network:  rename.sh NAME
set -euo pipefail
NAME=$(printf '%s' "$1" | tr '[:upper:] _' '[:lower:]--' | tr -cd 'a-z0-9-' | sed 's/^-*//; s/-*$//' | cut -c1-63)
[ -n "$NAME" ] || { echo "That name can't be used. Keeping $(hostname)."; exit 0; }
[ "$NAME" != "$(hostname)" ] || exit 0
OLD=$(hostname)
hostnamectl set-hostname "$NAME" 2>/dev/null || { echo "$NAME" > /etc/hostname; hostname "$NAME"; }
if grep -q "^127.0.1.1" /etc/hosts; then sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$NAME/" /etc/hosts; else printf '127.0.1.1\t%s\n' "$NAME" >> /etc/hosts; fi
# Otherwise Raspberry Pi OS would put the old name back at the next start.
[ ! -d /etc/cloud/cloud.cfg.d ] || echo "preserve_hostname: true" > /etc/cloud/cloud.cfg.d/99-flight-board-name.cfg
systemctl try-restart avahi-daemon 2>/dev/null || true
echo "This Pi was called $OLD and is now $NAME."
