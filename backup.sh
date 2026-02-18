#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/notify.sh"

require_root

HOST="$(hostname -s)"
NOW="$(now_iso)"
ARCHIVE="full-${HOST}-${NOW}"

LOCKFILE="/var/lock/borg-toolkit.lock"
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  telegram_send "⚠️ Borg Backup: skipped (already running) on ${HOST}"
  exit 0
fi

mkdir -p "${STATE_DIR}"
LAST_SUCCESS="${STATE_DIR}/last_success"
LAST_REPORT="${STATE_DIR}/last_report"

# Error trap
current_step="init"
on_error() {
  local ec=$?
  telegram_send "❌ Borg Backup ERROR on ${HOST} (step=${current_step}, exit=${ec}). Archive=${ARCHIVE}"
  exit $ec
}
trap on_error ERR

# Start
telegram_send "▶️ Borg Backup started on ${HOST}: ${ARCHIVE}"

# Ensure mounts
current_step="mount"
"${SCRIPT_DIR}/bin/mountctl.sh" mount-all

# Collect sources
current_step="pre_hooks"
if compgen -G "${CONFIG_DIR}/hooks/pre.d/*.sh" > /dev/null; then
  for h in "${CONFIG_DIR}/hooks/pre.d/"*.sh; do
    [[ -x "$h" ]] || continue
    current_step="pre_hook:$(basename "$h")"
    "$h"
  done
fi

current_step="collect_sources"
SRC=()
shopt -s nullglob
for cfg in "${CONFIG_DIR}/sources.d/"*.conf; do
  load_conf "$cfg"
  SRC+=( "$MOUNTPOINT" )
done

[[ ${#SRC[@]} -gt 0 ]] || {
  if [[ -n "${SOURCE_PATHS:-}" ]]; then
    for p in ${SOURCE_PATHS}; do
      SRC+=( "$p" )
    done
  fi
}
[[ ${#SRC[@]} -gt 0 ]] || die "No sources configured. Add sources in ${CONFIG_DIR}/sources.d or set SOURCE_PATHS in ${CONFIG_DIR}/env"

# Excludes
EXCLUDES=()
for g in ${EXCLUDE_GLOBS:-}; do
  EXCLUDES+=( "--exclude" "*/${g}/*" )
done

# Retention
RETENTION_ARGS=(
  "--keep-within=${KEEP_WITHIN:-14d}"
  "--keep-daily=${KEEP_DAILY:-28}"
  "--keep-weekly=${KEEP_WEEKLY:-12}"
  "--keep-monthly=${KEEP_MONTHLY:--1}"
)

# Backup all repos
current_step="backup"
start_ts=$(date +%s)

REPORT="Borg report ${HOST}\nArchive: ${ARCHIVE}\n"

shopt -s nullglob
for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
  reset_repo_conf
  load_conf "$cfg"
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
  configure_repo_access

  current_step="create:${repo_name}"
  CREATE_ARGS=()
  if repo_write_only; then
    CREATE_ARGS+=(--append-only)
  else
    append_flag="$(append_only_args)"
    if [[ -n "$append_flag" ]]; then
      CREATE_ARGS+=("$append_flag")
    fi
  fi

  out_create="$(borg create \
    "${CREATE_ARGS[@]}" \
    --stats --verbose \
    --compression "${COMPRESSION:-zstd,19}" \
    $( [[ "${ONE_FILE_SYSTEM:-1}" == "1" ]] && echo "--one-file-system" ) \
    "${EXCLUDES[@]}" \
    "${repo_url}::${ARCHIVE}" \
    "${SRC[@]}" 2>&1)"

  # Extract a few useful numbers if present
  added_line="$(echo "$out_create" | grep -E "This archive:" -A5 | tail -n 1 || true)"

  if repo_write_only; then
    REPORT+="\nRepo: ${repo_name}\nWrite-only mode aktiv: prune/compact übersprungen.\n"
  else
    current_step="prune:${repo_name}"
    borg prune -v --list "$repo_url" "${RETENTION_ARGS[@]}" $(append_only_args)

    current_step="compact:${repo_name}"
    borg compact -v "$repo_url" $(append_only_args)
  fi

  current_step="stats:${repo_name}"
  repo_size="$(borg info "$repo_url" 2>/dev/null | grep -E "Repository size|Repository:" -n || true)"

  latest="$(borg list "$repo_url" 2>/dev/null | tail -n 1 || true)"

  REPORT+="\nRepo: ${repo_name}\nLatest: ${latest}\n"
done

end_ts=$(date +%s)
dur=$((end_ts - start_ts))
REPORT+="\nDuration: ${dur}s\n"

current_step="post_hooks"
if compgen -G "${CONFIG_DIR}/hooks/post.d/*.sh" > /dev/null; then
  for h in "${CONFIG_DIR}/hooks/post.d/"*.sh; do
    [[ -x "$h" ]] || continue
    current_step="post_hook:$(basename "$h")"
    "$h"
  done
fi

# Save last success timestamp
date -Is > "$LAST_SUCCESS"

# Optional success message
if [[ "${TG_SILENT_OK:-0}" != "1" ]]; then
  telegram_send "✅ Borg Backup OK on ${HOST}: ${ARCHIVE} (duration ${dur}s)"
fi

# Detailed report to Telegram (can be long; keep it reasonable)
telegram_send "$(echo -e "${REPORT}" | head -c 3500)"

echo -e "${REPORT}" > "$LAST_REPORT"
