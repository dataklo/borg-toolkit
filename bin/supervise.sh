#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
source lib/notify.sh
require_root
mkdir -p "$STATE_DIR"
lock=supervise
if [[ "${1:-}" == tests || "${1:-}" == safetest ]]; then lock=safetest; fi
exec 8>>"$STATE_DIR/$lock.lock"
flock -n 8 || exit 75
case "${1:-auto}" in
  auto|survey|tests|monitor|updates|safetest|external|integrity) ;;
  *) die "Expected auto, monitor, updates or safetest NAME" ;;
esac
if [[ "${1:-auto}" == auto || "${1:-auto}" == survey || "${1:-auto}" == monitor ]]; then
  if alerts=$(python3 web/resources.py monitor) && [[ -n "$alerts" ]]; then notify_send "$alerts"; fi
fi
rc=0
report=$(python3 web/supervise.py "$@") || rc=$?
if [[ -n "$report" ]]; then
  printf '%s\n' "$report"
  if [[ "$(python3 web/state.py alerts)" == 1 ]]; then notify_send "${report:0:3000}"; fi
fi
exit "$rc"
