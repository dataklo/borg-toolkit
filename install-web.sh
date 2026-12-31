#!/usr/bin/env bash
# Optional dashboard installation for systemd >= 247.
set -euo pipefail
cd "$(dirname "$0")"
source lib/common.sh
require_root
[[ "$STATE_DIR" == /var/lib/borg-toolkit && "$CONFIG_DIR" == /etc/borg-toolkit ]] || die "Web service expects standard toolkit paths"
if ! /usr/bin/python3 -c 'import cryptography' 2>/dev/null; then
  apt-get install -y python3-cryptography
fi
if ! /usr/bin/python3 -c 'import fido2.server' 2>/dev/null && apt-cache show python3-fido2 >/dev/null 2>&1; then
  apt-get install -y python3-fido2
fi
if ! id borg-web >/dev/null 2>&1; then
  useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin borg-web
fi
[[ -f "$CONFIG_DIR/env" ]] || die "Run install.sh first"
install -d -o root -g borg-web -m 0710 "$STATE_DIR"
install -d -o borg-web -g borg-web -m 0700 /var/lib/borg-toolkit-web
settings_file=/var/lib/borg-toolkit-web/settings.json
[[ ! -L "$settings_file" ]] || die "Refusing settings symlink: $settings_file"
[[ ! -e "$settings_file" || -f "$settings_file" ]] || die "Settings path is not a regular file: $settings_file"
if [[ -f "$settings_file" ]]; then
  chown borg-web:borg-web "$settings_file"
  chmod 0600 "$settings_file"
fi
install -d -m 755 /usr/local/lib/borg-toolkit-web
install -m 644 web/{VERSION,server.py,security.py,passkeys.py,tls.py,webctl.py,access.html,access.js,access.css,state.py,mail_alerts.py,jobs.py,targets.py,index.html,app.js,sites.js,manage.js,style.css,storage.svg} /usr/local/lib/borg-toolkit-web/
install -m 644 systemd/{borg-web.service,borg-toolkit-runner.socket,borg-toolkit-runner@.service} /etc/systemd/system/
bin/web-access.sh init
sync_dashboard
systemctl daemon-reload
systemctl enable --now borg-toolkit-runner.socket
systemctl enable borg-web.service
systemctl restart borg-web.service
echo "HTTPS im LAN 192.168.0.0/16 und lokal über Port 8787. Fingerabdruck vor der ersten Anmeldung vergleichen."
