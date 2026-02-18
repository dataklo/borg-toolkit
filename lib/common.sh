#!/usr/bin/env bash
set -euo pipefail

# Load env if present
CONFIG_DIR="${CONFIG_DIR:-/etc/borg-toolkit}"
STATE_DIR="${STATE_DIR:-/var/lib/borg-toolkit}"

if [[ -f "${CONFIG_DIR}/env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${CONFIG_DIR}/env"
  set +a
fi

die(){ echo "ERROR: $*" >&2; exit 1; }
require_root(){ [[ "$(id -u)" -eq 0 ]] || die "Must run as root (mounts)."; }

valid_name(){
  [[ "$1" =~ ^[a-zA-Z0-9._-]+$ ]] || die "Invalid name: $1"
}

load_conf(){
  local file="$1"
  [[ -f "$file" ]] || die "Missing conf: $file"
  # shellcheck disable=SC1090
  source "$file"
}

reset_repo_conf(){
  unset REPO_NAME REPO_URL TYPE SSH_KEY_PATH WRITE_ONLY
  unset REMOTE MOUNTPOINT SUBDIR OPTIONS RCLONE_REMOTE
}

now_iso(){ date +%Y-%m-%dT%H:%M:%S; }

append_only_args(){
  if [[ "${APPEND_ONLY:-0}" == "1" ]]; then
    echo "--append-only"
  fi
}

configure_repo_access(){
  unset BORG_RSH
  if [[ "${TYPE:-}" == "ssh" && -n "${SSH_KEY_PATH:-}" ]]; then
    [[ -f "${SSH_KEY_PATH}" ]] || die "SSH key not found: ${SSH_KEY_PATH}"
    BORG_RSH="ssh -i ${SSH_KEY_PATH} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o BatchMode=yes -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no"
    export BORG_RSH
  fi
}

repo_write_only(){
  [[ "${WRITE_ONLY:-0}" == "1" ]]
}
