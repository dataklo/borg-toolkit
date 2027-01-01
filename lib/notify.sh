#!/usr/bin/env bash
set -euo pipefail

telegram_send_raw() {
  local msg="$1"
  [[ -z "${TG_BOT_TOKEN:-}" || -z "${TG_CHAT_IDS:-}" ]] && return 0

  IFS=',' read -r -a ids <<< "${TG_CHAT_IDS}"
  for chat_id in "${ids[@]}"; do
    chat_id="$(echo "$chat_id" | xargs)"
    [[ -z "$chat_id" ]] && continue
    curl -fsS -m 10 \
      -d "chat_id=${chat_id}" \
      --data-urlencode "text=${msg}" \
      "https://api.telegram.org/bot${TG_BOT_TOKEN}/sendMessage" >/dev/null || true
  done
}

ntfy_level_weight() {
  case "${1,,}" in
    error) echo 0 ;;
    warn|warning) echo 1 ;;
    info) echo 2 ;;
    success|ok) echo 3 ;;
    *) echo 2 ;;
  esac
}

ntfy_detect_level() {
  local msg="$1"
  case "$msg" in
    "❌"*) echo "error" ;;
    "⚠️"*) echo "warn" ;;
    "✅"*) echo "success" ;;
    *) echo "info" ;;
  esac
}

ntfy_should_send() {
  local msg="$1"
  local msg_level min_level msg_w min_w
  msg_level="$(ntfy_detect_level "$msg")"
  min_level="${NTFY_MIN_LEVEL:-info}"
  msg_w="$(ntfy_level_weight "$msg_level")"
  min_w="$(ntfy_level_weight "$min_level")"

  [[ "$msg_w" -le "$min_w" ]]
}

ntfy_send_raw() {
  local msg="$1"
  [[ -z "${NTFY_TOPIC:-}" ]] && return 0
  ntfy_should_send "$msg" || return 0

  local ntfy_server="${NTFY_SERVER:-https://ntfy.sh}"
  local ntfy_url="${ntfy_server%/}/${NTFY_TOPIC}"

  headers=( -H "Title: borg-toolkit" )
  if [[ -n "${NTFY_PRIORITY:-}" ]]; then
    headers+=( -H "Priority: ${NTFY_PRIORITY}" )
  fi
  if [[ -n "${NTFY_TOKEN:-}" ]]; then
    headers+=( -H "Authorization: Bearer ${NTFY_TOKEN}" )
  fi

  curl -fsS -m 10 -X POST "${headers[@]}" \
    --data-binary "$msg" \
    "$ntfy_url" >/dev/null || true
}

notify_send() {
  local msg="$1"
  telegram_send_raw "$msg"
  ntfy_send_raw "$msg"
  if [[ -f "${CONFIG_DIR:-/etc/borg-toolkit}/smtp.json" && ( "$msg" == *❌* || "$msg" == *⚠* || "$msg" == *"✅ Ressourcen"* ) ]]; then
    printf '%s' "$msg" | timeout 30s python3 -B "$TOOLKIT_DIR/web/mail_alerts.py" ||
      echo "WARN: SMTP-Versand prüfen." >&2
  fi
}

# Backward compatibility for existing scripts
telegram_send() {
  notify_send "$1"
}
