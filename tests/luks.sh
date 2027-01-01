#!/usr/bin/env bash
# Disposable GitHub Actions VM only. No formatting of host block devices.
set -euo pipefail
[[ $EUID == 0 && ${1:-} == --disposable-vm && ! -e /mnt/toolkit-test ]] || exit 1
umask 077
file=$(mktemp /var/tmp/toolkit.XXXXXXXX)
key=$(mktemp /run/toolkit.XXXXXXXX)
trap 'rm -f -- "$key"' EXIT
head -c 64 /dev/urandom > "$key"
truncate -s 1G "$file"
cryptsetup luksFormat --batch-mode --key-file "$key" "$file"
cryptsetup open --key-file "$key" "$file" toolkit-test
mkfs.ext4 -q /dev/mapper/toolkit-test
mkdir /mnt/toolkit-test
mount /dev/mapper/toolkit-test /mnt/toolkit-test
swapoff -a
mkdir /mnt/toolkit-test/tmp
if [[ ${2:-} == --installer ]]; then
  for path in /etc/borg-toolkit /var/lib/borg-toolkit /var/lib/borg-toolkit-web; do
    mkdir "$path" "/mnt/toolkit-test/${path//\//-}"
    mount --bind "/mnt/toolkit-test/${path//\//-}" "$path"
  done
fi
