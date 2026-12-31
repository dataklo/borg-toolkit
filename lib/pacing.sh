#!/usr/bin/env bash
# Pace additional workers, never stop an active Borg process. Once all
# workers are done, allow one new job so external load cannot starve backups.
stagger=${REPO_STAGGER_MIN:-0}
threshold=${REPO_LOAD_PERCENT:-0}
[[ "$stagger" =~ ^(0|[1-9][0-9]{0,2})$ && "$threshold" =~ ^(0|[1-9][0-9]{0,2})$ ]] || die "Invalid parallel limits"
cores=$(nproc)
previous_start=0
read_load(){
  local load
  read -r load _ < /proc/loadavg
  printf '%s' "$load"
}

# workers is the associative array of child PIDs owned by backup.sh.
# shellcheck disable=SC2154
pace_workers(){
  local next=$1 pid running reason last_reason="" load at_limit until=0
  if (( !stagger && !threshold )); then return; fi
  while (( ${#workers[@]} )); do
    running=0
    for pid in "${!workers[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then running=1; break; fi
    done
    if (( !running )); then break; fi
    load=$(read_load)
    if (( SECONDS - previous_start < stagger * 60 )); then
      reason=stagger
      until=$(( $(date +%s) + stagger*60 - SECONDS + previous_start ))
    elif (( threshold )); then
      # GNU awk reserves "load". Keep evaluation errors distinct from low load.
      [[ "$load" =~ ^[0-9]+([.][0-9]+)?$ ]] || die "Invalid CPU load"
      at_limit=$(LC_ALL=C awk -v current_load="$load" -v limit="$threshold" -v cores="$cores" \
        'BEGIN {print (100 * current_load >= limit * cores)}') || die "CPU load comparison failed"
      if [[ "$at_limit" == 0 ]]; then break; fi
      reason=load
      until=0
    else
      break
    fi
    if [[ "$reason" != "$last_reason" ]]; then
      journal waiting "$reason" "$next" "$until" "$load"
      last_reason=$reason
    fi
    sleep 5
  done
  if [[ -n "$last_reason" ]]; then journal waiting "" "" 0 ""; fi
}
