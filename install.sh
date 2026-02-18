#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

apt-get update
apt-get install -y borgbackup rclone cifs-utils nfs-common fuse3 curl ca-certificates openssh-client util-linux coreutils python3

install -d -m 0755 /etc/borg-toolkit
install -d -m 0700 /etc/borg-toolkit/creds
install -d -m 0755 /etc/borg-toolkit/repos.d
install -d -m 0755 /etc/borg-toolkit/sources.d
install -d -m 0755 /etc/borg-toolkit/hooks/pre.d
install -d -m 0755 /etc/borg-toolkit/hooks/post.d
install -d -m 0755 /var/lib/borg-toolkit
install -d -m 0755 /mnt/src
install -d -m 0755 /mnt/repo
install -d -m 0755 /mnt/daten

# env example
if [[ ! -f /etc/borg-toolkit/env ]]; then
  cp -n "${SCRIPT_DIR}/env.example" /etc/borg-toolkit/env
  chmod 600 /etc/borg-toolkit/env
fi

# shellcheck disable=SC1091
source /etc/borg-toolkit/env

# Optional interactive Telegram setup in installer
if [[ -t 0 && -z "${TG_BOT_TOKEN:-}" ]]; then
  read -rp "Telegram Bot Token eintragen (leer = überspringen): " tg_token || true
  if [[ -n "${tg_token:-}" ]]; then
    sed -i "s|^TG_BOT_TOKEN=.*$|TG_BOT_TOKEN=\"${tg_token}\"|" /etc/borg-toolkit/env
    TG_BOT_TOKEN="$tg_token"
  fi
fi

if [[ -t 0 && -z "${TG_CHAT_IDS:-}" && -n "${TG_BOT_TOKEN:-}" ]]; then
  read -rp "Telegram Chat IDs (kommagetrennt, leer = überspringen): " tg_chat_ids || true
  if [[ -n "${tg_chat_ids:-}" ]]; then
    sed -i "s|^TG_CHAT_IDS=.*$|TG_CHAT_IDS=\"${tg_chat_ids}\"|" /etc/borg-toolkit/env
    TG_CHAT_IDS="$tg_chat_ids"
  fi
fi

if [[ -t 0 && -z "${NTFY_TOPIC:-}" ]]; then
  read -rp "ntfy Topic eintragen (leer = überspringen): " ntfy_topic || true
  if [[ -n "${ntfy_topic:-}" ]]; then
    sed -i "s|^NTFY_TOPIC=.*$|NTFY_TOPIC=\"${ntfy_topic}\"|" /etc/borg-toolkit/env
    NTFY_TOPIC="$ntfy_topic"
  fi
fi

if [[ -t 0 && -z "${NTFY_SERVER:-}" && -n "${NTFY_TOPIC:-}" ]]; then
  read -rp "ntfy Server (Default: https://ntfy.sh): " ntfy_server || true
  ntfy_server="${ntfy_server:-https://ntfy.sh}"
  sed -i "s|^NTFY_SERVER=.*$|NTFY_SERVER=\"${ntfy_server}\"|" /etc/borg-toolkit/env
  NTFY_SERVER="$ntfy_server"
fi

# Optional default NFS source mounted to /mnt/daten
if [[ -t 0 && -z "${DATA_NFS_REMOTE:-}" ]]; then
  read -rp "NFS Quelle für /mnt/daten (z.B. 10.0.0.30:/export/daten, leer = überspringen): " input_nfs || true
  if [[ -n "${input_nfs:-}" ]]; then
    sed -i "s|^DATA_NFS_REMOTE=.*$|DATA_NFS_REMOTE=\"${input_nfs}\"|" /etc/borg-toolkit/env
    DATA_NFS_REMOTE="$input_nfs"
  fi
fi

if [[ -n "${DATA_NFS_REMOTE:-}" ]]; then
  cat > /etc/borg-toolkit/sources.d/daten_nfs.conf <<CFG
SOURCE_NAME="daten_nfs"
TYPE="nfs"
REMOTE="${DATA_NFS_REMOTE}"
MOUNTPOINT="/mnt/daten"
OPTIONS="${DATA_NFS_OPTS:-defaults}"
CFG
  echo "Created NFS source config: /etc/borg-toolkit/sources.d/daten_nfs.conf"
fi

# install scripts to /opt (assumes repo is cloned there)
# systemd
cp -f systemd/backup.service /etc/systemd/system/
cp -f systemd/backup.timer /etc/systemd/system/
cp -f systemd/healthcheck.service /etc/systemd/system/
cp -f systemd/healthcheck.timer /etc/systemd/system/
cp -f systemd/weekly-check.service /etc/systemd/system/
cp -f systemd/weekly-check.timer /etc/systemd/system/
cp -f systemd/rclone-mount@.service /etc/systemd/system/
cp -f systemd/restore-smoke.service /etc/systemd/system/
cp -f systemd/restore-smoke.timer /etc/systemd/system/
cp -f systemd/capacity-forecast.service /etc/systemd/system/
cp -f systemd/capacity-forecast.timer /etc/systemd/system/
cp -f systemd/source-mounts.service /etc/systemd/system/

systemctl daemon-reload
systemctl enable --now backup.timer
systemctl enable --now healthcheck.timer
systemctl enable --now weekly-check.timer
systemctl enable --now restore-smoke.timer
systemctl enable --now capacity-forecast.timer
systemctl enable --now source-mounts.service

# Optional telegram test message when fully configured
if [[ -n "${TG_BOT_TOKEN:-}" && -n "${TG_CHAT_IDS:-}" ]]; then
  IFS=',' read -r -a ids <<< "${TG_CHAT_IDS}"
  for chat_id in "${ids[@]}"; do
    chat_id="$(echo "$chat_id" | xargs)"
    [[ -z "$chat_id" ]] && continue
    curl -fsS -m 10 \
      -d "chat_id=${chat_id}" \
      --data-urlencode "text=✅ borg-toolkit install: Telegram Alarmierung aktiv" \
      "https://api.telegram.org/bot${TG_BOT_TOKEN}/sendMessage" >/dev/null || true
  done
fi

if [[ -n "${NTFY_TOPIC:-}" ]]; then
  ntfy_server="${NTFY_SERVER:-https://ntfy.sh}"
  ntfy_url="${ntfy_server%/}/${NTFY_TOPIC}"
  curl -fsS -m 10 -X POST --data-binary "✅ borg-toolkit install: ntfy Alarmierung aktiv" "$ntfy_url" >/dev/null || true
fi

echo "Install complete."
echo "Next: edit /etc/borg-toolkit/env and add repo targets via bin/repoctl.sh"
