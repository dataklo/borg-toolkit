#!/usr/bin/env bash
set -euo pipefail
# Bootstrap a blank Ubuntu host to become an SSH borg repository target

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

usage(){
  cat <<EOF
Usage:
  bootstrap-remote-repo.sh --host <ip/host> [--port 22] --ssh-user <root|user> \
    --backup-user <backup> --repo-path </srv/borg/repo> [--pubkey <path>]

Example:
  bootstrap-remote-repo.sh --host 1.2.3.4 --port 22 --ssh-user root --backup-user backup --repo-path /srv/borg/repo
EOF
}

HOST=""; PORT="22"; SSH_USER=""; BACKUP_USER="backup"; REPO_PATH="/srv/borg/repo"; PUBKEY=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host) HOST="$2"; shift 2;;
    --port) PORT="$2"; shift 2;;
    --ssh-user) SSH_USER="$2"; shift 2;;
    --backup-user) BACKUP_USER="$2"; shift 2;;
    --repo-path) REPO_PATH="$2"; shift 2;;
    --pubkey) PUBKEY="$2"; shift 2;;
    *) usage; exit 1;;
  esac
done

[[ -n "$HOST" && -n "$SSH_USER" ]] || { usage; exit 1; }

if [[ -z "$PUBKEY" ]]; then
  # default to root's key
  if [[ -f /root/.ssh/id_ed25519.pub ]]; then PUBKEY=/root/.ssh/id_ed25519.pub
  elif [[ -f /root/.ssh/id_rsa.pub ]]; then PUBKEY=/root/.ssh/id_rsa.pub
  else die "No public key found. Provide --pubkey"; fi
fi

PUB="$(cat "$PUBKEY")"

remote() {
  ssh -p "$PORT" -o StrictHostKeyChecking=accept-new "${SSH_USER}@${HOST}" "$@"
}

echo "==> Installing minimal packages on remote (optional)..."
remote "apt-get update && apt-get install -y openssh-server ca-certificates" >/dev/null

echo "==> Creating user ${BACKUP_USER} and repo path ${REPO_PATH}"
remote "id -u ${BACKUP_USER} >/dev/null 2>&1 || useradd -m -s /bin/bash ${BACKUP_USER}"
remote "mkdir -p '${REPO_PATH}' && chown -R ${BACKUP_USER}:${BACKUP_USER} '$(dirname "$REPO_PATH")'"

echo "==> Authorizing SSH key for ${BACKUP_USER}"
remote "install -d -m 700 -o ${BACKUP_USER} -g ${BACKUP_USER} /home/${BACKUP_USER}/.ssh"
remote "bash -lc 'echo \"$PUB\" >> /home/${BACKUP_USER}/.ssh/authorized_keys && chown ${BACKUP_USER}:${BACKUP_USER} /home/${BACKUP_USER}/.ssh/authorized_keys && chmod 600 /home/${BACKUP_USER}/.ssh/authorized_keys'"

echo "DONE."
echo "Now add repo on runner, e.g.:"
echo "  repoctl.sh add-ssh ${HOST} \"ssh://${BACKUP_USER}@${HOST}/./${REPO_PATH}\""
