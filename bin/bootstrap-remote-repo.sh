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
    --backup-user <borgstore> --repo-path </srv/borg/repo> [--pubkey <path>]

Example:
  bootstrap-remote-repo.sh --host 1.2.3.4 --port 22 --ssh-user root --backup-user borgstore --repo-path /srv/borg/repo
EOF
}

HOST=""; PORT="22"; SSH_USER=""; BACKUP_USER="borgstore"; REPO_PATH="/srv/borg/repo"; PUBKEY=""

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

[[ "$BACKUP_USER" =~ ^[a-z_][a-z0-9_-]*$ && "$BACKUP_USER" != root ]] || die "Invalid backup user"
[[ "$SSH_USER" =~ ^[a-z_][a-z0-9_-]*$ && "$HOST" =~ ^[a-zA-Z0-9._-]+$ ]] || die "Invalid host or user"
[[ "$PORT" =~ ^[1-9][0-9]{0,4}$ && "$PORT" -le 65535 ]] || die "Invalid port"
[[ "$REPO_PATH" =~ ^/[a-zA-Z0-9_./-]+$ && "$REPO_PATH" != *..* ]] || die "Invalid repo path"
ssh-keygen -l -f "$PUBKEY" >/dev/null
[[ "$(awk 'END {print NR}' "$PUBKEY")" == 1 ]] || die "Expected one public key"

remote() {
  ssh -p "$PORT" -o StrictHostKeyChecking=accept-new "${SSH_USER}@${HOST}" "$@"
}

remote "apt-get update && apt-get install -y borgbackup openssh-server ca-certificates"
remote "id -u $BACKUP_USER >/dev/null 2>&1 || useradd -m -s /bin/bash $BACKUP_USER"
remote "test \"\$(getent passwd $BACKUP_USER | cut -d: -f6)\" = '/home/$BACKUP_USER'" || die "Use a dedicated backup user"
remote "test ! -e '$REPO_PATH' && install -d -m 700 -o $BACKUP_USER -g \$(id -gn $BACKUP_USER) '$REPO_PATH'" || die "Choose a new repo path"
# Write the key without interpolating its comment into a shell command.
remote "runuser -u $BACKUP_USER -- sh -c 'umask 077; cd /home/$BACKUP_USER && mkdir -p .ssh && cat >> .ssh/authorized_keys'" < "$PUBKEY"

echo "Now add the repo on the runner:"
echo "  repoctl.sh add-ssh ${HOST} ssh://${BACKUP_USER}@${HOST}:${PORT}${REPO_PATH}"
