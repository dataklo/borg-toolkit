#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

BRANCH="${1:-}"
if [[ -n "$BRANCH" ]]; then
  git checkout "$BRANCH"
fi

echo "Pull latest changes ..."
if ! git pull --rebase; then
  echo "Initiales Update fehlgeschlagen."
  read -r -p "Update erneut versuchen? [y/N]: " retry_ans
  case "${retry_ans,,}" in
    y|yes) git pull --rebase ;;
    *) echo "Update abgebrochen."; exit 1 ;;
  esac
fi

install -m 0644 systemd/backup.service /etc/systemd/system/backup.service
install -m 0644 systemd/backup.timer /etc/systemd/system/backup.timer
install -m 0644 systemd/healthcheck.service /etc/systemd/system/healthcheck.service
install -m 0644 systemd/healthcheck.timer /etc/systemd/system/healthcheck.timer
install -m 0644 systemd/weekly-check.service /etc/systemd/system/weekly-check.service
install -m 0644 systemd/weekly-check.timer /etc/systemd/system/weekly-check.timer
install -m 0644 systemd/rclone-mount@.service /etc/systemd/system/rclone-mount@.service
install -m 0644 systemd/restore-smoke.service /etc/systemd/system/restore-smoke.service
install -m 0644 systemd/restore-smoke.timer /etc/systemd/system/restore-smoke.timer
install -m 0644 systemd/capacity-forecast.service /etc/systemd/system/capacity-forecast.service
install -m 0644 systemd/capacity-forecast.timer /etc/systemd/system/capacity-forecast.timer

systemctl daemon-reload
systemctl restart backup.timer healthcheck.timer weekly-check.timer restore-smoke.timer capacity-forecast.timer || true

echo "Update complete."
