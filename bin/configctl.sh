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
- Exports/imports toolkit config under ${CONFIG_DIR}
- Repo keys from ${STATE_DIR}/keys are never exported
- Exported env file has BORG_PASSPHRASE removed on purpose
USAGE
}

sanitize_env(){
  local src="$1" dst="$2"
  awk '
    BEGIN{done=0}
    /^BORG_PASSPHRASE=/{
      print "BORG_PASSPHRASE=\"\""
      done=1
      next
    }
    { print }
    END{
      if(done==0){ print "BORG_PASSPHRASE=\"\"" }
    }
  ' "$src" > "$dst"
}

export_config(){
  local out="$1"
  tmpdir="$(mktemp -d)"
  trap 'rm -rf "$tmpdir"' EXIT

  mkdir -p "$tmpdir/config"

  for d in repos.d sources.d hooks creds; do
    if [[ -d "${CONFIG_DIR}/${d}" ]]; then
      mkdir -p "$tmpdir/config/${d}"
      cp -a "${CONFIG_DIR}/${d}/." "$tmpdir/config/${d}/"
    fi
  done

  if [[ -f "${CONFIG_DIR}/env" ]]; then
    sanitize_env "${CONFIG_DIR}/env" "$tmpdir/config/env"
  fi

  cat > "$tmpdir/config/README-IMPORT.txt" <<TXT
This archive contains borg-toolkit configuration.
BORG_PASSPHRASE was intentionally removed.
Repo keys are intentionally NOT included.
After import, set BORG_PASSPHRASE in ${CONFIG_DIR}/env and run repoinit/key import steps as needed.
TXT

  tar -C "$tmpdir" -czf "$out" config
  chmod 600 "$out" || true
  echo "Exported config to: $out"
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
    OUT_PATH="${USB_MOUNTPOINT%/}/${FILE_NAME}"
    export_config "$OUT_PATH"
    echo "Config wurde auf USB kopiert: $OUT_PATH"
    ;;

  import)
    require_root
    IN="${1:-}"
    [[ -n "$IN" && -f "$IN" ]] || { usage; exit 1; }

    tmpdir="$(mktemp -d)"
    trap 'rm -rf "$tmpdir"' EXIT

    tar -C "$tmpdir" -xzf "$IN"
    [[ -d "$tmpdir/config" ]] || die "Invalid archive layout (missing config/)"

    install -d -m 0755 "${CONFIG_DIR}"
    install -d -m 0700 "${CONFIG_DIR}/creds"
    install -d -m 0755 "${CONFIG_DIR}/repos.d" "${CONFIG_DIR}/sources.d" "${CONFIG_DIR}/hooks/pre.d" "${CONFIG_DIR}/hooks/post.d"

    for d in repos.d sources.d hooks creds; do
      if [[ -d "$tmpdir/config/${d}" ]]; then
        cp -a "$tmpdir/config/${d}/." "${CONFIG_DIR}/${d}/"
      fi
    done

    if [[ -f "$tmpdir/config/env" ]]; then
      cp -f "$tmpdir/config/env" "${CONFIG_DIR}/env"
      chmod 600 "${CONFIG_DIR}/env"
    fi

    echo "Imported config from: $IN"
    echo "IMPORTANT: set BORG_PASSPHRASE in ${CONFIG_DIR}/env and restore repo keys manually."
    ;;

  *)
    usage
    exit 1
    ;;
esac
