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

# Ensure mount (for smb/s3)
if [[ "${TYPE}" == "smb" || "${TYPE}" == "s3" ]]; then
  /opt/borg-toolkit/bin/mountctl.sh mount-repo "$NAME"
fi

mkdir -p "${STATE_DIR}/keys"
chmod 700 "${STATE_DIR}/keys"

echo "==> borg init: ${REPO_URL}"
borg init --encryption=repokey-blake2 "${REPO_URL}"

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
