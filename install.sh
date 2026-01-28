#!/usr/bin/env bash
set -euo pipefail

apt-get update
apt-get install -y borgbackup rclone cifs-utils nfs-common fuse3 curl ca-certificates openssh-client util-linux coreutils

install -d -m 0755 /etc/borg-toolkit
install -d -m 0700 /etc/borg-toolkit/creds
install -d -m 0755 /etc/borg-toolkit/repos.d
install -d -m 0755 /etc/borg-toolkit/sources.d
install -d -m 0755 /etc/borg-toolkit/hooks/pre.d
install -d -m 0755 /etc/borg-toolkit/hooks/post.d
install -d -m 0755 /var/lib/borg-toolkit
install -d -m 0755 /mnt/src
install -d -m 0755 /mnt/repo

# env example
if [[ ! -f /etc/borg-toolkit/env ]]; then
  cp -n "$(dirname "$0")/env.example" /etc/borg-toolkit/env
  chmod 600 /etc/borg-toolkit/env
fi

# install scripts to /opt (assumes repo is cloned there)
# systemd
cp -f systemd/backup.service /etc/systemd/system/
cp -f systemd/backup.timer /etc/systemd/system/
cp -f systemd/healthcheck.service /etc/systemd/system/
cp -f systemd/healthcheck.timer /etc/systemd/system/
cp -f systemd/weekly-check.service /etc/systemd/system/
cp -f systemd/weekly-check.timer /etc/systemd/system/
cp -f systemd/rclone-mount@.service /etc/systemd/system/

systemctl daemon-reload
systemctl enable --now backup.timer
systemctl enable --now healthcheck.timer
systemctl enable --now weekly-check.timer

echo "Install complete."
echo "Next: edit /etc/borg-toolkit/env and add sources/repos via bin/sourcectl.sh and bin/repoctl.sh"
