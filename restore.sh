#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"

require_root

CONFIG_ARCHIVE=""
if [[ "${1:-}" == "--config-archive" ]]; then
  CONFIG_ARCHIVE="${2:-}"
  [[ -n "$CONFIG_ARCHIVE" ]] || die "Usage: restore.sh [--config-archive <config_export.tar.gz>]"
  shift 2
elif [[ -n "${1:-}" ]]; then
  die "Usage: restore.sh [--config-archive <config_export.tar.gz>]"
fi

if [[ -n "$CONFIG_ARCHIVE" ]]; then
  "$SCRIPT_DIR/bin/configctl.sh" import "$CONFIG_ARCHIVE"
  # Reload the restored env (including the encryption passphrase).
  source "$SCRIPT_DIR/lib/common.sh"
fi

shopt -s nullglob
cfgs=("${CONFIG_DIR}/repos.d/"*.conf)
[[ ${#cfgs[@]} -gt 0 ]] || die "No repos configured."

declare -a endpoint_keys=()
declare -A endpoint_labels=()
declare -A endpoint_repos=()

for cfg in "${cfgs[@]}"; do
  load_conf "$cfg"
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL}"

  case "${TYPE:-}" in
    local) endpoint="local:$REPO_URL"; label="Lokal → $REPO_URL" ;;
    ssh) endpoint="ssh:${REPO_URL}"; label="SSH -> ${REPO_URL}" ;;
    smb) endpoint="smb:${REMOTE}"; label="SMB -> ${REMOTE}" ;;
    nfs) endpoint="nfs:${REMOTE}"; label="NFS -> ${REMOTE}" ;;
    s3)  endpoint="s3:${RCLONE_REMOTE}"; label="S3/rclone -> ${RCLONE_REMOTE}" ;;
    *)   endpoint="other:${cfg}"; label="Other -> ${cfg}" ;;
  esac

  if [[ -z "${endpoint_labels[$endpoint]:-}" ]]; then
    endpoint_keys+=("$endpoint")
    endpoint_labels[$endpoint]="$label"
    endpoint_repos[$endpoint]=""
  fi
  endpoint_repos[$endpoint]+="${repo_name}|${repo_url}"$'\n'
done

echo "Verfügbare Endpunkte:"
for i in "${!endpoint_keys[@]}"; do
  key="${endpoint_keys[$i]}"
  echo "  [$i] ${endpoint_labels[$key]}"
done

read -rp "Endpunkt-Index auswählen: " ep_idx
[[ "$ep_idx" =~ ^(0|[1-9][0-9]*)$ ]] || die "Ungültiger Index"
selected_ep="${endpoint_keys[$ep_idx]:-}"
[[ -n "$selected_ep" ]] || die "Ungültige Auswahl."

declare -a repo_names=()
declare -a repo_urls=()

while IFS='|' read -r rn ru; do
  [[ -n "${rn:-}" && -n "${ru:-}" ]] || continue
  repo_names+=("$rn")
  repo_urls+=("$ru")
done < <(printf '%s' "${endpoint_repos[$selected_ep]}")

[[ ${#repo_urls[@]} -gt 0 ]] || die "Für den Endpunkt wurden keine Repos gefunden."

echo
echo "Repos am Endpunkt ${endpoint_labels[$selected_ep]}:"
for i in "${!repo_names[@]}"; do
  echo "  [$i] ${repo_names[$i]} -> ${repo_urls[$i]}"
done

read -rp "Repo-Index auswählen: " repo_idx
[[ "$repo_idx" =~ ^(0|[1-9][0-9]*)$ ]] || die "Ungültiger Index"
REPO="${repo_urls[$repo_idx]:-}"
[[ -n "$REPO" ]] || die "Ungültige Repo-Auswahl."

selected_name="${repo_names[$repo_idx]}"
selected_cfg="${CONFIG_DIR}/repos.d/${selected_name}.conf"
load_conf "$selected_cfg"
configure_repo_access
mount_repo "$selected_cfg"

echo
echo "Letzte Archive (max 50):"
borg list --last 50 "$REPO"
echo
read -rp "Archive name (exact): " ARCH
read -rp "Target directory: " TARGET
read -rp "Optional subpath (leave empty for all): " SUBPATH

[[ -n "$ARCH" && -n "$TARGET" ]] || die "Archiv und Ziel erforderlich"
mkdir -p -- "$TARGET"
[[ -z "$(find "$TARGET" -mindepth 1 -maxdepth 1 -print -quit)" ]] || die "Zielverzeichnis muss leer sein"
cd "$TARGET"

if [[ -n "$SUBPATH" ]]; then
  echo "Restoring subpath: $SUBPATH"
  borg extract --verbose -- "$REPO::$ARCH" "${SUBPATH#/}"
else
  borg extract --verbose "$REPO::$ARCH"
fi

echo "Restore done: $TARGET"

if [[ -z "$CONFIG_ARCHIVE" ]]; then
  read -r -p "Optional: Pfad zu config export (.tar.gz) für Wiederherstellung (leer = überspringen): " maybe_cfg
  if [[ -n "$maybe_cfg" ]]; then
    "${SCRIPT_DIR}/bin/configctl.sh" import "$maybe_cfg"
  fi
fi
