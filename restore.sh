#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"

require_root

# Ensure mounts for smb/s3 repos (ssh needs nothing)
"${SCRIPT_DIR}/bin/mountctl.sh" mount-all || true

echo "Configured repos:"
i=0
declare -a repo_names=()
declare -a repo_urls=()

shopt -s nullglob
for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
  load_conf "$cfg"
  repo_names+=( "${REPO_NAME:-$(basename "$cfg" .conf)}" )
  repo_urls+=( "${REPO_URL}" )
  echo "  [$i] ${repo_names[$i]} -> ${repo_urls[$i]}"
  i=$((i+1))
done

[[ ${#repo_urls[@]} -gt 0 ]] || die "No repos configured."

read -rp "Select repo index: " idx
REPO="${repo_urls[$idx]:-}"
[[ -n "$REPO" ]] || die "Invalid selection."

echo
echo "Last archives:"
borg list "$REPO" | tail -n 50
echo
read -rp "Archive name (exact): " ARCH
read -rp "Target directory: " TARGET
read -rp "Optional subpath (leave empty for all): " SUBPATH

mkdir -p "$TARGET"
cd "$TARGET"

if [[ -n "$SUBPATH" ]]; then
  echo "Restoring subpath: $SUBPATH"
  borg extract --verbose "$REPO::$ARCH" "$SUBPATH"
else
  borg extract --verbose "$REPO::$ARCH"
fi

echo "Restore done: $TARGET"
