#!/usr/bin/env bash
# Append a verified release archive to the bootstrap without embedding any local state.
set -euo pipefail
[[ $# == 2 && "$2" == *.run ]] || { echo "Usage: build-installer.sh PACKAGE.tar.gz OUTPUT.run"; exit 1; }
package=$(realpath "$1")
out=$(realpath -m "$2")
cd "$(dirname "$package")"
sha256sum --check "$(basename "$package").sha256"
digest=$(sha256sum "$package")
{
  tar xOzf "$package" borg-toolkit/install-ubuntu.sh | sed "s/^payload_sha256=''$/payload_sha256='${digest%% *}'/"
  echo __BORG_TOOLKIT_ARCHIVE__
  base64 "$package"
} >"$out"
chmod 0755 "$out"
bash "$out" --verify
cd "$(dirname "$out")"
sha256sum "$(basename "$out")" >"$out.sha256"
