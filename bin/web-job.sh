#!/usr/bin/env bash
# Called only by web/runner.py with validated fields. No user-supplied flags.
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
require_root
action="$1"
name="$2"
arch="$3"
path="$4"
case "$action" in
  sync) sync_dashboard; exit ;;
  installToolkit)
    exec 9>>"$STATE_DIR/backup.lock"
    flock -n 9 || die "Sicherung läuft"
    exec 8>>"$STATE_DIR/supervise.lock"
    flock -n 8 || die "Überwachung läuft"
    exec python3 -B web/toolkit.py "$arch" "$path" ;;
  packages) exec python3 web/packages.py packages ;;
  applyPackages) exec python3 web/packages.py applyPackages "$arch" "$path" ;;
  external|integrity) exec bin/supervise.sh "$action" "$name" "$arch" ;;
  monitor|updates|safetest) exec bin/supervise.sh "$action" "$name" ;;
  enable|disable)
    systemctl "$action" --now backup.timer healthcheck.timer capacity-forecast.timer borg-supervise.timer
    sync_dashboard
    exit ;;
  backup)
    if [[ -z "$name" ]]; then exec ./backup.sh --no-prune; fi
    exec ./backup.sh --repo "$name" --no-prune ;;
  capacity) exec ./capacity-forecast.sh ;;
  doctor) exec bin/doctor.sh ;;
  smoke) exec ./restore-smoke.sh ;;
  verify) exec ./weekly-check.sh ;;
esac
valid_name "$name"
exec 9>>"$STATE_DIR/backup.lock"
flock -n 9 || die "Backup or maintenance active"
cfg="$CONFIG_DIR/repos.d/$name.conf"
load_conf "$cfg"
configure_repo_access
mount_repo "$cfg" >&2
python3 web/retention.py check "$name" "$REPO_URL" >/dev/null
case "$action" in
  archives) exec borg list --json --last 100 "$REPO_URL" ;;
  preview)
    if repo_write_only; then echo '{"protected":true}'; exit 0; fi
    exec python3 web/retention.py preview "$name" "$REPO_URL" "$arch" ;;
  browse|search) exec borg list --json-lines -- "$REPO_URL::$arch" ;;
  dryrun|restore)
    args=()
    if [[ "$action" == dryrun ]]; then
      args+=(--dry-run)
    else
      [[ "$5" =~ ^[a-f0-9]{32}$ ]] || die "Invalid job id"
      install -d -m 0700 "$STATE_DIR/restores"
      mkdir -m 0700 "$STATE_DIR/restores/$5"
      cd "$STATE_DIR/restores/$5"
    fi
    args+=(-- "$REPO_URL::$arch")
    if [[ -n "$path" ]]; then args+=("pp:$path"); fi
    exec borg extract --noacls --noxattrs --noflags "${args[@]}" ;;
  *) die "Invalid command" ;;
esac
