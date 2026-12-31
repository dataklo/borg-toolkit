#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/notify.sh"

require_root
sync_dashboard
load_preferences

LAST_SUCCESS="${STATE_DIR}/last_success"
MAX_HOURS="${HEALTH_MAX_AGE_HOURS:-26}"

if ! summary="$(python3 "$SCRIPT_DIR/web/state.py" health "$MAX_HOURS")"; then
  notify_send "❌ Konfiguration nicht lesbar auf $(hostname -s)"
  exit 1
fi
case "$summary" in
  ok) exit 0 ;;
  legacy) ;;
  *) notify_send "⚠️ Borg-Ziele auf $(hostname -s): $summary"; echo "$summary" >&2; exit 1 ;;
esac

if [[ ! -f "$LAST_SUCCESS" ]]; then
  telegram_send "⚠️ Borg Healthcheck: no last_success file on $(hostname -s). Backups may never have succeeded."
  exit 1
fi

last="$(cat "$LAST_SUCCESS")"
# Convert to epoch
last_epoch="$(date -d "$last" +%s)"
now_epoch="$(date +%s)"
age_sec=$((now_epoch - last_epoch))
max_sec=$((MAX_HOURS * 3600))

if (( age_sec < 0 || age_sec > max_sec )); then
  msg="⚠️ Borg Healthcheck on $(hostname -s): last successful backup is too old.\nLast success: ${last}\nAge: $((age_sec/3600))h (limit ${MAX_HOURS}h)"
  if [[ "${HEALTH_CHECK_REPOS:-1}" == "1" ]]; then
    shopt -s nullglob
    for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
      load_conf "$cfg"
      repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
      repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
      configure_repo_access
      latest="$(borg list --last 1 --short "$repo_url" 2>/dev/null || echo 'unreachable')"
      msg+="\n${repo_name}: ${latest}"
    done
  fi
  telegram_send "$(echo -e "$msg" | head -c 3500)"
  exit 1
fi
