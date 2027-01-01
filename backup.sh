#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/common.sh"
source "$SCRIPT_DIR/lib/notify.sh"

usage(){
  echo "Aufruf: backup.sh [--repo NAME | --scheduled] [--no-prune] [--jobs all|ANZAHL]"
  echo "  --repo NAME  Nur dieses Ziel manuell sichern"
  echo "  --scheduled  Nur fällige Ziele sichern (Timer)"
  echo "  --compression METHOD  none, lz4, zstd,1..22 oder auto,zstd,1..22 (dieser Lauf)"
  echo "  --jobs all  Alle ausgewählten Ziele gleichzeitig starten"
  echo "  --jobs N    Höchstens N Ziele parallel sichern (1 = nacheinander)"
  echo "  --no-prune  Archive erstellen, ohne alte Archive zu entfernen"
}

mode=manual
requested=""
no_prune=0
jobs_override=""
compression_override=""
while (( $# )); do
  case "$1" in
    --scheduled) mode=scheduled ;;
    --repo) valid_name "${2:-}"; requested="$2"; shift ;;
    --no-prune) no_prune=1 ;;
    --compression) compression_override=${2:?Kompression fehlt}; shift ;;
    --jobs)
      [[ "${2:-}" == all || "${2:-}" =~ ^[1-9][0-9]{0,8}$ ]] || { usage >&2; exit 2; }
      jobs_override=$2
      shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

require_root
mkdir -p "$STATE_DIR"
exec 9>>"$STATE_DIR/backup.lock"
chmod 644 "$STATE_DIR/backup.lock"
if ! flock -n 9; then
  # The active run records crossed calendar slots on completion. Maintenance
  # keeps its lock and the next tick will pick up the still due slots.
  if [[ "$mode" == scheduled ]]; then exit 0; fi
  notify_send "⚠️ Borg Backup: already running on $(hostname -s)"
  exit 75
fi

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
      [[ "$num" =~ ^[1-9][0-9]*$ ]] || { picked=(); break; }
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

HOST="$(hostname -s)"
ARCHIVE="full-${HOST}-$(now_iso)"
shopt -s nullglob
[[ -z "$requested" || "$mode" == manual ]] || die "--repo and --scheduled cannot be combined"
work="$(mktemp -d "$STATE_DIR/.backup.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
source_configs=("$CONFIG_DIR"/sources.d/*.conf)
sync_dashboard
python3 "$SCRIPT_DIR/web/state.py" recover
load_preferences
if ! TOOLKIT_COMPRESSION="$compression_override" python3 "$SCRIPT_DIR/web/state.py" plan "$work" "$mode" "$requested" "${COMPRESSION:-zstd,3}" "${HEALTH_MAX_AGE_HOURS:-26}"; then
  notify_send "❌ Backup-Plan ungültig auf $HOST. Zuordnung und Konfiguration prüfen."
  exit 1
fi
all_cfgs=("$CONFIG_DIR"/repos.d/*.conf)
total=${#all_cfgs[@]}
repo_cfgs=()
while IFS= read -r selected; do repo_cfgs+=("$CONFIG_DIR/repos.d/$selected.conf"); done < "$work/selected"
if [[ "$mode" == scheduled && ${#repo_cfgs[@]} == 0 ]]; then
  echo "Keine Sicherung fällig."
  exit 0
fi
if [[ -z "$requested" && "$mode" == manual && ${#repo_cfgs[@]} -gt 0 ]]; then
  select_repo_cfgs_interactive repo_cfgs
fi
names=()
for cfg in "${repo_cfgs[@]}"; do names+=("$(basename "$cfg" .conf)"); done
jobs="${jobs_override:-${REPO_PARALLEL_JOBS:-1}}"
parallel_jobs=${#names[@]}
if [[ "$jobs" != all ]]; then
  [[ "$jobs" =~ ^[1-9][0-9]{0,8}$ ]] || die "REPO_PARALLEL_JOBS must be all or a positive integer"
  if (( jobs < parallel_jobs )); then parallel_jobs=$jobs; fi
fi
python3 "$SCRIPT_DIR/web/state.py" begin "$work" "$mode" "$ARCHIVE" "${COMPRESSION:-zstd,3}" "$parallel_jobs" "${names[@]}"

step=init
post_needed=0
start=$SECONDS
report="Borg $HOST • $ARCHIVE"
declare -A workers=()
failed=0
if [[ -s "$work/blocked" ]]; then
  failed=1
  while IFS= read -r blocked; do report+=$'\n'"$blocked: error (config)"; done < "$work/blocked"
fi
reap(){
  local finished
  # A completed child may already have left Bash's job
  # table before wait -n but can still be collected by its explicit PID.
  if ! wait -n -p finished; then
    if [[ -z "${finished:-}" ]]; then
      for finished in "${!workers[@]}"; do break; done
      if ! wait "$finished"; then failed=1; fi
    else
      failed=1
    fi
  fi
  unset 'workers[$finished]'
}

finish(){
  local ec=$? hook status=ok
  trap - EXIT
  set +e
  while (( ${#workers[@]} > 0 )); do reap; done
  if (( post_needed )); then
    for hook in "$CONFIG_DIR"/hooks/post.d/*.sh; do
      [[ -x "$hook" ]] || continue
      if ! "$hook"; then ec=1; step=post_hook; fi
    done
  fi
  [[ -z "$work" ]] || rm -rf -- "$work"
  if (( ec != 0 || failed )); then
    status=error
    ec=1
  elif (( ${#repo_cfgs[@]} < total )); then
    if [[ "$mode" == scheduled ]]; then status=scheduled; else status=partial; fi
  else
    step=complete
    if ! { date -Is > "$STATE_DIR/.last_success.tmp" && mv "$STATE_DIR/.last_success.tmp" "$STATE_DIR/last_success"; }; then
      status=error
      step=state
      ec=1
    fi
  fi
  local decision
  if ! decision=$(python3 "$SCRIPT_DIR/web/state.py" finish "$status" "$step"); then
    ec=1
    step=state
    status=error
  fi
  report+=$'\n'"Status: $status • $((SECONDS-start)) s"
  printf '%s\n' "$report" | tee "$STATE_DIR/last_report"
  if (( ec )); then
    notify_send "❌ Backup fehlgeschlagen ($step) • ${report:0:3000}"
  elif [[ "${TG_SILENT_OK:-0}" != 1 ]]; then
    notify_send "✅ ${report:0:3000}"
  fi
  if [[ "$decision" == queue && "${BORG_TOOLKIT_CATCHUP:-0}" == 0 ]] &&
      { [[ "$mode" == scheduled && ! -d /run/systemd/system ]] || systemctl is-active --quiet backup.timer 2>/dev/null; }; then
    # Keep one follow-up at most. If a simultaneous timer wins the race,
    # selection under the same lock consumes the queue exactly once.
    flock -u 9
    BORG_TOOLKIT_CATCHUP=1 "$SCRIPT_DIR/backup.sh" --scheduled </dev/null || ec=1
  fi
  exit "$ec"
}
trap finish EXIT
trap 'exit 1' INT TERM HUP

(( ${#repo_cfgs[@]} )) || die "Keine aktiven Ziele. Standorte und Freigabe prüfen."
require_borg
[[ "$HOST" =~ ^[a-zA-Z0-9._-]+$ ]] || die "Invalid hostname"
echo "Sicherung von ${#names[@]} Zielen, davon bis zu $parallel_jobs gleichzeitig."
notify_send "▶️ Borg Backup started on $HOST: $ARCHIVE"

# Resolve only sources used by the selected jobs. Mount each source once.
step=sources
all_sources=()
for cfg in "${source_configs[@]}"; do
  src_name="$(basename "$cfg" .conf)"
  valid_name "$src_name"
  all_sources+=("$src_name")
done
declare -A source_paths=()
for name in "${names[@]}"; do
  selection="$(sed -n 's/^sources=//p' "$work/$name.policy")"
  selected_sources=("${all_sources[@]}")
  if [[ -n "$selection" ]]; then read -ra selected_sources <<< "$selection"; fi
  if (( ${#selected_sources[@]} )); then
    printf '%s\n' "${selected_sources[@]}" > "$work/$name.sources"
  fi
  for source_id in "${selected_sources[@]}"; do
    [[ -z "${source_paths[$source_id]+set}" ]] || continue
    source_paths[$source_id]=""
    if timeout --kill-after=15s 150s "$SCRIPT_DIR/bin/mountctl.sh" mount-source "$source_id"; then
      load_conf "$CONFIG_DIR/sources.d/$source_id.conf"
      if timeout -k 5 90 python3 "$SCRIPT_DIR/web/sourcecheck.py" "$MOUNTPOINT"; then
        source_paths[$source_id]="$MOUNTPOINT"
      else
        rc=$?
        # Existing empty sources still pass through the archive size guards.
        if [[ $rc == 3 ]] && python3 -c 'import json,sys; sys.exit(sys.argv[2] not in json.load(open(sys.argv[1])).get("lastGood",{}))' "$STATE_DIR/dashboard.json" "$name"; then
          source_paths[$source_id]="$MOUNTPOINT"
        fi
      fi
    fi
  done
done

step=pre_hook
post_needed=1
for hook in "$CONFIG_DIR"/hooks/pre.d/*.sh; do
  [[ -x "$hook" ]] || continue
  "$hook"
done

base_args=(--json)
if [[ "${ONE_FILE_SYSTEM:-1}" == 1 ]]; then base_args+=(--one-file-system); fi
read -ra globs <<< "${EXCLUDE_GLOBS:-}"
for pattern in "${globs[@]}"; do base_args+=(--exclude "*/$pattern/*"); done

# This function runs in a separate background shell per target. Never put it
# in a conditional, which would disable errexit inside the whole worker.
repo_finished(){
  local ec=$? status=ok
  trap - EXIT
  if (( ec )); then status=error; fi
  if ! python3 "$SCRIPT_DIR/web/state.py" repo "$name" "$status" "$phase" "${TYPE:-}" "$stats" "${REPO_URL:-}"; then
    ec=1
    phase=state
    status=error
  fi
  printf '%s: %s (%s)\n' "$name" "$status" "$phase" > "$work/$name.result"
  exit "$ec"
}

run_repo_backup(){
  name="$1"
  cfg="$2"
  phase=config
  stats=""
  trap repo_finished EXIT
  valid_name "$name"
  load_conf "$cfg"
  configure_repo_access
  if [[ "$TYPE" == ssh && "$network" == external && "$shaped" == 1 ]]; then
    [[ "$work$SCRIPT_DIR" != *"'"* ]] || die "Ungültiger Programmpfad"
    export BORG_RSH="python3 '$SCRIPT_DIR/web/ssh_pacing.py' '$work' $BORG_RSH"
  fi
  local keep=server append=0 option value source_id
  local -a create_args=("${base_args[@]}") SRC=()
  while IFS='=' read -r option value; do
    case "$option" in
      io) if [[ -n "$value" ]]; then io_class=$value; fi ;;
      compression) create_args+=(--compression "$value") ;;
      checkpoint) create_args+=(--checkpoint-interval "$value") ;;
      params) create_args+=(--chunker-params "$value") ;;
      upload)
        if (( value > 0 )); then
          [[ "$TYPE" == ssh ]] || die "Upload-Limit nur für SSH"
          create_args+=(--upload-ratelimit "$value")
        fi ;;
      keep) keep="$value" ;;
      append) append="$value" ;;
    esac
  done < "$work/$name.policy"
  worker_priority

  while IFS= read -r pattern; do
    create_args+=(--exclude "sh:**/$pattern")
  done < "$work/$name.excludes"

  phase=sources
  if [[ -f "$work/$name.sources" ]]; then
    while IFS= read -r source_id; do
      SRC+=("${source_paths[$source_id]}")
    done < "$work/$name.sources"
  else
    read -ra SRC <<< "${SOURCE_PATHS:-}"
  fi
  (( ${#SRC[@]} )) || die "No sources configured for $name"
  for path in "${SRC[@]}"; do
    [[ "$path" == /* && -e "$path" && -r "$path" ]] || die "Missing or unreadable source for $name: $path"
  done
  phase=mount
  journal repo "$name" running "$phase" "$TYPE" ""
  mount_repo "$cfg"

  # Keep a reservation until the whole run ends, including queued targets.
  destination="${REPO_URL:?Missing REPO_URL}"
  if [[ "$REPO_URL" == /* ]]; then
    target_path="$(realpath -m -- "$REPO_URL")"
    destination="$target_path"
    target_path="${target_path%/}/"
    for path in "${SRC[@]}"; do
      source_path="$(realpath -e -- "$path")"
      source_path="${source_path%/}/"
      [[ "$target_path" != "$source_path"* && "$source_path" != "$target_path"* ]] || die "Repository and source overlap: $name"
    done
  fi
  phase=duplicate
  key="$(printf '%s' "$destination" | sha256sum)"
  claim="$work/target-${key%% *}"
  if ! mkdir "$claim" 2>/dev/null; then
    [[ -d "$claim" ]] || { phase=state; die "Cannot reserve target $name"; }
    die "Ziel $name ist mehrfach konfiguriert. Bitte bin/doctor.sh ausführen."
  fi
  phase=identity
  check="$(python3 "$SCRIPT_DIR/web/retention.py" reserve "$name" "$work" "$REPO_URL")"
  if [[ "$check" != ok ]]; then phase="$check"; die "Repository-ID prüfen: $name ($check)"; fi
  phase=create
  journal repo "$name" running "$phase" "$TYPE" ""
  borg create "${create_args[@]}" -- "${REPO_URL:?Missing REPO_URL}::$ARCHIVE" "${SRC[@]}" > "$work/$name.json"
  stats="$work/$name.json"
  phase=guard
  check="$(python3 "$SCRIPT_DIR/web/retention.py" guard "$name" "$work")"
  if [[ "$check" != ok ]]; then
    phase="$check"
    die "Sicherheitsgrenze bei $name erreicht ($check). Alle Archive bleiben erhalten."
  fi
  if repo_write_only || (( append )); then
    phase=append
  elif (( no_prune )) || [[ "$keep" == 0 ]]; then
    phase=retained
  else
    phase=prune
    journal repo "$name" running "$phase" "$TYPE" ""
    python3 "$SCRIPT_DIR/web/retention.py" prune "$name" "$work" "$REPO_URL"
    phase=compact
    journal repo "$name" running "$phase" "$TYPE" ""
    borg compact -v "$REPO_URL"
    phase=complete
  fi
}

source "$SCRIPT_DIR/lib/pacing.sh"

read -r interval max_wait nice_level io_class ram_action gate shaped < "$work/pacing"
mkdir -p "$STATE_DIR/repo-locks"
step=backup
pending=("${!repo_cfgs[@]}")
while (( ${#pending[@]} )); do
  delayed=()
  retry_delay=$interval
  for i in "${pending[@]}"; do
    name=${names[i]}
    network=local
    if (load_conf "${repo_cfgs[i]}"; [[ "$TYPE" == ssh ]]) && ! grep -Fxq network=local "$work/$name.policy"; then
      network=external
    fi
    exec 7>>"$STATE_DIR/repo-locks/$name.lock"
    pace_workers "$name" "$network"
    if [[ -n "$admission" ]]; then
      exec 7>&-
      if [[ "$admission" == defer ]]; then delayed+=("$i"); continue; fi
      failed=1
      journal repo "$name" error "$admission" "" ""
      printf '%s: error (%s)\n' "$name" "$admission" >"$work/$name.result"
      continue
    fi
    previous_start=$SECONDS
    run_repo_backup "${names[i]}" "${repo_cfgs[i]}" &
    workers[$!]=$network
    exec 7>&-
  done
  pending=("${delayed[@]}")
  if (( ${#pending[@]} )); then sleep "$retry_delay"; fi
done
while (( ${#workers[@]} > 0 )); do reap; done
for file in "$work"/*.result; do report+=$'\n'"$(cat "$file")"; done
exit "$failed"
