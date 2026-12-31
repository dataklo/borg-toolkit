#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

usage(){
  cat <<USAGE
Usage:
  configctl.sh export <output.tar.gz>
  configctl.sh export-usb <usb_mountpoint> [filename]
  configctl.sh import <input.tar.gz>

Notes:
- Exports/imports toolkit configuration from ${CONFIG_DIR}
- Includes recovery-critical secrets:
  - ${CONFIG_DIR}/env (including BORG_PASSPHRASE)
  - ${CONFIG_DIR}/ssh-keys (private/public keys)
  - ${STATE_DIR}/keys (Borg repo keys)
- Generated archives contain sensitive data and should be stored offline and encrypted.
USAGE
}

export_config(){
  local out="$1"
  tmpdir="$(mktemp -d)"
  trap 'rm -rf -- "$tmpdir"' EXIT

  mkdir -p "$tmpdir/config" "$tmpdir/state"

  for d in repos.d sources.d hooks creds ssh-keys; do
    if [[ -d "${CONFIG_DIR}/${d}" ]]; then
      mkdir -p "$tmpdir/config/${d}"
      cp -a "${CONFIG_DIR}/${d}/." "$tmpdir/config/${d}/"
    fi
  done

  if [[ -f "${CONFIG_DIR}/env" ]]; then
    cp -a "${CONFIG_DIR}/env" "$tmpdir/config/env"
  fi

  if [[ -d "${STATE_DIR}/keys" ]]; then
    mkdir -p "$tmpdir/state/keys"
    cp -a "${STATE_DIR}/keys/." "$tmpdir/state/keys/"
  fi

  python3 "$TOOLKIT_DIR/web/state.py" export "$tmpdir/config/web-settings.json"
  cat > "$tmpdir/README-IMPORT.txt" <<TXT
This archive contains a full borg-toolkit recovery export with secrets.
Included:
- ${CONFIG_DIR}/env (including BORG_PASSPHRASE)
- ${CONFIG_DIR}/ssh-keys (private/public SSH keys)
- ${STATE_DIR}/keys (Borg repository keys)

Handle this file as highly sensitive material.
TXT

  [[ ! -e "$out" && ! -L "$out" ]] || die "Output already exists"
  if [[ -n "$(find "$tmpdir" ! -type d ! -type f -print -quit)" ]]; then
    die "Unsupported link or special file in config"
  fi
  tar --hard-dereference -C "$tmpdir" -czf "$out" config state README-IMPORT.txt
  chmod 600 "$out"
  echo "Exported full recovery config to: $out"
}

import_config(){
  local input_file="$1"
  tmpdir="$(mktemp -d)"
  trap 'rm -rf -- "$tmpdir"' EXIT

  # The archive still has to be trusted: env, configs and hooks execute as root.
  python3 - "$input_file" <<'PY_VALIDATE'
import pathlib, sys, tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    for entry in archive:
        path = pathlib.PurePosixPath(entry.name)
        if path.is_absolute() or ".." in path.parts or not (entry.isfile() or entry.isdir()):
            sys.exit("Unsafe archive entry")
PY_VALIDATE
  tar --no-same-owner --no-same-permissions -C "$tmpdir" -xzf "$input_file"
  [[ -d "$tmpdir/config" ]] || die "Invalid archive layout (missing config/)"

  if [[ -f "$tmpdir/config/web-settings.json" ]]; then
    python3 "$TOOLKIT_DIR/web/state.py" validate "$tmpdir/config/web-settings.json"
  fi
  install -d -m 0700 "${CONFIG_DIR}"
  install -d -m 0700 "${CONFIG_DIR}/creds"
  install -d -m 0700 "${CONFIG_DIR}/ssh-keys"
  install -d -m 0755 "${CONFIG_DIR}/repos.d" "${CONFIG_DIR}/sources.d" "${CONFIG_DIR}/hooks/pre.d" "${CONFIG_DIR}/hooks/post.d"
  install -d -m 0700 "${STATE_DIR}/keys"

  for d in repos.d sources.d hooks creds ssh-keys; do
    if [[ -d "$tmpdir/config/${d}" ]]; then
      cp -a "$tmpdir/config/${d}/." "${CONFIG_DIR}/${d}/"
    fi
  done

  if [[ -f "$tmpdir/config/env" ]]; then
    cp -f "$tmpdir/config/env" "${CONFIG_DIR}/env"
    chmod 600 "${CONFIG_DIR}/env"
  fi

  if [[ -d "$tmpdir/state/keys" ]]; then
    cp -a "$tmpdir/state/keys/." "${STATE_DIR}/keys/"
    chmod 700 "${STATE_DIR}/keys" || true
    find "${STATE_DIR}/keys" -type f -exec chmod 600 {} + 2>/dev/null || true
  fi

  if [[ -d "${CONFIG_DIR}/ssh-keys" ]]; then
    chmod 700 "${CONFIG_DIR}/ssh-keys" || true
    find "${CONFIG_DIR}/ssh-keys" -type f -name '*.pub' -exec chmod 644 {} + 2>/dev/null || true
    find "${CONFIG_DIR}/ssh-keys" -type f ! -name '*.pub' -exec chmod 600 {} + 2>/dev/null || true
  fi

  if [[ -f "$tmpdir/config/web-settings.json" ]]; then
    python3 "$TOOLKIT_DIR/web/state.py" restore "$tmpdir/config/web-settings.json"
  fi
  echo "Imported full recovery config from: $input_file"
  echo "Included env, ssh-keys and repo keys are now restored."
}

CMD="${1:-}"; shift || true
case "$CMD" in
  export)
    require_root
    OUT="${1:-}"
    [[ -n "$OUT" ]] || { usage; exit 1; }
    export_config "$OUT"
    ;;

  export-usb)
    require_root
    USB_MOUNTPOINT="${1:-}"
    FILE_NAME="${2:-borg-toolkit-config-$(date +%Y%m%d-%H%M%S).tar.gz}"
    [[ -n "$USB_MOUNTPOINT" ]] || { usage; exit 1; }
    [[ -d "$USB_MOUNTPOINT" ]] || die "USB mountpoint not found: $USB_MOUNTPOINT"
    mountpoint -q "$USB_MOUNTPOINT" || die "USB not mounted"
    [[ "$FILE_NAME" != */* ]] || die "Filename must not contain a path"
    OUT_PATH="${USB_MOUNTPOINT%/}/${FILE_NAME}"
    export_config "$OUT_PATH"
    echo "Config wurde auf USB kopiert: $OUT_PATH"
    ;;

  import)
    require_root
    IN="${1:-}"
    [[ -n "$IN" && -f "$IN" ]] || { usage; exit 1; }
    import_config "$IN"
    ;;

  *)
    usage
    exit 1
    ;;
esac
