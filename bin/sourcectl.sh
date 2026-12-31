#!/usr/bin/env bash
set -euo pipefail
# Manage SMB sources (data locations to back up)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

CMD="${1:-}"; shift || true
SOURCES_DIR="${CONFIG_DIR}/sources.d"

usage(){
  cat <<EOF
Usage:
  sourcectl.sh list
  sourcectl.sh add-local <name> <absolute-path>
  sourcectl.sh add <name> <//host/share> <mountpoint> [opts] [credfile]
  sourcectl.sh add-nfs <name> <host:/export/path> <mountpoint> [opts]
  sourcectl.sh update <name> key=value [key=value...]
  sourcectl.sh apply <name>
  sourcectl.sh remove <name>

Notes:
- SMB credfile default: /etc/borg-toolkit/creds/<name>.cred
- NFS opts default: NFS_DEFAULT_OPTS from env
- Options default: SMB_DEFAULT_OPTS from env (or a safe default)

Example:
  sourcectl.sh add nas1 //10.0.0.10/data /mnt/src/nas1 "vers=3.0,ro" /etc/borg-toolkit/creds/nas1.cred
EOF
}

case "$CMD" in
  list)
    ls -1 "$SOURCES_DIR" 2>/dev/null | sed 's/\.conf$//' || true
    ;;

  add-local)
    require_root
    valid_name "${1:-}"
    [[ "${2:-}" == /* ]] || die "Expected absolute path"
    mkdir -p "$SOURCES_DIR"
    cfg="$SOURCES_DIR/$1.conf"
    [[ ! -e "$cfg" ]] || die "Source exists: $1"
    write_fields "SOURCE_NAME=$1" TYPE=local "MOUNTPOINT=$2" > "$cfg"
    echo "Added local source: $1"
    ;;

  add)
    require_root
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; OPTS="${4:-${SMB_DEFAULT_OPTS:-vers=3.0,iocharset=utf8,ro}}"; CREDFILE="${5:-${CONFIG_DIR}/creds/${NAME}.cred}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$SOURCES_DIR"
    CFG="${SOURCES_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Source exists: $NAME"
    write_fields "SOURCE_NAME=$NAME" "TYPE=smb" "REMOTE=$REMOTE" "MOUNTPOINT=$MOUNTPOINT" "OPTIONS=$OPTS" "CREDENTIALS=$CREDFILE" >"$CFG"
    echo "Added source: $NAME"
    ;;


  add-nfs)
    require_root
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; OPTS="${4:-${NFS_DEFAULT_OPTS:-defaults}}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$SOURCES_DIR"
    CFG="${SOURCES_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Source exists: $NAME"
    write_fields "SOURCE_NAME=$NAME" "TYPE=nfs" "REMOTE=$REMOTE" "MOUNTPOINT=$MOUNTPOINT" "OPTIONS=$OPTS" >"$CFG"
    echo "Added NFS source: $NAME"
    ;;
  update)
    require_root
    NAME="${1:-}"; shift || true
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${SOURCES_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such source: $NAME"
    [[ $# -gt 0 ]] || die "Provide key=value updates"
    update_fields "$CFG" "$@"
    echo "Updated source: $NAME"
    echo "Apply new mount now: ${SCRIPT_DIR}/mountctl.sh mount-source ${NAME}"
    ;;

  apply)
    require_root
    NAME="${1:-}"
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${SOURCES_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such source: $NAME"
    load_conf "$CFG"

    [[ "$TYPE" == nfs || "$TYPE" == smb ]] || die "No mount required for local sources"
    if mountpoint -q "$MOUNTPOINT"; then
      umount "$MOUNTPOINT"
    fi
    "${SCRIPT_DIR}/mountctl.sh" mount-source "$NAME"
    findmnt "$MOUNTPOINT"
    ;;

  remove)
    require_root
    NAME="${1:-}"
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${SOURCES_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such source: $NAME"
    rm -f "$CFG"
    echo "Removed source config: $NAME"
    ;;

  *)
    usage; exit 1;;
esac
