#!/usr/bin/env bash
set -euo pipefail
# Initialize borg repo and export key to STATE_DIR (NOT committed!)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

require_root

NAME="${1:-}"
[[ -n "$NAME" ]] || die "Usage: repoinit.sh <repo_name>"

CFG="${CONFIG_DIR}/repos.d/${NAME}.conf"
load_conf "$CFG"
configure_repo_access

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

# Ensure mount (for mount-based repos)
if [[ "${TYPE}" == "smb" || "${TYPE}" == "nfs" || "${TYPE}" == "s3" ]]; then
  /opt/borg-toolkit/bin/mountctl.sh mount-repo "$NAME"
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

echo "==> borg key export -> ${STATE_DIR}/keys/${NAME}.key"
borg key export "${REPO_URL}" "${STATE_DIR}/keys/${NAME}.key"
chmod 600 "${STATE_DIR}/keys/${NAME}.key"

echo "DONE."
echo ""
echo "================================ IMPORTANT ================================="
echo "REPO KEY: ${STATE_DIR}/keys/${NAME}.key"
echo "SAVE THIS KEY NOW (offline, password manager, printed copy)."
echo "WITHOUT THIS KEY + PASSPHRASE, RESTORE MAY BE IMPOSSIBLE."
echo "This key is intentionally not part of config exports."
echo "========================================================================="
