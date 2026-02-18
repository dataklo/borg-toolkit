#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/common.sh"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/lib/notify.sh"

require_root
HOST="$(hostname -s)"
STATE_CAP_DIR="${STATE_DIR}/capacity"
mkdir -p "$STATE_CAP_DIR"

CAPACITY_BYTES="${FORECAST_CAPACITY_BYTES:-0}"
WARN_DAYS="${FORECAST_WARN_DAYS:-30}"

parse_human_size_to_bytes(){
  local value="$1" unit="$2"
  python3 - "$value" "$unit" <<'PY'
import sys
value=float(sys.argv[1].replace(',', '.'))
unit=sys.argv[2].strip().lower().replace('ib','b')
mult={
  'b':1,
  'kb':1000,'mb':1000**2,'gb':1000**3,'tb':1000**4,'pb':1000**5,
  'kib':1024,'mib':1024**2,'gib':1024**3,'tib':1024**4,'pib':1024**5,
}
# tolerate short units
if unit in ('k','m','g','t','p'):
  unit=unit+'ib'
print(int(value*mult.get(unit,1)))
PY
}

report="📈 Borg Capacity Forecast auf ${HOST}\n"

shopt -s nullglob
for cfg in "${CONFIG_DIR}/repos.d/"*.conf; do
  reset_repo_conf
  load_conf "$cfg"
  repo_name="${REPO_NAME:-$(basename "$cfg" .conf)}"
  repo_url="${REPO_URL:?Missing REPO_URL in $cfg}"
  configure_repo_access

  line="$(borg info "$repo_url" 2>/dev/null | awk -F':' '/Repository size/{print $2; exit}' | xargs || true)"
  if [[ -z "$line" ]]; then
    report+="\n⚠️ ${repo_name}: Repository size nicht lesbar"
    continue
  fi

  size_value="$(echo "$line" | awk '{print $1}')"
  size_unit="$(echo "$line" | awk '{print $2}')"
  [[ -n "$size_value" && -n "$size_unit" ]] || { report+="\n⚠️ ${repo_name}: Repository size Format unbekannt (${line})"; continue; }

  bytes="$(parse_human_size_to_bytes "$size_value" "$size_unit")"
  now="$(date +%s)"
  state_file="${STATE_CAP_DIR}/${repo_name}.state"

  if [[ -f "$state_file" ]]; then
    prev_ts="$(awk -F'=' '/^TS=/{print $2}' "$state_file")"
    prev_bytes="$(awk -F'=' '/^BYTES=/{print $2}' "$state_file")"
    if [[ -n "$prev_ts" && -n "$prev_bytes" ]] && (( now > prev_ts )) && (( bytes >= prev_bytes )); then
      delta_bytes=$((bytes - prev_bytes))
      delta_days=$(( (now - prev_ts) / 86400 ))
      (( delta_days < 1 )) && delta_days=1
      growth_per_day=$((delta_bytes / delta_days))
      human_gpd="$(numfmt --to=iec-i --suffix=B "$growth_per_day" 2>/dev/null || echo "${growth_per_day}B")"
      report+="\n${repo_name}: Größe=$(numfmt --to=iec-i --suffix=B "$bytes" 2>/dev/null || echo "${bytes}B"), Wachstum ~${human_gpd}/Tag"

      if (( CAPACITY_BYTES > 0 && growth_per_day > 0 && bytes < CAPACITY_BYTES )); then
        remaining_days=$(( (CAPACITY_BYTES - bytes) / growth_per_day ))
        report+=", Kapazitätsschätzung: ~${remaining_days} Tage bis Limit"
        if (( remaining_days < WARN_DAYS )); then
          report+=" ⚠️"
        fi
      fi
    else
      report+="\n${repo_name}: Größe=$(numfmt --to=iec-i --suffix=B "$bytes" 2>/dev/null || echo "${bytes}B"), Wachstum noch nicht berechenbar"
    fi
  else
    report+="\n${repo_name}: Größe=$(numfmt --to=iec-i --suffix=B "$bytes" 2>/dev/null || echo "${bytes}B"), erster Messpunkt"
  fi

  {
    echo "TS=${now}"
    echo "BYTES=${bytes}"
  } > "$state_file"
done

notify_send "$(echo -e "$report" | head -c 3500)"
