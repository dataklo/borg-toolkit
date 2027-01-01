#!/usr/bin/env bash
# Approve a web-created destination once, under the runner's credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
require_root
require_borg
name="${1:-}"
valid_name "$name"
[[ $# -eq 1 || ( $# -eq 2 && "$2" == --existing ) ]] || die "Usage: activate.sh NAME [--existing]"
[[ -n "${BORG_PASSPHRASE:-}" && "$BORG_PASSPHRASE" != change-me-to-a-strong-passphrase ]] ||
  die "Zuerst eine eigene BORG_PASSPHRASE in $CONFIG_DIR/env hinterlegen und offline sichern."
mkdir -p "$CONFIG_DIR/repos.d" "$STATE_DIR"
if [[ -n "${WEB_EXPECT_BINDING:-}" && ! -e "$CONFIG_DIR/repos.d/$name.conf" ]]; then
  exec 9>>"$STATE_DIR/new-target.lock"
else
  exec 9>>"$STATE_DIR/backup.lock"
fi
flock -n 9 || die "Sicherung oder Wartung läuft. Später erneut versuchen."
spec="$(python3 web/state.py activate "$name")"
mapfile -t values <<< "$spec"
kind="${values[0]}"
address="${values[1]}"
append="${values[2]}"
binding="${values[3]}"
[[ -z "${WEB_EXPECT_BINDING:-}" || "$WEB_EXPECT_BINDING" == "$binding" ]] || die "Ziel zwischenzeitlich geändert."
cfg="$CONFIG_DIR/repos.d/$name.conf"
mount="/mnt/repo/$name"
key="$CONFIG_DIR/ssh-keys/${name}_ed25519"
echo "Standort: $name ($kind) • $address"
if [[ "${2:-}" == --existing ]]; then
  echo "Vorhandenes verschlüsseltes Repository prüfen und einbinden."
else
  echo "Neues verschlüsseltes Repository initialisieren. Vorhandene Repos mit --existing einbinden."
fi
if [[ -f "$cfg" ]]; then
  grep -Fxq "WEB_BINDING=$binding" "$cfg" || die "Name bereits belegt. Keine Änderung."
  if grep -Fxq WEB_READY=1 "$cfg"; then echo "Standort schon aktiv."; exit 0; fi
fi
if [[ "$kind" == smb && ! -s "$CONFIG_DIR/creds/$name.cred" ]]; then
  die "SMB-Zugangsdaten fehlen: $CONFIG_DIR/creds/$name.cred (Rechte 600)"
fi
if [[ "$kind" == ssh ]]; then
  mkdir -p "$CONFIG_DIR/ssh-keys"
  if [[ ! -e "$key" ]]; then ssh-keygen -q -t ed25519 -N '' -f "$key" -C "borg-toolkit:$name"; fi
  echo "Diesen öffentlichen Schlüssel beim Anbieter hinterlegen und SSH-Hostschlüssel prüfen:"
  cat "$key.pub"
fi
read -rp "Zieladresse geprüft? Zum Freigeben den Standortnamen eingeben: " answer
[[ "$answer" == "$name" ]] || die "Abgebrochen."
if [[ ! -e "$cfg" ]]; then
  tmp="$(mktemp "$CONFIG_DIR/repos.d/.new.XXXXXXXX")"
  trap 'rm -f -- "$tmp"' EXIT
  {
    write_fields "REPO_NAME=$name" "TYPE=$kind" "WRITE_ONLY=$append" "WEB_BINDING=$binding"
    case "$kind" in
      local) write_fields "REPO_URL=$address" ;;
      ssh) write_fields "REPO_URL=$address" "SSH_KEY_PATH=$key" ;;
      nfs|smb)
        write_fields "REMOTE=$address" "MOUNTPOINT=$mount" "SUBDIR=$name" "REPO_URL=$mount/$name"
        if [[ "$kind" == smb ]]; then
          write_fields "OPTIONS=vers=3.0,iocharset=utf8,nosuid,nodev,noexec" "CREDENTIALS=$CONFIG_DIR/creds/$name.cred"
        else
          write_fields "OPTIONS=${NFS_DEFAULT_OPTS:-defaults},nosuid,nodev,noexec"
        fi ;;
      s3) write_fields "RCLONE_REMOTE=$address" "MOUNTPOINT=$mount" "REPO_URL=$mount" ;;
      *) die "Unbekannter Zieltyp" ;;
    esac
  } > "$tmp"
  ln "$tmp" "$cfg"
fi
sync_dashboard
if [[ "${2:-}" == --existing ]]; then
  load_conf "$cfg"
  configure_repo_access
  mount_repo "$cfg"
  borg info --json "$REPO_URL" | python3 -c 'import json,sys; mode=json.load(sys.stdin)["encryption"]["mode"]; sys.exit(0 if mode.startswith(("repokey","keyfile")) else "Verschlüsseltes Repository erforderlich")'
  mkdir -p "$STATE_DIR/keys"
  if [[ ! -e "$STATE_DIR/keys/$name.key" ]]; then
    borg key export "$REPO_URL" "$STATE_DIR/keys/$name.key"
  fi
else
  bin/repoinit.sh "$name"
fi
update_fields "$cfg" WEB_READY=1
sync_dashboard
echo "Standort $name aktiv. Schlüssel und Passphrase getrennt vom Server sichern."
echo "Probelauf: sudo /opt/borg-toolkit/backup.sh --repo $name --no-prune"
