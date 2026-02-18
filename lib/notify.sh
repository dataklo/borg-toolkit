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

ntfy_send_raw() {
  local msg="$1"
  [[ -z "${NTFY_TOPIC:-}" ]] && return 0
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
}

# Backward compatibility for existing scripts
telegram_send() {
  notify_send "$1"
}
