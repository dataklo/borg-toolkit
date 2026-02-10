#!/usr/bin/env bash
set -euo pipefail
# Manage repo targets (SSH / SMB / S3 via rclone mount)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

CMD="${1:-}"; shift || true
REPOS_DIR="${CONFIG_DIR}/repos.d"

usage(){
  cat <<EOF
Usage:
  repoctl.sh list
  repoctl.sh add-ssh <name> <repo_url>
  repoctl.sh add-smb <name> <//host/share> <mountpoint> <subdir> [opts] [credfile]
  repoctl.sh add-nfs <name> <host:/export/path> <mountpoint> <subdir> [opts]
  repoctl.sh add-s3  <name> <rclone_remote> <mountpoint> [rclone_opts]
  repoctl.sh update <name> key=value [key=value...]
  repoctl.sh remove <name>
  repoctl.sh purge <name> --i-know-what-im-doing <name>

Notes:
- NFS opts default: NFS_DEFAULT_OPTS from env
- S3 repos are mounted via systemd: rclone-mount@<name>.service
- purge deletes the repo directory for SMB/S3 mounts only. SSH purge is intentionally not supported.

Examples:
  repoctl.sh add-ssh hetzner "ssh://u12345@u12345.your-storagebox.de:23/./borg/repo"
  repoctl.sh add-smb repo_smb //10.0.0.20/backups /mnt/repo/repo_smb borg-repo "vers=3.0,nofail" /etc/borg-toolkit/creds/repo_smb.cred
  repoctl.sh add-s3  repo_s3 "s3remote:bucket/borg-repo" /mnt/repo/repo_s3 "--vfs-cache-mode writes --dir-cache-time 60s"
EOF
}

case "$CMD" in
  list)
    ls -1 "$REPOS_DIR" 2>/dev/null | sed 's/\.conf$//' || true
    ;;

  add-ssh)
    require_root
    NAME="${1:-}"; REPO_URL="${2:-}"
    [[ -n "$NAME" && -n "$REPO_URL" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="ssh"
REPO_URL="$REPO_URL"
EOF
    echo "Added repo: $NAME (ssh)"
    ;;

  add-smb)
    require_root
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; SUBDIR="${4:-}"; OPTS="${5:-vers=3.0,iocharset=utf8,nofail}"; CREDFILE="${6:-${CONFIG_DIR}/creds/${NAME}.cred}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" && -n "$SUBDIR" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="smb"
REMOTE="$REMOTE"
MOUNTPOINT="$MOUNTPOINT"
SUBDIR="$SUBDIR"
OPTIONS="$OPTS"
CREDENTIALS="$CREDFILE"
REPO_URL="${MOUNTPOINT}/${SUBDIR}"
EOF
    echo "Added repo: $NAME (smb)"
    ;;


  add-nfs)
    require_root
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; SUBDIR="${4:-}"; OPTS="${5:-${NFS_DEFAULT_OPTS:-defaults,nofail}}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" && -n "$SUBDIR" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="nfs"
REMOTE="$REMOTE"
MOUNTPOINT="$MOUNTPOINT"
SUBDIR="$SUBDIR"
OPTIONS="$OPTS"
REPO_URL="${MOUNTPOINT}/${SUBDIR}"
EOF
    echo "Added repo: $NAME (nfs)"
    ;;
  add-s3)
    require_root
    NAME="${1:-}"; RCLONE_REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; RCLONE_OPTS="${4:-"--vfs-cache-mode writes --dir-cache-time 60s"}"
    [[ -n "$NAME" && -n "$RCLONE_REMOTE" && -n "$MOUNTPOINT" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="s3"
RCLONE_REMOTE="$RCLONE_REMOTE"
MOUNTPOINT="$MOUNTPOINT"
RCLONE_OPTS="$RCLONE_OPTS"
REPO_URL="$MOUNTPOINT"
EOF
    echo "Added repo: $NAME (s3 via rclone mount)"
    echo "Enable mount: systemctl enable --now rclone-mount@${NAME}.service"
    ;;

  update)
    require_root
    NAME="${1:-}"; shift || true
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    [[ $# -gt 0 ]] || die "Provide key=value updates"
    tmp="$(mktemp)"
    cp "$CFG" "$tmp"
    for kv in "$@"; do
      key="${kv%%=*}"; val="${kv#*=}"
      [[ "$key" != "$kv" ]] || die "Invalid update (need key=value): $kv"
      if grep -qE "^${key}=" "$tmp"; then
        sed -i "s|^${key}=.*|${key}=\"${val}\"|g" "$tmp"
      else
        echo "${key}=\"${val}\"" >>"$tmp"
      fi
    done
    mv "$tmp" "$CFG"
    echo "Updated repo: $NAME"
    ;;

  remove)
    require_root
    NAME="${1:-}"
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    rm -f "$CFG"
    echo "Removed repo config: $NAME"
    ;;

  purge)
    require_root
    NAME="${1:-}"; CONFIRM="${2:-}"; TOKEN="${3:-}"
    [[ -n "$NAME" && "$CONFIRM" == "--i-know-what-im-doing" && "$TOKEN" == "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    load_conf "$CFG"
    [[ "${TYPE}" != "ssh" ]] || die "Refusing to purge SSH repo automatically. Remove config only and delete manually on the host."
    # ensure mounted and delete repo dir only
    if [[ "${TYPE}" == "smb" ]]; then
      /opt/borg-toolkit/bin/mountctl.sh mount-repo "$NAME"
      rm -rf --one-file-system "${REPO_URL}"
    elif [[ "${TYPE}" == "s3" ]]; then
      systemctl stop "rclone-mount@${NAME}.service" || true
      rm -rf --one-file-system "${MOUNTPOINT}"
    fi
    rm -f "$CFG"
    echo "Purged repo (local mount contents) and removed config: $NAME"
    ;;

  *)
    usage; exit 1;;
esac
