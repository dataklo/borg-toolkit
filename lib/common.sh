#!/usr/bin/env bash
set -euo pipefail
# Keep generated Python caches out of the root-owned program tree.
export PYTHONDONTWRITEBYTECODE=1

umask 077

# Load env if present
CONFIG_DIR="${CONFIG_DIR:-/etc/borg-toolkit}"
STATE_DIR="${STATE_DIR:-/var/lib/borg-toolkit}"

if [[ -f "${CONFIG_DIR}/env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${CONFIG_DIR}/env"
  set +a
fi

if [[ -f "$STATE_DIR/recovered-keys" && -z "${BORG_KEYS_DIR:-}" ]]; then
  export BORG_KEYS_DIR="$STATE_DIR/keys"
fi

die(){ echo "ERROR: $*" >&2; exit 1; }
require_root(){ [[ "$(id -u)" -eq 0 ]] || die "Must run as root (mounts)."; }

require_cmd(){
  command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"
}

valid_name(){
  [[ "$1" =~ ^[a-zA-Z0-9_][a-zA-Z0-9._-]*$ ]] || die "Invalid name: $1"
}

# Keep an administrator's default separate from the current target's environment.
default_remote_path="${BORG_REMOTE_PATH:-}"

load_conf(){
  local file="$1"
  [[ -f "$file" ]] || die "Missing conf: $file"
  # Optional settings from a previous target must never leak to the next.
  unset BORG_REMOTE_PATH
  unset REPO_NAME REPO_URL TYPE SSH_KEY_PATH WRITE_ONLY REPO_CAPACITY_BYTES REPO_CAPACITY_GB
  unset MOUNTPOINT REMOTE SUBDIR OPTIONS CREDENTIALS RCLONE_REMOTE RCLONE_OPTS SOURCE_NAME
  # shellcheck disable=SC1090
  source "$file"
  repo_remote_path="${BORG_REMOTE_PATH:-}"
}

now_iso(){ date +%Y-%m-%dT%H:%M:%S; }

is_rsyncnet_host(){
  [[ "${1,,}" =~ ^([a-z0-9][a-z0-9-]*\.)+rsync\.net\.?$ ]]
}

is_rsyncnet_repo(){
  [[ "${TYPE:-}" == ssh ]] || return 1
  # Only inspect the host, never the username or path. Also handle user@host:path.
  local host="${REPO_URL#ssh://}"
  host="${host%%/*}"
  host="${host%%:*}"
  is_rsyncnet_host "${host##*@}"
}

configure_repo_access(){
  unset BORG_RSH BORG_REMOTE_PATH
  if [[ "${TYPE:-}" == ssh ]]; then
    # Borg's equivalent of --remote-path applies to every command and child process.
    if [[ -n "${repo_remote_path:-}" ]]; then
      export BORG_REMOTE_PATH="$repo_remote_path"
    elif is_rsyncnet_repo; then
      export BORG_REMOTE_PATH=borg14
    elif [[ -n "$default_remote_path" ]]; then
      export BORG_REMOTE_PATH="$default_remote_path"
    fi
    BORG_RSH="ssh -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o StrictHostKeyChecking=accept-new -o BatchMode=yes -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no"
    # Borg parses BORG_RSH with shlex.split, preserving quoted key paths.
    # shellcheck disable=SC2089
    if [[ -n "${SSH_KEY_PATH:-}" ]]; then
      [[ -f "$SSH_KEY_PATH" && "$SSH_KEY_PATH" != *"'"* ]] || die "Invalid SSH key path: $SSH_KEY_PATH"
      if is_rsyncnet_repo && [[ -f "$SSH_KEY_PATH.known_hosts" ]]; then
        BORG_RSH="${BORG_RSH/StrictHostKeyChecking=accept-new/StrictHostKeyChecking=yes}"
        BORG_RSH+=" -F /dev/null -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile='$SSH_KEY_PATH.known_hosts' -o UpdateHostKeys=no"
      fi
      BORG_RSH+=" -i '$SSH_KEY_PATH' -o IdentitiesOnly=yes"
    fi
    # shellcheck disable=SC2090
    export BORG_RSH
  fi
}

repo_write_only(){
  [[ "${WRITE_ONLY:-0}" == "1" || "${APPEND_ONLY:-0}" == "1" ]]
}

export CONFIG_DIR STATE_DIR WEB_SETTINGS_DIR
TOOLKIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Dashboard failures must never prevent an archive from being created.
journal(){
  python3 "$TOOLKIT_DIR/web/state.py" "$@" || echo "WARN: Dashboard event $1 failed" >&2
}

sync_dashboard(){
  local names=() cfg
  for cfg in "$CONFIG_DIR"/repos.d/*.conf; do
    [[ -f "$cfg" ]] || continue
    names+=("$(basename "$cfg" .conf)")
  done
  # Store a point-in-time timer reading. The web service has no system bus access.
  local timer=unknown next=0 props line
  if [[ -d /run/systemd/system ]] && props="$(LC_ALL=C systemctl show backup.timer \
      -p ActiveState -p NextElapseUSecRealtime 2>/dev/null)"; then
    while IFS= read -r line; do
      case "$line" in
        ActiveState=active) timer=active ;;
        ActiveState=*) timer=inactive ;;
        NextElapseUSecRealtime=?*) next="$(LC_ALL=C date -d "${line#*=}" +%s 2>/dev/null || echo 0)" ;;
      esac
    done <<< "$props"
  fi
  local monitor=unknown
  if [[ -d /run/systemd/system ]]; then
    monitor=inactive
    if systemctl is-active --quiet borg-supervise.timer; then monitor=active; fi
  fi
  SUPERVISION_STATUS=$monitor journal sync "$timer" "$next" "${COMPRESSION:-zstd,3}" "${REPO_PARALLEL_JOBS:-1}" "${HEALTH_MAX_AGE_HOURS:-26}" "${names[@]}"
}

load_preferences(){
  local key value
  while IFS='=' read -r key value; do
    case "$key" in
      compression) COMPRESSION="$value" ;;
      jobs) REPO_PARALLEL_JOBS="$value" ;;
      hours) HEALTH_MAX_AGE_HOURS="$value" ;;
      load) export REPO_LOAD_PERCENT="$value" ;;
      stagger) export REPO_STAGGER_MIN="$value" ;;
    esac
  done < <(journal preferences)
}

require_borg(){
  local version
  version="$(borg --version)"
  [[ "$version" =~ ^borg\ 1\.([2-9]|[1-9][0-9]+)\. ]] || die "Borg 1.2–1.x required, got $version"
}

mount_repo(){
  timeout --kill-after=15s 150s "$TOOLKIT_DIR/bin/mountctl.sh" mount-repo "$(basename "$1" .conf)"
}

# Config files are sourced by root. Always quote values as literal Bash words.
write_fields(){
  local field
  for field in "$@"; do
    [[ "$field" =~ ^[A-Z][A-Z0-9_]*= ]] || die "Invalid assignment"
    printf '%s=%q\n' "${field%%=*}" "${field#*=}"
  done
}

update_fields(){
  local file=$1 field key tmp
  shift
  tmp="$(mktemp "$file.tmp.XXXXXXXX")"
  cp "$file" "$tmp"
  for field in "$@"; do
    [[ "$field" =~ ^[A-Z][A-Z0-9_]*= ]] || die "Invalid assignment"
    key="${field%%=*}"
    sed -i "/^${key}=/d" "$tmp"
    printf '\n' >> "$tmp"
    write_fields "$field" >> "$tmp"
  done
  mv "$tmp" "$file"
}

maintenance_lock(){
  mkdir -p "$STATE_DIR"
  exec 9>>"$STATE_DIR/backup.lock"
  chmod 644 "$STATE_DIR/backup.lock"
  if ! flock -w 600 9; then
    notify_send "⚠️ $(basename "$0"): laufendes Backup oder Wartung auf $(hostname -s)"
    die "Backup or maintenance still running"
  fi
}

# Record only pass/fail and time. Detailed Borg errors remain on the host.
record_check(){
  local check=$1 rc=$2
  if (( rc == 0 )); then
    journal check "$check" ok
  else
    journal check "$check" error
  fi
}
