#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/notify.sh"

require_root

HOST="$(hostname -s)"

LOCKFILE="/var/lock/borg-toolkit-check.lock"
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  exit 0
fi

trap 'telegram_send "❌ Borg weekly check FAILED on ${HOST} (exit $?)"' ERR

telegram_send "▶️ Borg weekly check started on ${HOST}"

shopt -s nullglob
for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
  reset_repo_conf
  load_conf "$cfg"
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
  configure_repo_access
  borg check -v --verify-data "$repo_url" $(append_only_args)
  telegram_send "✅ Borg check OK: ${repo_name} on ${HOST}"
done
