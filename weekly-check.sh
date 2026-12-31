#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/common.sh"
source "$SCRIPT_DIR/lib/notify.sh"
require_root
sync_dashboard
trap 'record_check verify "$?"' EXIT
require_borg
maintenance_lock
shopt -s nullglob
configs=("$CONFIG_DIR"/repos.d/*.conf)
(( ${#configs[@]} )) || die "No repositories configured"
failed=0
for cfg in "${configs[@]}"; do
  name="$(basename "$cfg" .conf)"
  if (
    load_conf "$cfg" || exit 1
    configure_repo_access
    mount_repo "$cfg" || exit 1
    borg check -v --verify-data "${REPO_URL:?}"
  ); then
    notify_send "✅ Borg check OK: $name on $(hostname -s)"
  else
    notify_send "❌ Borg check FAILED: $name on $(hostname -s)"
    failed=1
  fi
done
exit "$failed"
