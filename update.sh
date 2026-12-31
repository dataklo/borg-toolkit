#!/usr/bin/env bash
set -euo pipefail
# Keep generated Python caches out of the root-owned program tree.
export PYTHONDONTWRITEBYTECODE=1

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

case "${1:-}" in
  --packages) exec python3 web/packages.py packages ;;
  --install-packages) exec python3 web/packages.py interactive "${2:-}" ;;
  --help|-h)
    echo "update.sh [--check | --packages | --install-packages tools|system | BRANCH]"
    echo "Ohne Option das Toolkit per Git aktualisieren. Pakete nur nach Bestätigung installieren."
    exit ;;
esac
if [[ "${1:-}" == --check ]]; then
  exec ./bin/supervise.sh updates
fi
[[ "$EUID" == 0 && "$PWD" == /opt/borg-toolkit ]] || { echo "Run as root in /opt/borg-toolkit"; exit 1; }
[[ -d .git ]] || { echo "Archivinstallation. Neues Paket separat prüfen und installieren."; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "Lokale Änderungen zuerst sichern."; exit 1; }
exec 9>>/var/lib/borg-toolkit/backup.lock
flock -n 9 || { echo "Sicherung oder Wartung läuft."; exit 75; }
BRANCH="${1:-}"
if [[ -n "$BRANCH" ]]; then
  git check-ref-format --branch "$BRANCH" >/dev/null
  git switch "$BRANCH"
fi

git pull --ff-only
exec ./bin/install-units.sh
