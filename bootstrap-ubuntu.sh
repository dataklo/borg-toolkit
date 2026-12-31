#!/usr/bin/env bash
# Standalone bootstrap for a fresh VM. No checkout or GitHub credentials required.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
case "${1:-}" in
  --verify) verify=1 ;;
  "") verify=0 ;;
  *) echo "Usage: sudo bash bootstrap-ubuntu.sh [--verify]" >&2; exit 2 ;;
esac
if ((!verify)); then
  [[ $EUID == 0 ]] || { echo "Bitte mit sudo bash bootstrap-ubuntu.sh starten." >&2; exit 1; }
  # shellcheck disable=SC1091
  source /etc/os-release
  [[ "$ID" == ubuntu && -d /run/systemd/system ]] || { echo "Ubuntu mit systemd erforderlich." >&2; exit 1; }
  for path in /opt/borg-toolkit /etc/borg-toolkit /var/lib/borg-toolkit /var/lib/borg-toolkit-web; do
    [[ ! -e "$path" && ! -L "$path" ]] || { echo "$path bereits vorhanden." >&2; exit 1; }
  done
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
  apt-get -o APT::Update::Error-Mode=any update
  apt-get -y upgrade
  apt-get -y install curl ca-certificates git
fi
work=$(mktemp -d /tmp/borg.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
curl -qfsSL --retry 3 https://codeload.github.com/dataklo/borg-toolkit/tar.gz/refs/heads/main -o src.tar.gz
gzip -d src.tar.gz
git get-tar-commit-id <src.tar >REVISION
tar xf src.tar --strip-components=1 --no-same-owner
bash install-ubuntu.sh "$@"
