#!/usr/bin/env bash
# Fresh VM only. Also serves as the header for the one-file installer.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
payload_sha256=''
self=$(realpath -- "${BASH_SOURCE[0]}")
source_dir=$(dirname "$self")
dest=/opt/borg-toolkit
fail(){ echo "Installation abgebrochen. $*" >&2; exit 1; }

case "${1:-}" in
  --verify) verify=1 ;;
  "") verify=0 ;;
  *) fail "Aufruf mit bash $0 [--verify]" ;;
esac
if ((!verify)); then
  [[ $EUID == 0 ]] || fail "Bitte mit sudo bash $0 starten."
  # shellcheck disable=SC1091
  source /etc/os-release
  [[ "$ID" == ubuntu ]] && dpkg --compare-versions "$VERSION_ID" ge 22.04 ||
    fail "Ubuntu Server ab 22.04 mit Borg 1.x erforderlich. Empfohlen wird 26.04 LTS."
  [[ -d /run/systemd/system ]] && systemctl show --property=Version >/dev/null ||
    fail "Eine gestartete Ubuntu-VM mit systemd ist erforderlich."
  for path in /etc/borg-toolkit /var/lib/borg-toolkit /var/lib/borg-toolkit-web; do
    if [[ -e "$path" || -L "$path" ]]; then
      [[ -d "$path" && ! -L "$path" ]] && mountpoint -q "$path" && [[ -z "$(ls -A "$path")" ]] ||
        fail "$path muss fehlen oder ein leerer, verschlüsselter Mountpunkt sein."
    fi
  done
  for path in "$dest" /usr/local/lib/borg-toolkit-web; do
    [[ ! -e "$path" && ! -L "$path" ]] || fail "$path existiert bereits. Dieses Skript ist nur für eine neue VM."
  done
  if id borg-web >/dev/null 2>&1; then fail "Konto borg-web ist bereits vorhanden."; fi
fi

work=$(mktemp -d)
stage=""
cleanup(){
  rm -rf -- "$work"
  if [[ -n "$stage" ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT
package=$work/toolkit.tar.gz
if [[ -n "$payload_sha256" ]]; then
  sed '1,/^__BORG_TOOLKIT_ARCHIVE__$/d' "$self" | base64 --decode >"$package"
  printf '%s  %s\n' "$payload_sha256" "$package" | sha256sum --check --status ||
    fail "Prüfsumme der eingebetteten Dateien stimmt nicht."
else
  [[ -f "$source_dir/bin/package.sh" ]] || fail "Bitte den vollständigen Checkout oder die fertige .run-Datei verwenden."
  if [[ ! -f "$source_dir/REVISION" ]] && ! command -v git >/dev/null; then
    fail "Für den Checkout ist Git erforderlich. Auf Ubuntu Minimal die .run-Datei verwenden."
  fi
  bash "$source_dir/bin/package.sh" "$package" >/dev/null
fi
tar -xzf "$package" --no-same-owner -C "$work"
tree=$work/borg-toolkit
[[ -x "$tree/install.sh" && -x "$tree/bin/web-access.sh" && -s "$tree/web/VERSION" ]] ||
  fail "Unvollständiges Paket."
printf 'Borg Toolkit %s · Paket geprüft\n' "$(cat "$tree/web/VERSION")"
if ((verify)); then exit 0; fi

python3 -B "$tree/web/protection.py"
for unit in "$tree"/systemd/*; do
  name=${unit##*/}
  if systemctl cat "$name" >/dev/null 2>&1 || [[ -L "/etc/systemd/system/$name" ]]; then
    fail "Die Unit $name ist bereits belegt."
  fi
done
mkdir -p /opt
stage=$(mktemp -d /opt/.borg-install.XXXXXXXX)
cp -a "$tree" "$stage/borg-toolkit"
chmod -R u+rwX,go+rX,go-w "$stage/borg-toolkit"
mv -Tn "$stage/borg-toolkit" "$dest"
[[ ! -e "$stage/borg-toolkit" ]] || fail "Installationspfad inzwischen belegt."
cd "$dest"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
umask 022
bash ./install.sh --web
systemctl is-active --quiet borg-toolkit-runner.socket
systemctl is-active --quiet borg-web.service
# Trust only the just-installed certificate and wait for the real listener.
/usr/bin/python3 - <<'PY'
import http.client
import json
from pathlib import Path
import ssl
import time

record = json.loads(Path("/var/lib/borg-toolkit-web/private/tls.json").read_bytes())
context = ssl.create_default_context(cadata=record["cert"])
for attempt in range(20):
    conn = http.client.HTTPSConnection("127.0.0.1", 8787, context=context, timeout=3)
    try:
        conn.request("GET", "/api/access")
        response = conn.getresponse()
        if response.status != 200 or not json.load(response)["setup"]:
            raise SystemExit("Unerwarteter Webstatus. Bitte borg-web.service prüfen.")
        break
    except ConnectionRefusedError:
        time.sleep(0.5)
    finally:
        conn.close()
else:
    raise SystemExit("HTTPS nicht erreichbar. Bitte journalctl -u borg-web.service prüfen.")
PY
echo "HTTPS geprüft. Öffne die oben angezeigte LAN-Adresse auf Port 8787 und prüfe den SHA-256-Fingerabdruck."
echo "Optionaler SSH-Tunnel für https://localhost:8787"
echo "ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 admin@backup-server"
echo "Borg-Passphrase aus /etc/borg-toolkit/env vor dem ersten Backup extern sichern."
exit 0
