#!/usr/bin/env bash
# Invoked by the supervisor for a registered source or repository.
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
require_root
action="$1"
name="$2"
valid_name "$name"
if [[ "$action" == source ]]; then
  load_conf "$CONFIG_DIR/sources.d/$name.conf"
  bin/mountctl.sh mount-source "$name" >&2
  [[ -r "$MOUNTPOINT" && -d "$MOUNTPOINT" ]] || exit 1
  exec python3 web/sourcecheck.py "$MOUNTPOINT"
fi
cfg="$CONFIG_DIR/repos.d/$name.conf"
load_conf "$cfg"
configure_repo_access
mount_repo "$cfg" >&2
case "$action" in
  light)
    # While Borg owns the repository lock only check the configured transport.
    if [[ "$TYPE" == ssh ]]; then
      exec python3 - "$REPO_URL" <<'PY'
import socket, sys, urllib.parse
url=sys.argv[1]
address=urllib.parse.urlsplit(url if "://" in url else "ssh://"+url.split(":",1)[0])
with socket.create_connection((address.hostname, address.port or 22), timeout=10):
    pass
PY
    fi
    [[ -r "$REPO_URL/config" ]] || exit 1
    head -c 1 "$REPO_URL/config" >/dev/null ;;
  repo) exec python3 web/retention.py check "$name" "$REPO_URL" >/dev/null ;;
  external|integrity)
    python3 web/retention.py check "$name" "$REPO_URL" >/dev/null
    if [[ "$action" == integrity ]]; then exec borg check --verify-data "$REPO_URL" >&2; fi
    exec python3 web/drill.py "$REPO_URL" "$name" "$3" ;;
  sample|full) exec python3 web/verify.py "$REPO_URL" "$action" "$3" "$name" ;;
  *) exit 2 ;;
esac
