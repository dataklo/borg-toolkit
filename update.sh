#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

git pull --rebase

cp -f systemd/backup.service /etc/systemd/system/
cp -f systemd/backup.timer /etc/systemd/system/
cp -f systemd/healthcheck.service /etc/systemd/system/
cp -f systemd/healthcheck.timer /etc/systemd/system/
cp -f systemd/weekly-check.service /etc/systemd/system/
cp -f systemd/weekly-check.timer /etc/systemd/system/
cp -f systemd/rclone-mount@.service /etc/systemd/system/

systemctl daemon-reload
systemctl restart backup.timer healthcheck.timer weekly-check.timer || true

echo "Update complete."
