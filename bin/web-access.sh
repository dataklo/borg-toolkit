#!/usr/bin/env bash
# The dashboard account creates and reads its own private files.
set -euo pipefail
[[ "$EUID" == 0 ]] || { echo "Bitte als root ausführen." >&2; exit 1; }
manage(){
  runuser -u borg-web -- env -i PATH=/usr/bin:/bin /usr/bin/python3 -B /usr/local/lib/borg-toolkit-web/webctl.py "$@"
}
case "${1:-}" in
  init)
    if [[ -s /etc/borg-toolkit/web.password ]]; then
      manage init </etc/borg-toolkit/web.password
    else
      manage init </dev/null
    fi
    exit ;;
  status) manage status; exit ;;
  reset)
    systemctl stop borg-web.service
    manage reset ;;
  self-signed) manage self-signed ;;
  certificate)
    [[ $# == 4 && -s "$3" && -s "$4" ]] || { echo "certificate HOST FULLCHAIN.pem KEY.pem"; exit 1; }
    { cat -- "$3"; printf '\0'; cat -- "$4"; } | manage certificate --host "$2" ;;
  *) echo "web-access.sh status | reset | self-signed | certificate HOST FULLCHAIN.pem KEY.pem"; exit 2 ;;
esac
systemctl restart borg-web.service
