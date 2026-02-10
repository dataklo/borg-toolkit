#!/usr/bin/env bash
set -euo pipefail

# setup-repo-host.sh
# Run this ON the new Ubuntu 24.04 minimal repo host (as root).
#
# It will:
# - install openssh-server and basic tooling
# - create a dedicated backup user
# - create repository directory (owned by backup user)
# - optionally enable NFS export (if requested)
#
# Usage:
#   sudo ./setup-repo-host.sh --backup-user backup --repo-path /srv/borg/repo
#   sudo ./setup-repo-host.sh --backup-user backup --repo-path /srv/borg/repo --enable-nfs --nfs-network 10.0.0.0/24
#
# Notes:
# - Borg itself does NOT need to be installed on the repo host if you use SSH repos.
#   But installing it is fine and helps for diagnostics.
# - For NFS export, this installs nfs-kernel-server and writes /etc/exports.

die(){ echo "ERROR: $*" >&2; exit 1; }

BACKUP_USER="backup"
REPO_PATH="/srv/borg/repo"
ENABLE_NFS="0"
NFS_NETWORK="10.0.0.0/24"
SSH_PORT="22"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup-user) BACKUP_USER="$2"; shift 2;;
    --repo-path) REPO_PATH="$2"; shift 2;;
    --ssh-port) SSH_PORT="$2"; shift 2;;
    --enable-nfs) ENABLE_NFS="1"; shift 1;;
    --nfs-network) NFS_NETWORK="$2"; shift 2;;
    -h|--help) sed -n '1,120p' "$0"; exit 0;;
    *) die "Unknown arg: $1";;
  esac
done

[[ "$(id -u)" -eq 0 ]] || die "Run as root."

export DEBIAN_FRONTEND=noninteractive

echo "==> Updating packages"
apt-get update

echo "==> Installing base packages"
apt-get install -y openssh-server ca-certificates curl borgbackup

echo "==> Ensuring SSH is enabled"
systemctl enable --now ssh

if [[ "$SSH_PORT" != "22" ]]; then
  echo "==> Setting SSH port to $SSH_PORT"
  sed -i "s/^#\?Port .*/Port ${SSH_PORT}/" /etc/ssh/sshd_config
  systemctl restart ssh
fi

echo "==> Creating user: $BACKUP_USER"
id -u "$BACKUP_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$BACKUP_USER"

echo "==> Creating repo directory: $REPO_PATH"
mkdir -p "$REPO_PATH"
chown -R "${BACKUP_USER}:${BACKUP_USER}" "$(dirname "$REPO_PATH")"
chmod 750 "$(dirname "$REPO_PATH")" || true
chmod 700 "$REPO_PATH" || true

if [[ "$ENABLE_NFS" == "1" ]]; then
  echo "==> Installing NFS server"
  apt-get install -y nfs-kernel-server

  echo "==> Configuring /etc/exports for $NFS_NETWORK"
  # export the parent directory so you can host multiple repos if needed
  EXPORT_DIR="$(dirname "$REPO_PATH")"
  line="${EXPORT_DIR} ${NFS_NETWORK}(rw,sync,no_subtree_check,no_root_squash)"
  if ! grep -qF "$line" /etc/exports; then
    echo "$line" >> /etc/exports
  fi

  exportfs -ra
  systemctl enable --now nfs-server

  echo "NFS export enabled:"
  echo "  $line"
fi

echo
echo "DONE."
echo "Next steps:"
echo "1) Add runner SSH key for ${BACKUP_USER}:"
echo "   mkdir -p /home/${BACKUP_USER}/.ssh && chmod 700 /home/${BACKUP_USER}/.ssh"
echo "   cat <runner>.pub >> /home/${BACKUP_USER}/.ssh/authorized_keys"
echo "   chown -R ${BACKUP_USER}:${BACKUP_USER} /home/${BACKUP_USER}/.ssh"
echo "   chmod 600 /home/${BACKUP_USER}/.ssh/authorized_keys"
echo
echo "2) On runner add repo:"
echo "   repoctl.sh add-ssh repo_host \"ssh://${BACKUP_USER}@<host>:/./${REPO_PATH}\""
echo "   OR (NFS): repoctl.sh add-nfs repo_nfs <host>:${EXPORT_DIR} /mnt/repo/repo_nfs borg-repo"
