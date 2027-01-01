#!/usr/bin/env bash
# Optional dashboard installation for systemd >= 247.
set -euo pipefail
cd "$(dirname "$0")"
source lib/common.sh
require_root
[[ "$STATE_DIR" == /var/lib/borg-toolkit && "$CONFIG_DIR" == /etc/borg-toolkit ]] || die "Web service expects standard toolkit paths"
if ! /usr/bin/python3 -c 'import cryptography, paramiko' 2>/dev/null; then
  apt-get install -y python3-cryptography python3-paramiko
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
  python3 - "$settings_file" <<'PY_FIX'
import os, pwd, stat, sys
account = pwd.getpwnam("borg-web")
fd = os.open(sys.argv[1], os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
info = os.fstat(fd)
if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
    sys.exit("Unsichere Einstellungsdatei.")
os.fchmod(fd, 0o600)
os.fchown(fd, account.pw_uid, account.pw_gid)
PY_FIX
fi
install -d -m 755 /usr/local/lib/borg-toolkit-web
install -m 644 web/{VERSION,resources.py,server.py,security.py,bundle.py,protection.py,passkeys.py,tls.py,webctl.py,access.html,access.js,access.css,state.py,mail_alerts.py,jobs.py,targets.py,index.html,app.js,resources.js,sites.js,manage.js,style.css,theme.css,theme.js,storage.svg} /usr/local/lib/borg-toolkit-web/
install -m 644 systemd/{borg-web.service,borg-toolkit-runner.socket,borg-toolkit-runner@.service} /etc/systemd/system/
bin/web-access.sh init
sync_dashboard
systemctl daemon-reload
systemctl enable --now borg-toolkit-runner.socket
systemctl enable borg-web.service
systemctl restart borg-web.service
echo "HTTPS im LAN 192.168.0.0/16 und lokal über Port 8787. Fingerabdruck vor der ersten Anmeldung vergleichen."
