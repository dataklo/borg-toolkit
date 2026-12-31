#!/usr/bin/env bash
# Check the actual configured paths and reachability, without initializing or pruning.
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
require_root
sync_dashboard
trap 'record_check doctor "$?"' EXIT
require_borg
load_preferences
jobs="${REPO_PARALLEL_JOBS:-1}"
if [[ "$jobs" == all ]]; then jobs="alle"; fi
printf '%s • Kompression %s • Parallele Ziele %s • Warnung nach %s h\n' \
  "$(borg --version)" "${COMPRESSION:-zstd,3}" "$jobs" "${HEALTH_MAX_AGE_HOURS:-26}"
failed=0
if [[ "${BORG_PASSPHRASE:-}" == change-me-to-a-strong-passphrase ]]; then
  echo "WARNUNG: Beispielpassphrase aktiv. Bestehende Repos nur mit der bisherigen Passphrase öffnen."
  failed=1
fi

shopt -s nullglob
sources=("$CONFIG_DIR"/sources.d/*.conf)
paths=()
for cfg in "${sources[@]}"; do
  load_conf "$cfg"
  if ! bin/mountctl.sh mount-source "$(basename "$cfg" .conf)"; then failed=1; continue; fi
  paths+=("${MOUNTPOINT:?}")
done
if (( ! ${#sources[@]} )); then read -ra paths <<< "${SOURCE_PATHS:-}"; fi
if (( ! ${#paths[@]} )); then echo "Keine Quellen verfügbar"; failed=1; fi
for path in "${paths[@]}"; do
  if [[ "$path" == /* && -e "$path" && -r "$path" ]]; then
    echo "Quelle lesbar: $path"
  else
    echo "Quelle prüfen: $path"
    failed=1
  fi
done

bin/repoctl.sh validate || failed=1
declare -A identities=()
for cfg in "$CONFIG_DIR"/repos.d/*.conf; do
  name="$(basename "$cfg" .conf)"
  if id="$(
    load_conf "$cfg" || exit 1
    configure_repo_access
    mount_repo "$cfg" >&2 || exit 1
    python3 web/retention.py check "$name" "$REPO_URL"
  )" && [[ "$id" =~ ^[0-9a-f]{64}$ ]]; then
    if [[ -n "${identities[$id]:-}" ]]; then
      echo "Doppeltes Repository: $name und ${identities[$id]} haben dieselbe Borg-ID. Ziele prüfen."
      failed=1
      continue
    fi
    identities[$id]="$name"
    echo "Repo lesbar: $name"
    [[ -s "$STATE_DIR/keys/$name.key" ]] || echo "Hinweis: Kein lokaler Key-Export für $name. Offline-Kopie prüfen."
  else
    echo "Repo nicht erreichbar: $name"
    failed=1
  fi
done
exit "$failed"
