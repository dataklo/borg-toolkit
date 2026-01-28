#!/usr/bin/env bash
set -euo pipefail

telegram_send() {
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
