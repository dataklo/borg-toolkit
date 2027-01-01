#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

require_root

NAME="${1:-}"
[[ -n "$NAME" ]] || die "Usage: rclone-mount.sh <repo_name>"

CFG="${CONFIG_DIR}/repos.d/${NAME}.conf"
load_conf "$CFG"

[[ "${TYPE}" == "s3" ]] || die "Repo ${NAME} is not TYPE=s3"

mkdir -p "$MOUNTPOINT"

# Foreground mount (systemd manages process)
read -ra options <<< "${RCLONE_OPTS:---vfs-cache-mode writes --dir-cache-time 60s}"
if [[ -f "$CONFIG_DIR/rclone.conf" ]]; then export RCLONE_CONFIG="$CONFIG_DIR/rclone.conf"; fi
exec rclone mount "$RCLONE_REMOTE" "$MOUNTPOINT" "${options[@]}"
