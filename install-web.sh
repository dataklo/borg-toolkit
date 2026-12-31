#!/usr/bin/env bash
# Optional dashboard installation for systemd >= 247.
set -euo pipefail
cd "$(dirname "$0")"
source lib/common.sh
require_root
[[ "$STATE_DIR" == /var/lib/borg-toolkit && "$CONFIG_DIR" == /etc/borg-toolkit ]] || die "Web service expects standard toolkit paths"
if ! id borg-web >/dev/null 2>&1; then
  useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin borg-web
fi
[[ -f "$CONFIG_DIR/env" ]] || die "Run install.sh first"
install -d -o root -g borg-web -m 0710 "$STATE_DIR"
install -d -m 755 /usr/local/lib/borg-toolkit-web
install -m 644 web/{VERSION,server.py,state.py,jobs.py,targets.py,index.html,app.js,sites.js,manage.js,style.css,storage.svg} /usr/local/lib/borg-toolkit-web/
install -m 644 systemd/{borg-web.service,borg-toolkit-runner.socket,borg-toolkit-runner@.service} /etc/systemd/system/
if [[ ! -e "$CONFIG_DIR/web.password" ]]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(27))' > "$CONFIG_DIR/web.password"
fi
chmod 600 "$CONFIG_DIR/web.password"
sync_dashboard
systemctl daemon-reload
systemctl enable --now borg-toolkit-runner.socket
systemctl enable borg-web.service
systemctl restart borg-web.service
echo "Borg Toolkit: http://127.0.0.1:8787 • Benutzer borg • Passwort in $CONFIG_DIR/web.password"
