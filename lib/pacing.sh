#!/usr/bin/env bash
# Shared with backup.sh (worker table, policy and admission result).
# shellcheck disable=SC2034,SC2154
# Admission never sends a signal to an active worker.
stagger=${REPO_STAGGER_MIN:-0}
threshold=${REPO_LOAD_PERCENT:-0}
[[ "$stagger" =~ ^(0|[1-9][0-9]{0,2})$ && "$threshold" =~ ^(0|[1-9][0-9]{0,2})$ ]] || die "Invalid parallel limits"
cores=$(nproc)
previous_start=0
interval=5
gate=0
max_wait=0
read_load(){
  local load
  read -r load _ < /proc/loadavg
  printf '%s' "$load"
}

resource_event(){
  local msg
  msg="$(python3 "$SCRIPT_DIR/web/resources.py" event "$work" "$1" "$2")" || return 0
  if [[ -n "$msg" ]]; then notify_send "$msg"; fi
}

# One admission decision. Keep the existing load check independent of CPU %.
# shellcheck disable=SC2154
admission_check(){
  local active=$1 network=$2 at_limit reply
  reason="" until=0 load=""
  if (( active >= ${parallel_jobs:-999999} )); then
    reason=slot
  elif (( active && SECONDS - previous_start < stagger * 60 )); then
    reason=stagger
    until=$(( $(date +%s) + stagger*60 - SECONDS + previous_start ))
  elif (( active && threshold )); then
    load=$(read_load) || { reason=control; return; }
    [[ "$load" =~ ^[0-9]+([.][0-9]+)?$ ]] || { reason=control; return; }
    at_limit=$(LC_ALL=C awk -v current_load="$load" -v limit="$threshold" -v cores="$cores" \
      'BEGIN {print (100 * current_load >= limit * cores)}') || { reason=control; return; }
    if [[ "$at_limit" == 1 ]]; then reason=load; fi
  fi
  if [[ -z "$reason" && "$gate" == 1 ]]; then
    reply=$(python3 "$SCRIPT_DIR/web/resources.py" gate "$work" "$active" "$network" "$external") || reply=control
    if [[ "$reply" == *$'\n'* ]]; then notify_send "${reply#*$'\n'}"; fi
    case "${reply%%$'\n'*}" in
      ok) ;;
      cpu|ram|bandwidth) reason=${reply%%$'\n'*} ;;
      *) reason=control ;;
    esac
  fi
}

# workers is the associative array of child PIDs owned by backup.sh.
# shellcheck disable=SC2154
declare -A waiting_since=() waiting_for=()
pace_workers(){
  local next=$1 pid active external load until reason
  local last_reason=${waiting_for[$1]:-}
  local network=${2:-local} started=${waiting_since[$1]:-$SECONDS} delay limit=$max_wait
  admission=""
  while :; do
    active=0 external=0
    for pid in "${!workers[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        active=$((active+1))
        if [[ "${workers[$pid]}" == external ]]; then external=$((external+1)); fi
      else
        if ! wait "$pid"; then failed=1; fi
        unset 'workers[$pid]'
      fi
    done
    admission_check "$active" "$network"
    if [[ -z "$reason" && $# -gt 1 ]]; then
      if ! flock -n 7; then reason=lock; fi
    fi
    if [[ -z "$reason" ]]; then break; fi
    if [[ "$reason" == lock && "$limit" == 0 ]]; then limit=2; fi
    if [[ "$reason" != "$last_reason" ]]; then
      journal waiting "$reason" "$next" "$until" "$load"
      last_reason=$reason
    fi
    if [[ "$reason" == control ]]; then
      resource_event control "$next"
      admission=control
      break
    fi
    if [[ "$reason" == ram && "${ram_action:-wait}" == skip ]]; then
      admission=ram
      break
    fi
    delay=$interval
    if (( limit )); then
      if (( SECONDS-started >= limit )); then
        resource_event timeout "$next ($reason)"
        admission=timeout
        break
      fi
      if (( delay > limit-SECONDS+started )); then delay=$((limit-SECONDS+started)); fi
    elif [[ "$reason" == slot ]]; then
      reap
      continue
    fi
    # A paused SSH destination or a busy repository must not block other jobs.
    if [[ "$reason" == bandwidth || "$reason" == lock ]]; then
      waiting_since[$next]=$started
      waiting_for[$next]=$reason
      if (( delay < retry_delay )); then retry_delay=$delay; fi
      admission=defer
      return
    fi
    sleep "$delay"
  done
  if [[ -n "$last_reason" ]]; then journal waiting "" "$next" 0 ""; fi
}

worker_priority(){
  local pid=$BASHPID
  if (( nice_level != 0 )); then
    renice -n "$nice_level" -p "$pid" >/dev/null || resource_event control "$name (nice)"
  fi
  case "$io_class" in
    normal) ionice -c 2 -n 4 -p "$pid" || resource_event control "$name (ionice)" ;;
    low) ionice -c 2 -n 7 -p "$pid" || resource_event control "$name (ionice)" ;;
    idle) ionice -c 3 -p "$pid" || resource_event control "$name (ionice)" ;;
  esac
}
