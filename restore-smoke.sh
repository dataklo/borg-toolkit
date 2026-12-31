#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/common.sh"
source "$SCRIPT_DIR/lib/notify.sh"
require_root
sync_dashboard
trap 'record_check smoke "$?"' EXIT
require_borg
maintenance_lock

check_latest(){
  load_conf "$1" || exit 1
  configure_repo_access
  mount_repo "$1" || exit 1
  local archive target="${SMOKE_TEST_PATH:-}"
  archive="$(borg list --last 1 --short "${REPO_URL:?}")" || exit 1
  [[ -n "$archive" ]] || exit 1
  if [[ -n "$target" ]]; then
    borg extract --dry-run -- "$REPO_URL::$archive" "${target#/}"
  else
    borg list "$REPO_URL::$archive" >/dev/null
  fi
}

shopt -s nullglob
configs=("$CONFIG_DIR"/repos.d/*.conf)
(( ${#configs[@]} )) || die "No repositories configured"
failed=0
report="Borg Restore-Test • $(hostname -s)"
for cfg in "${configs[@]}"; do
  if (check_latest "$cfg"); then
    report+=$'\n'"✅ $(basename "$cfg" .conf)"
  else
    report+=$'\n'"❌ $(basename "$cfg" .conf)"
    failed=1
  fi
done
if (( failed )); then report="❌ $report"; fi
printf '%s\n' "$report"
notify_send "${report:0:3000}"
exit "$failed"
