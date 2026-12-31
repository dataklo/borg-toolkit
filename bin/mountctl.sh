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
  [[ "$mp" == /* && "$mp" != / && "$remote" == //*/* ]] || die "Invalid SMB mount"
  [[ -f "$cred" && ! -L "$cred" && "$(stat -c '%u:%a' "$cred")" =~ ^0:(400|600)$ ]] ||
    die "SMB credentials must be owned by root, mode 600: $cred"
  opts="$(sanitize_mount_opts "$opts_raw")"
  mkdir -p "$mp"
  if is_mounted "$mp"; then return 0; fi
  mount -t cifs "$remote" "$mp" -o "credentials=${cred},${opts}"
}
umount_mp(){
  local mp="$1"
  if is_mounted "$mp"; then umount "$mp"; fi
}

# The same share may be mounted read-only and read-write under different
# local directories. A path comparison of the two mounts cannot catch that.
check_remote_overlap()(
  local kind="$TYPE" dest="${REMOTE%/}" cfg src
  if [[ "$kind" == smb ]]; then
    dest="${dest,,}"
  else
    dest+="/${SUBDIR#/}"
  fi
  shopt -s nullglob
  for cfg in "$SOURCES_DIR"/*.conf; do
    load_conf "$cfg"
    [[ "$TYPE" == "$kind" ]] || continue
    src="${REMOTE%/}"
    if [[ "$kind" == smb ]]; then src="${src,,}"; fi
    if [[ "$dest/" == "$src/"* || "$src/" == "$dest/"* ]]; then
      die "Quelle und Repository überschneiden sich auf derselben Freigabe. Getrennte Freigaben verwenden."
    fi
  done
)

mount_config()(
  local kind="$1" cfg="$2" root target
  load_conf "$cfg"
  if [[ "${TYPE:-}" == nfs || "${TYPE:-}" == smb || "${TYPE:-}" == s3 ]]; then
    if [[ "$kind" == repo && "$TYPE" != s3 ]]; then check_remote_overlap; fi
    # Different repositories can share the same mount. Serialize only its setup.
    local lock_key path
    path="$(realpath -m -- "${MOUNTPOINT:?}")"
    lock_key="$(printf '%s' "$path" | sha256sum)"
    mkdir -p "$STATE_DIR/mount-locks"
    exec 8>>"$STATE_DIR/mount-locks/${lock_key%% *}"
    flock -w 120 8 || die "Mount in progress: $MOUNTPOINT"
  fi
  case "$kind:${TYPE:-}" in
    *:smb) mount_smb "$REMOTE" "$MOUNTPOINT" "$CREDENTIALS" "$OPTIONS" ;;
    *:nfs) mount_nfs "$REMOTE" "$MOUNTPOINT" "$OPTIONS" ;;
    repo:s3)
      systemctl start "rclone-mount@${REPO_NAME}.service"
      for _ in {1..30}; do
        if is_mounted "$MOUNTPOINT"; then break; fi
        sleep 1
      done
      ;;
    repo:local)
      [[ "${REPO_URL:-}" == /* && "$REPO_URL" != / ]] || die "Unsafe local target"
      return 0 ;;
    repo:ssh|source:local) return 0 ;;
    *) die "Unknown $kind TYPE in $cfg" ;;
  esac
  is_mounted "$MOUNTPOINT" || die "Mount failed: $MOUNTPOINT"
  if [[ "$TYPE" == nfs || "$TYPE" == smb ]]; then
    local actual fs
    fs="$(findmnt -rn -o FSTYPE -M "$MOUNTPOINT")"
    case "$TYPE:$fs" in
      smb:cifs|smb:smb3|nfs:nfs|nfs:nfs4) ;;
      *) die "Unexpected filesystem type: $fs" ;;
    esac
    # --raw escapes spaces as \x20, --json preserves the UNC name.
    actual="$(findmnt --json -o SOURCE -M "$MOUNTPOINT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["filesystems"][0]["source"])')"
    [[ "${actual%/}" == "${REMOTE%/}" ]] || die "Unexpected filesystem at $MOUNTPOINT (expected $REMOTE)"
  fi
  if [[ "$kind" == repo ]]; then
    root="$(realpath -e -- "$MOUNTPOINT")"
    target="$(realpath -m -- "$REPO_URL")"
    [[ "$target" == "$root/"* || "$target" == "$root" ]] || die "Repo outside mountpoint"
  fi
)

case "$CMD" in
  mount-all)
    shopt -s nullglob
    for cfg in "$SOURCES_DIR/"*.conf; do mount_config source "$cfg"; done
    for cfg in "$REPOS_DIR/"*.conf; do mount_config repo "$cfg"; done
    ;;

  mount-source|mount-repo)
    NAME="${1:-}"
    valid_name "$NAME"
    kind="${CMD#mount-}"
    mount_config "$kind" "$CONFIG_DIR/${kind}s.d/$NAME.conf"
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
