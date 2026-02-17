#!/usr/bin/env bash
set -euo pipefail
# Mount/unmount sources and repos

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

CMD="${1:-}"; shift || true
require_root

SOURCES_DIR="${CONFIG_DIR}/sources.d"
REPOS_DIR="${CONFIG_DIR}/repos.d"

is_mounted(){ mountpoint -q "$1"; }

sanitize_mount_opts(){
  local opts="${1:-defaults}" out=() IFS=',' item
  for item in $opts; do
    item="${item// /}"
    case "$item" in
      ""|nofail|_netdev|x-systemd.automount|x-systemd.device-timeout=*|x-systemd.mount-timeout=*)
        ;;
      *) out+=("$item") ;;
    esac
  done
  if [[ ${#out[@]} -eq 0 ]]; then
    echo "defaults"
  else
    local joined
    joined="$(IFS=,; echo "${out[*]}")"
    echo "$joined"
  fi
}

mount_nfs(){
  local remote="$1" mp="$2" opts_raw="$3" opts
  opts="$(sanitize_mount_opts "$opts_raw")"
  mkdir -p "$mp"
  if is_mounted "$mp"; then return 0; fi
  mount -t nfs "$remote" "$mp" -o "$opts"
}

mount_smb(){
  local remote="$1" mp="$2" cred="$3" opts_raw="$4" opts
  opts="$(sanitize_mount_opts "$opts_raw")"
  mkdir -p "$mp"
  if is_mounted "$mp"; then return 0; fi
  mount -t cifs "$remote" "$mp" -o "credentials=${cred},${opts}"
}
umount_mp(){
  local mp="$1"
  if is_mounted "$mp"; then umount "$mp"; fi
}

case "$CMD" in
  mount-all)
    shopt -s nullglob
    for cfg in "$SOURCES_DIR/"*.conf; do
      load_conf "$cfg"
      case "${TYPE:-}" in
        smb) mount_smb "$REMOTE" "$MOUNTPOINT" "$CREDENTIALS" "$OPTIONS" ;;
        nfs) mount_nfs "$REMOTE" "$MOUNTPOINT" "$OPTIONS" ;;
        *) : ;;
      esac
    done

    for cfg in "$REPOS_DIR/"*.conf; do
      load_conf "$cfg"
      case "${TYPE:-}" in
        smb) mount_smb "$REMOTE" "$MOUNTPOINT" "$CREDENTIALS" "$OPTIONS" ;;
        nfs) mount_nfs "$REMOTE" "$MOUNTPOINT" "$OPTIONS" ;;
        s3)  systemctl start "rclone-mount@${REPO_NAME}.service" ;;
        ssh) : ;;
        *) die "Unknown repo TYPE in $cfg" ;;
      esac
    done
    ;;

  mount-source)
    NAME="${1:-}"; [[ -n "$NAME" ]] || die "Usage: mountctl.sh mount-source <name>"
    valid_name "$NAME"
    cfg="${SOURCES_DIR}/${NAME}.conf"
    [[ -f "$cfg" ]] || die "No such source: $NAME"
    load_conf "$cfg"
    case "${TYPE:-}" in
      smb) mount_smb "$REMOTE" "$MOUNTPOINT" "$CREDENTIALS" "$OPTIONS" ;;
      nfs) mount_nfs "$REMOTE" "$MOUNTPOINT" "$OPTIONS" ;;
      *) die "Unknown source TYPE in $cfg" ;;
    esac
    ;;

  mount-repo)
    NAME="${1:-}"; [[ -n "$NAME" ]] || die "Usage: mountctl.sh mount-repo <name>"
    cfg="${REPOS_DIR}/${NAME}.conf"
    load_conf "$cfg"
    case "${TYPE}" in
      smb) mount_smb "$REMOTE" "$MOUNTPOINT" "$CREDENTIALS" "$OPTIONS" ;;
      nfs) mount_nfs "$REMOTE" "$MOUNTPOINT" "$OPTIONS" ;;
      s3)  systemctl start "rclone-mount@${REPO_NAME}.service" ;;
      ssh) : ;;
      *) die "Unknown repo TYPE" ;;
    esac
    ;;

  umount-all)
    shopt -s nullglob
    for cfg in "$REPOS_DIR/"*.conf; do
      load_conf "$cfg"
      if [[ "${TYPE:-}" == "smb" || "${TYPE:-}" == "nfs" ]]; then
        umount_mp "$MOUNTPOINT"
      elif [[ "${TYPE:-}" == "s3" ]]; then
        systemctl stop "rclone-mount@${REPO_NAME}.service" || true
      fi
    done
    for cfg in "$SOURCES_DIR/"*.conf; do
      load_conf "$cfg"
      [[ "${TYPE:-}" == "smb" || "${TYPE:-}" == "nfs" ]] || continue
      umount_mp "$MOUNTPOINT"
    done
    ;;

  *)
    echo "Usage: mountctl.sh mount-all | umount-all | mount-repo <name> | mount-source <name>"; exit 1;;
esac
