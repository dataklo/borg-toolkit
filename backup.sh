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

run_repo_backup() {
  local cfg="$1"
  local out_file="$2"
  load_conf "$cfg"

  local repo_name repo_url append_flag latest write_only
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
  configure_repo_access

  local create_args=()
  if repo_write_only; then
    create_args+=(--append-only)
  else
    append_flag="$(append_only_args)"
    if [[ -n "$append_flag" ]]; then
      create_args+=("$append_flag")
    fi
  fi

  borg create \
    "${create_args[@]}" \
    --stats --verbose \
    --compression "${COMPRESSION:-zstd,19}" \
    $( [[ "${ONE_FILE_SYSTEM:-1}" == "1" ]] && echo "--one-file-system" ) \
    "${EXCLUDES[@]}" \
    "${repo_url}::${ARCHIVE}" \
    "${SRC[@]}" >/dev/null

  if repo_write_only; then
    write_only="1"
  else
    write_only="0"
    borg prune -v --list "$repo_url" "${RETENTION_ARGS[@]}" $(append_only_args)
    borg compact -v "$repo_url" $(append_only_args)
  fi

  latest="$(borg list "$repo_url" 2>/dev/null | tail -n 1 || true)"

  {
    printf 'repo_name=%q\n' "$repo_name"
    printf 'write_only=%q\n' "$write_only"
    printf 'latest=%q\n' "$latest"
  } > "$out_file"
}

select_repo_cfgs_interactive(){
  local -n _cfgs_ref=$1
  local choice selected cfg idx input num
  local available=()
  local picked=()

  for cfg in "${_cfgs_ref[@]}"; do
    available+=("$cfg")
  done

  [[ ${#available[@]} -gt 0 ]] || die "No repos configured in ${CONFIG_DIR}/repos.d"

  if [[ ! -t 0 ]]; then
    return 0
  fi

  echo ""
  if read -r -p "Alle Backups anstoßen? [Y/n]: " choice; then
    case "${choice,,}" in
      ""|y|yes)
        return 0
        ;;
    esac
  fi

  echo "Verfügbare Repos:"
  idx=1
  for cfg in "${available[@]}"; do
    echo "  [${idx}] $(basename "$cfg" .conf)"
    idx=$((idx+1))
  done

  while true; do
    read -r -p "Welche Repos sichern? (Nummern kommasepariert, z. B. 1,3): " input
    [[ -n "${input:-}" ]] || { echo "Bitte mindestens ein Repo auswählen."; continue; }
    input="${input// /}"
    IFS=',' read -r -a selected <<< "$input"
    picked=()

    for num in "${selected[@]}"; do
      [[ "$num" =~ ^[0-9]+$ ]] || { picked=(); break; }
      (( num >= 1 && num <= ${#available[@]} )) || { picked=(); break; }
      cfg="${available[$((num-1))]}"
      [[ " ${picked[*]} " == *" $cfg "* ]] || picked+=("$cfg")
    done

    if (( ${#picked[@]} > 0 )); then
      _cfgs_ref=("${picked[@]}")
      echo "Ausgewählte Repos:"
      for cfg in "${_cfgs_ref[@]}"; do
        echo "  - $(basename "$cfg" .conf)"
      done
      return 0
    fi

    echo "Ungültige Auswahl. Bitte Zahlen aus der Liste angeben (z. B. 1,2)."
  done
}

parallel_jobs="${REPO_PARALLEL_JOBS:-1}"
if ! [[ "$parallel_jobs" =~ ^[1-9][0-9]*$ ]]; then
  die "REPO_PARALLEL_JOBS must be a positive integer"
fi

shopt -s nullglob
repo_cfgs=("${CONFIG_DIR}/repos.d/"*.conf)
(( ${#repo_cfgs[@]} > 0 )) || die "No repos configured in ${CONFIG_DIR}/repos.d"
select_repo_cfgs_interactive repo_cfgs

report_dir="${STATE_DIR}/run-reports/${ARCHIVE}"
mkdir -p "$report_dir"

report_files=()
active=0
for cfg in "${repo_cfgs[@]}"; do
  repo_key="$(basename "$cfg" .conf)"
  report_file="${report_dir}/${repo_key}.out"
  run_repo_backup "$cfg" "$report_file" &
  report_files+=("$report_file")
  ((active += 1))

  if (( active >= parallel_jobs )); then
    wait -n || die "One or more parallel repo jobs failed"
    ((active -= 1))
  fi
done

while (( active > 0 )); do
  wait -n || die "One or more parallel repo jobs failed"
  ((active -= 1))
done

for report_file in "${report_files[@]}"; do
  # shellcheck disable=SC1090
  source "$report_file"
  if [[ "$write_only" == "1" ]]; then
    REPORT+="\nRepo: ${repo_name}\nWrite-only mode aktiv: prune/compact übersprungen.\n"
  fi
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
