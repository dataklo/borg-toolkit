#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/notify.sh"

require_root
HOST="$(hostname -s)"
TARGET_PATH="${SMOKE_TEST_PATH:-}"
TMP_ROOT="${STATE_DIR}/smoke-test"
mkdir -p "$TMP_ROOT"

ok=0
fail=0
report="🔎 Borg Restore-Smoke auf ${HOST}\n"

shopt -s nullglob
for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
  reset_repo_conf
  load_conf "$cfg"
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
  configure_repo_access

  latest_line="$(borg list "$repo_url" | tail -n 1 || true)"
  archive="$(echo "$latest_line" | awk '{print $1}')"
  if [[ -z "$archive" ]]; then
    fail=$((fail+1))
    report+="\n❌ ${repo_name}: kein Archiv gefunden oder Repo nicht erreichbar"
    continue
  fi

  if [[ -n "$TARGET_PATH" ]]; then
    workdir="${TMP_ROOT}/${repo_name}-$$"
    mkdir -p "$workdir"
    if borg extract "$repo_url::$archive" "$TARGET_PATH" --list --dry-run >/dev/null 2>&1; then
      ok=$((ok+1))
      report+="\n✅ ${repo_name}: Dry-run Restore von ${TARGET_PATH} aus ${archive} erfolgreich"
    else
      fail=$((fail+1))
      report+="\n❌ ${repo_name}: Dry-run Restore von ${TARGET_PATH} aus ${archive} fehlgeschlagen"
    fi
    rm -rf "$workdir" || true
  else
    if borg list "$repo_url::$archive" >/dev/null 2>&1; then
      ok=$((ok+1))
      report+="\n✅ ${repo_name}: Archiv ${archive} lesbar"
    else
      fail=$((fail+1))
      report+="\n❌ ${repo_name}: Archiv ${archive} nicht lesbar"
    fi
  fi
done

report+="\n\nErgebnis: ${ok} OK, ${fail} Fehler"
notify_send "$(echo -e "$report" | head -c 3500)"

if (( fail > 0 )); then
  exit 1
fi
