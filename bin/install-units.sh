#!/usr/bin/env bash
# Install and update units without starting an unconfigured backup or enabling disabled timers.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$EUID" == 0 && "$PWD" == /opt/borg-toolkit ]] || { echo "Run as root in /opt/borg-toolkit"; exit 1; }
install -m 0644 systemd/*.timer systemd/{backup,borg-supervise,borg-safetest,capacity-forecast,healthcheck,restore-smoke,weekly-check,rclone-mount@,source-mounts}.service /etc/systemd/system/
systemctl daemon-reload
if systemctl is-enabled --quiet borg-web.service; then
  ./install-web.sh
fi
echo "Units installed. Check active timers with systemctl list-timers."
