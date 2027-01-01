#!/usr/bin/env bash
set -euo pipefail
# Initialize borg repo and export key to STATE_DIR (NOT committed!)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

require_root
require_borg
[[ "${BORG_PASSPHRASE:-}" != change-me-to-a-strong-passphrase ]] || die "Set a private BORG_PASSPHRASE before initialization."

REPOS_DIR="${CONFIG_DIR}/repos.d"
NAME="${1:-}"

repo_is_initialized(){
  local repo_name="$1" cfg="$2" out rc
  load_conf "$cfg"
  configure_repo_access

  if [[ "${TYPE}" == "smb" || "${TYPE}" == "nfs" || "${TYPE}" == "s3" ]]; then
    "$SCRIPT_DIR/mountctl.sh" mount-repo "$repo_name" >/dev/null || return 2
  fi

  out="$(borg info "${REPO_URL}" 2>&1)" || rc=$?
  rc="${rc:-0}"
  if [[ "$rc" -eq 0 ]]; then
    return 0
  fi

  if [[ "$out" == *"does not exist"* || "$out" == *"No repository found"* ]]; then
    return 1
  fi

  echo "WARN: Status für Repo '${repo_name}' konnte nicht ermittelt werden: ${out}" >&2
  return 2
}

select_repo_interactive(){
  local cfg_files=() uninitialized=() cfg name idx choice selected_cfg selected_name status
  mapfile -t cfg_files < <(find "$REPOS_DIR" -maxdepth 1 -type f -name '*.conf' | sort)
  [[ ${#cfg_files[@]} -gt 0 ]] || die "No repos configured."

  for cfg in "${cfg_files[@]}"; do
    name="$(basename "$cfg" .conf)"
    if repo_is_initialized "$name" "$cfg"; then
      continue
    else
      status=$?
    fi
    if [[ "$status" -eq 1 ]]; then
      uninitialized+=("$cfg")
    fi
  done

  [[ ${#uninitialized[@]} -gt 0 ]] || die "Keine eindeutig uninitialisierten Repos gefunden. Warnungen prüfen."

  echo "Noch nicht initialisierte Repos:" >&2
  idx=1
  for cfg in "${uninitialized[@]}"; do
    name="$(basename "$cfg" .conf)"
    echo "  [$idx] $name" >&2
    idx=$((idx+1))
  done

  while true; do
    read -r -p "Select repo to initialize (number): " choice
    [[ "$choice" =~ ^[0-9]+$ ]] || { echo "Invalid selection." >&2; continue; }
    if (( choice >= 1 && choice <= ${#uninitialized[@]} )); then
      selected_cfg="${uninitialized[$((choice-1))]}"
      selected_name="$(basename "$selected_cfg" .conf)"
      printf '%s' "$selected_name"
      return 0
    fi
    echo "Invalid selection." >&2
  done
}

init_repo(){
  local repo_name="$1"
  local cfg="${REPOS_DIR}/${repo_name}.conf"
  load_conf "$cfg"
  configure_repo_access

  # Borg can create missing parents through borg serve, even without shell access.
  mount_repo "$cfg"

  mkdir -p "${STATE_DIR}/keys"
  chmod 700 "${STATE_DIR}/keys"

  [[ ! -e "$STATE_DIR/keys/$repo_name.key" ]] || die "Key export already exists. Preserve it offline and verify the target."
  echo "==> borg init: ${REPO_URL}"
  init_args=(--make-parent-dirs --encryption=repokey-blake2)
  if repo_write_only; then
    init_args+=(--append-only)
  fi
  borg init "${init_args[@]}" "${REPO_URL}"

  echo "==> borg key export -> ${STATE_DIR}/keys/${repo_name}.key"
  borg key export "${REPO_URL}" "${STATE_DIR}/keys/${repo_name}.key"
  chmod 600 "${STATE_DIR}/keys/${repo_name}.key"

  if is_rsyncnet_repo; then
    echo "==> rsync.net: borg info"
    borg info --json "$REPO_URL" >/dev/null ||
      die "Repository angelegt und Schlüssel exportiert. Zugriff prüfen und mit --existing freigeben."
  fi

  echo "DONE."
  echo ""
  echo "================================ IMPORTANT ================================="
  echo "REPO KEY: ${STATE_DIR}/keys/${repo_name}.key"
  echo "SAVE THIS KEY NOW (offline, password manager, printed copy)."
  echo "WITHOUT THIS KEY + PASSPHRASE, RESTORE MAY BE IMPOSSIBLE."
  echo "Hinweis: Dieser Key kann über configctl.sh export/import mitgesichert werden."
  echo "========================================================================="
}

if [[ -z "$NAME" ]]; then
  NAME="$(select_repo_interactive)"
fi

valid_name "$NAME"
[[ -f "${REPOS_DIR}/${NAME}.conf" ]] || die "No such repo: ${NAME}"
init_repo "$NAME"
