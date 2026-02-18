#!/usr/bin/env bash
set -euo pipefail
# Initialize borg repo and export key to STATE_DIR (NOT committed!)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

require_root

REPOS_DIR="${CONFIG_DIR}/repos.d"
NAME="${1:-}"

parse_ssh_repo_url(){
  local repo_url="$1"
  local rest hostpart path
  [[ "$repo_url" == ssh://* ]] || return 1
  rest="${repo_url#ssh://}"
  [[ "$rest" == *@* ]] || return 1
  SSH_USER_PARSED="${rest%%@*}"
  rest="${rest#*@}"
  hostpart="${rest%%/*}"
  path="/${rest#*/}"
  if [[ "$hostpart" == *:* ]]; then
    SSH_HOST_PARSED="${hostpart%%:*}"
    SSH_PORT_PARSED="${hostpart##*:}"
  else
    SSH_HOST_PARSED="$hostpart"
    SSH_PORT_PARSED="22"
  fi

  if [[ "$path" == /./* ]]; then
    SSH_REPO_PATH_PARSED="${path#/./}"
    SSH_REPO_IS_RELATIVE="1"
  else
    SSH_REPO_PATH_PARSED="/${path#/}"
    SSH_REPO_IS_RELATIVE="0"
  fi
}

repo_is_initialized(){
  local repo_name="$1" cfg="$2" out rc
  load_conf "$cfg"
  configure_repo_access

  if [[ "${TYPE}" == "smb" || "${TYPE}" == "nfs" || "${TYPE}" == "s3" ]]; then
    /opt/borg-toolkit/bin/mountctl.sh mount-repo "$repo_name" >/dev/null 2>&1 || true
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
    fi
    status=$?
    if [[ "$status" -eq 1 ]]; then
      uninitialized+=("$cfg")
    fi
  done

  [[ ${#uninitialized[@]} -gt 0 ]] || die "Alle konfigurierten Repos sind bereits initialisiert."

  echo "Noch nicht initialisierte Repos:"
  idx=1
  for cfg in "${uninitialized[@]}"; do
    name="$(basename "$cfg" .conf)"
    echo "  [$idx] $name"
    idx=$((idx+1))
  done

  while true; do
    read -r -p "Select repo to initialize (number): " choice
    [[ "$choice" =~ ^[0-9]+$ ]] || { echo "Invalid selection."; continue; }
    if (( choice >= 1 && choice <= ${#uninitialized[@]} )); then
      selected_cfg="${uninitialized[$((choice-1))]}"
      selected_name="$(basename "$selected_cfg" .conf)"
      printf '%s' "$selected_name"
      return 0
    fi
    echo "Invalid selection."
  done
}

init_repo(){
  local repo_name="$1"
  local cfg="${REPOS_DIR}/${repo_name}.conf"
  load_conf "$cfg"
  configure_repo_access

  # Ensure mount (for mount-based repos)
  if [[ "${TYPE}" == "smb" || "${TYPE}" == "nfs" || "${TYPE}" == "s3" ]]; then
    /opt/borg-toolkit/bin/mountctl.sh mount-repo "$repo_name"
  fi

  if [[ "${TYPE}" == "ssh" ]]; then
    if parse_ssh_repo_url "${REPO_URL}"; then
    remote_parent_dir="$(dirname "${SSH_REPO_PATH_PARSED}")"

    local_remote_parent=""
    if [[ "${SSH_REPO_IS_RELATIVE}" == "1" ]]; then
      local_remote_parent="./${remote_parent_dir}"
    else
      local_remote_parent="${remote_parent_dir}"
    fi

    if [[ "${remote_parent_dir}" == "." || "${remote_parent_dir}" == "/" ]]; then
      echo "==> remote repo path has no creatable parent dir; skipping parent dir creation (${remote_parent_dir})"
    else
      if [[ "${SSH_REPO_IS_RELATIVE}" == "1" ]]; then
        echo "==> ensure remote parent dir (relative): ${remote_parent_dir}"
      else
        echo "==> ensure remote parent dir: ${remote_parent_dir}"
      fi

      SSH_CMD=(ssh -p "${SSH_PORT_PARSED}" -o StrictHostKeyChecking=accept-new)
      if [[ -n "${SSH_KEY_PATH:-}" ]]; then
        SSH_CMD+=( -i "${SSH_KEY_PATH}" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no )
      fi
      SSH_CMD+=( "${SSH_USER_PARSED}@${SSH_HOST_PARSED}" "mkdir -p '${local_remote_parent}'" )
      "${SSH_CMD[@]}"
    fi
    fi
  elif [[ "${TYPE}" == "smb" || "${TYPE}" == "nfs" ]]; then
    echo "==> ensure local repo dir: ${REPO_URL}"
    mkdir -p "${REPO_URL}"
  fi

  mkdir -p "${STATE_DIR}/keys"
  chmod 700 "${STATE_DIR}/keys"

  echo "==> borg init: ${REPO_URL}"
  init_args=(--encryption=repokey-blake2)
  if repo_write_only; then
    init_args+=(--append-only)
  fi
  borg init "${init_args[@]}" "${REPO_URL}"

  echo "==> borg key export -> ${STATE_DIR}/keys/${repo_name}.key"
  borg key export "${REPO_URL}" "${STATE_DIR}/keys/${repo_name}.key"
  chmod 600 "${STATE_DIR}/keys/${repo_name}.key"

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

[[ -f "${REPOS_DIR}/${NAME}.conf" ]] || die "No such repo: ${NAME}"
init_repo "$NAME"
