#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Bitte als root ausführen." >&2; exit 1; }
exec python3 -B "$(dirname "$0")/../web/recovery.py" "$@"
