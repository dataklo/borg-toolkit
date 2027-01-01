#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$SCRIPT_DIR"
[[ "$EUID" == 0 ]] || { echo "Run as root"; exit 1; }
[[ "$PWD" == /opt/borg-toolkit ]] || { echo "Install the checkout under /opt/borg-toolkit first"; exit 1; }
web=0
if [[ "${1:-}" == --web ]]; then web=1; fi
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
if [[ -f /etc/os-release ]] && grep -qx 'ID=ubuntu' /etc/os-release && ! apt-cache show borgbackup >/dev/null 2>&1; then
  echo "Aktiviere Ubuntu Universe für BorgBackup."
  apt-get install -y software-properties-common
  add-apt-repository --no-update -y universe
  apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
fi
apt-get install -y iproute2 hostname mount passwd procps gawk findutils git borgbackup rclone cifs-utils nfs-common fuse3 curl ca-certificates openssh-client util-linux coreutils python3 python3-cryptography

python3 -B web/protection.py
umask 077
install -d -m 0700 /etc/borg-toolkit
install -d -m 0700 /etc/borg-toolkit/creds
install -d -m 0755 /etc/borg-toolkit/repos.d
install -d -m 0755 /etc/borg-toolkit/sources.d
install -d -m 0755 /etc/borg-toolkit/hooks/pre.d
install -d -m 0755 /etc/borg-toolkit/hooks/post.d
[[ -d /var/lib/borg-toolkit ]] || install -d -m 0700 /var/lib/borg-toolkit
[[ -d /mnt/src ]] || install -d -m 0755 /mnt/src
[[ -d /mnt/repo ]] || install -d -m 0755 /mnt/repo
[[ -d /mnt/daten ]] || install -d -m 0755 /mnt/daten

# env example
if [[ ! -f /etc/borg-toolkit/env ]]; then
  python3 - <<'PY_ENV'
from pathlib import Path
import secrets
with Path("/etc/borg-toolkit/env").open("x") as stream:
    stream.write(Path("env.example").read_text().replace("change-me-to-a-strong-passphrase", secrets.token_urlsafe(36)))
PY_ENV
  sha256sum /etc/borg-toolkit/env > /var/lib/borg-toolkit/fresh-env.sha256
  echo "Neue Borg-Passphrase in /etc/borg-toolkit/env erzeugt. Bitte vor der ersten Sicherung offline verwahren."
fi

source lib/common.sh
require_borg

# Optional interactive Telegram setup in installer
if [[ "$web" == 0 && -t 0 && -z "${TG_BOT_TOKEN:-}" ]]; then
  read -rsp "Telegram Bot Token eintragen (leer = überspringen): " tg_token || true
  if [[ -n "${tg_token:-}" ]]; then
    update_fields /etc/borg-toolkit/env "TG_BOT_TOKEN=$tg_token"
    TG_BOT_TOKEN="$tg_token"
  fi
fi

if [[ "$web" == 0 && -t 0 && -z "${TG_CHAT_IDS:-}" && -n "${TG_BOT_TOKEN:-}" ]]; then
  read -rp "Telegram Chat IDs (kommagetrennt, leer = überspringen): " tg_chat_ids || true
  if [[ -n "${tg_chat_ids:-}" ]]; then
    update_fields /etc/borg-toolkit/env "TG_CHAT_IDS=$tg_chat_ids"
    TG_CHAT_IDS="$tg_chat_ids"
  fi
fi

if [[ "$web" == 0 && -t 0 && -z "${NTFY_TOPIC:-}" ]]; then
  read -rp "ntfy Topic eintragen (leer = überspringen): " ntfy_topic || true
  if [[ -n "${ntfy_topic:-}" ]]; then
    update_fields /etc/borg-toolkit/env "NTFY_TOPIC=$ntfy_topic"
    NTFY_TOPIC="$ntfy_topic"
  fi
fi

if [[ "$web" == 0 && -t 0 && -z "${NTFY_SERVER:-}" && -n "${NTFY_TOPIC:-}" ]]; then
  read -rp "ntfy Server (Default: https://ntfy.sh): " ntfy_server || true
  ntfy_server="${ntfy_server:-https://ntfy.sh}"
  update_fields /etc/borg-toolkit/env "NTFY_SERVER=$ntfy_server"
  NTFY_SERVER="$ntfy_server"
fi

# Optional default NFS source mounted to /mnt/daten
if [[ "$web" == 0 && -t 0 && -z "${DATA_NFS_REMOTE:-}" ]]; then
  read -rp "NFS Quelle für /mnt/daten (z.B. 10.0.0.30:/export/daten, leer = überspringen): " input_nfs || true
  if [[ -n "${input_nfs:-}" ]]; then
    update_fields /etc/borg-toolkit/env "DATA_NFS_REMOTE=$input_nfs"
    DATA_NFS_REMOTE="$input_nfs"
  fi
fi

if [[ -n "${DATA_NFS_REMOTE:-}" && ! -e "$CONFIG_DIR/sources.d/daten_nfs.conf" ]]; then
  bin/sourcectl.sh add-nfs daten_nfs "$DATA_NFS_REMOTE" /mnt/daten "${DATA_NFS_OPTS:-defaults}"
fi

if (( web )) && [[ ! -e "$CONFIG_DIR/web-setup.enabled" ]]; then
  printf '%s\n' /srv /mnt /media >"$CONFIG_DIR/web-setup.enabled"
  echo "Webzugang darf neue Quellen und Ziele nach Passwortbestätigung freigeben."
fi
bin/install-units.sh
source lib/notify.sh
notify_send "Borg Toolkit auf $(hostname -s) installiert. Bitte Sicherung und Timer prüfen."
echo "Install complete. Existing timer settings preserved."
echo "After checking the first backup and restore, enable the timers as described in README.md."
if (( web )); then
  if ! systemctl is-enabled --quiet borg-web.service; then ./install-web.sh; fi
else
  echo "Configure /etc/borg-toolkit/env, add sources and repos, then run bin/doctor.sh."
  echo "Optional dashboard: ./install-web.sh"
fi
