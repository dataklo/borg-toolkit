#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"

require_root

echo "=== borg-toolkit Disaster-Recovery Assistent ==="
echo

auto_cfg="${1:-}"
if [[ -n "$auto_cfg" ]]; then
  "${SCRIPT_DIR}/bin/configctl.sh" import "$auto_cfg"
else
  read -r -p "Config-Archiv importieren? (Pfad .tar.gz, leer=überspringen): " cfg_path
  if [[ -n "${cfg_path:-}" ]]; then
    "${SCRIPT_DIR}/bin/configctl.sh" import "$cfg_path"
  fi
fi

if [[ -d "${STATE_DIR}/keys" ]]; then
  echo "Lokale Repo-Keys gefunden in ${STATE_DIR}/keys:"
  ls -1 "${STATE_DIR}/keys" || true
else
  echo "WARNUNG: ${STATE_DIR}/keys nicht gefunden. Stelle sicher, dass Repo-Keys extern gesichert sind."
fi

read -r -p "Soll der Restore-Assistent jetzt gestartet werden? [Y/n]: " run_restore
case "${run_restore,,}" in
  n|no)
    echo "Abbruch. Starte später manuell: /opt/borg-toolkit/restore.sh"
    exit 0
    ;;
esac

if [[ -n "$auto_cfg" ]]; then
  "${SCRIPT_DIR}/restore.sh" --config-archive "$auto_cfg"
else
  "${SCRIPT_DIR}/restore.sh"
fi
