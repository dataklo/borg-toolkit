#!/usr/bin/env bash
set -euo pipefail
# Manage repo targets (SSH / SMB / S3 via rclone mount)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1090
source "${SCRIPT_DIR}/../lib/common.sh"

CMD="${1:-}"; shift || true
REPOS_DIR="${CONFIG_DIR}/repos.d"

usage(){
  cat <<EOF
Usage:
  repoctl.sh list
  repoctl.sh add-ssh [--write-only] <name> <repo_url>
  repoctl.sh add-ssh-interactive
  repoctl.sh add-borgbase-interactive [--write-only]
  repoctl.sh add-rsyncnet-interactive [--write-only]
  repoctl.sh add-hetzner-interactive [--write-only]
  repoctl.sh add-smb [--write-only] <name> <//host/share> <mountpoint> <subdir> [opts] [credfile]
  repoctl.sh add-nfs [--write-only] <name> <host:/export/path> <mountpoint> <subdir> [opts]
  repoctl.sh add-nfs-interactive
  repoctl.sh add-s3 [--write-only] <name> <rclone_remote> <mountpoint> [rclone_opts]
  repoctl.sh update <name> key=value [key=value...]
  repoctl.sh validate [name]
  repoctl.sh profile <hetzner|borgbase|rsyncnet>
  repoctl.sh remove [name]
  repoctl.sh purge <name> --i-know-what-im-doing <name>

Notes:
- NFS opts default: NFS_DEFAULT_OPTS from env (fstab-only options are ignored on live mounts)
- S3 repos are mounted via systemd: rclone-mount@<name>.service
- purge deletes the repo directory for SMB/S3 mounts only. SSH purge is intentionally not supported.

Examples:
  repoctl.sh add-ssh hetzner "ssh://u12345@u12345.your-storagebox.de:23/./home/borg/repo"
  repoctl.sh add-smb repo_smb //10.0.0.20/backups /mnt/repo/repo_smb borg-repo "vers=3.0,nofail" /etc/borg-toolkit/creds/repo_smb.cred
  repoctl.sh add-s3  repo_s3 "s3remote:bucket/borg-repo" /mnt/repo/repo_s3 "--vfs-cache-mode writes --dir-cache-time 60s"
EOF
}

prompt_required(){
  local var_name="$1" prompt="$2" default_val="${3:-}" input=""
  while true; do
    if [[ -n "$default_val" ]]; then
      read -r -p "$prompt [$default_val]: " input
      input="${input:-$default_val}"
    else
      read -r -p "$prompt: " input
    fi
    if [[ -n "$input" ]]; then
      printf -v "$var_name" '%s' "$input"
      return 0
    fi
    echo "Value is required."
  done
}

prompt_yes_no(){
  local prompt="$1" default="${2:-n}" ans
  while true; do
    read -r -p "$prompt [y/N]: " ans
    ans="${ans:-$default}"
    case "${ans,,}" in
      y|yes) return 0 ;;
      n|no) return 1 ;;
      *) echo "Please answer y or n." ;;
    esac
  done
}

prompt_optional(){
  local var_name="$1" prompt="$2" default_val="${3:-}" input=""
  if [[ -n "$default_val" ]]; then
    read -r -p "$prompt [$default_val]: " input
    input="${input:-$default_val}"
  else
    read -r -p "$prompt: " input
  fi
  printf -v "$var_name" '%s' "$input"
}

set_repo_capacity_gb(){
  local cfg="$1" raw_capacity_gb="${2:-}" capacity_gb capacity_bytes
  require_cmd python3
  capacity_gb="${raw_capacity_gb// /}"
  [[ -n "$capacity_gb" ]] || return 0
  [[ "$capacity_gb" =~ ^[0-9]+([.][0-9]+)?$ ]] || die "Ungültiger Wert für maximale Repo-Größe: ${raw_capacity_gb} (erwartet GB, z.B. 500 oder 500.5)"

  capacity_bytes="$(python3 - "$capacity_gb" <<'PY_BYTES'
import sys
v=float(sys.argv[1])
if v <= 0:
    raise SystemExit(1)
print(int(v*(1024**3)))
PY_BYTES
)" || die "Ungültiger Wert für maximale Repo-Größe: ${raw_capacity_gb}"

  local tmp
  tmp="$(mktemp)"
  cp "$cfg" "$tmp"
  if grep -qE '^REPO_CAPACITY_BYTES=' "$tmp"; then
    sed -i "s|^REPO_CAPACITY_BYTES=.*|REPO_CAPACITY_BYTES=\"${capacity_bytes}\"|g" "$tmp"
  else
    echo "REPO_CAPACITY_BYTES=\"${capacity_bytes}\"" >>"$tmp"
  fi
  if grep -qE '^REPO_CAPACITY_GB=' "$tmp"; then
    sed -i "s|^REPO_CAPACITY_GB=.*|REPO_CAPACITY_GB=\"${capacity_gb}\"|g" "$tmp"
  else
    echo "REPO_CAPACITY_GB=\"${capacity_gb}\"" >>"$tmp"
  fi
  mv "$tmp" "$cfg"
}


setup_repo_write_only(){
  local cfg="$1"
  local tmp
  tmp="$(mktemp)"
  cp "$cfg" "$tmp"
  if grep -qE "^WRITE_ONLY=" "$tmp"; then
    sed -i "s|^WRITE_ONLY=.*|WRITE_ONLY=\"1\"|g" "$tmp"
  else
    echo "WRITE_ONLY=\"1\"" >>"$tmp"
  fi
  mv "$tmp" "$cfg"
  echo "WRITE_ONLY aktiviert für $(basename "$cfg" .conf)."
}

apply_write_only_if_requested(){
  local cfg="$1" enabled="${2:-0}"
  if [[ "$enabled" == "1" ]]; then
    setup_repo_write_only "$cfg"
  fi
}

save_repo_ssh(){
  local name="$1" repo_url="$2" key_file="${3:-}"
  valid_name "$name"
  mkdir -p "$REPOS_DIR"
  local cfg="${REPOS_DIR}/${name}.conf"
  [[ ! -f "$cfg" ]] || die "Repo exists: $name"
  {
    printf 'REPO_NAME="%s"\n' "$name"
    printf 'TYPE="ssh"\n'
    printf 'REPO_URL="%s"\n' "$repo_url"
    if [[ -n "$key_file" ]]; then
      printf 'SSH_KEY_PATH="%s"\n' "$key_file"
    fi
  } >"$cfg"
  echo "Added repo: $name (ssh)"
}

save_repo_nfs(){
  local name="$1" remote="$2" mountpoint="$3" subdir="$4" opts="$5"
  valid_name "$name"
  mkdir -p "$REPOS_DIR"
  local cfg="${REPOS_DIR}/${name}.conf"
  [[ ! -f "$cfg" ]] || die "Repo exists: $name"
  cat >"$cfg" <<EOF
REPO_NAME="$name"
TYPE="nfs"
REMOTE="$remote"
MOUNTPOINT="$mountpoint"
SUBDIR="$subdir"
OPTIONS="$opts"
REPO_URL="${mountpoint}/${subdir}"
EOF
  echo "Added repo: $name (nfs)"
}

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
  SSH_REPO_PATH_PARSED="${path#/./}"
  SSH_REPO_PATH_PARSED="/${SSH_REPO_PATH_PARSED#/}"
}

validate_repo_cfg(){
  local cfg="$1"
  local name err=0
  load_conf "$cfg"
  name="${REPO_NAME:-$(basename "$cfg" .conf)}"

  [[ -n "${TYPE:-}" ]] || { echo "❌ ${name}: TYPE fehlt"; return 1; }
  [[ -n "${REPO_URL:-}" ]] || { echo "❌ ${name}: REPO_URL fehlt"; return 1; }

  case "${TYPE}" in
    ssh)
      [[ "${REPO_URL}" == ssh://* ]] || { echo "❌ ${name}: ungültige SSH REPO_URL"; err=1; }
      if [[ -n "${SSH_KEY_PATH:-}" && ! -f "${SSH_KEY_PATH}" ]]; then
        echo "❌ ${name}: SSH_KEY_PATH existiert nicht (${SSH_KEY_PATH})"
        err=1
      fi
      ;;
    smb)
      [[ -n "${REMOTE:-}" && -n "${MOUNTPOINT:-}" && -n "${SUBDIR:-}" ]] || { echo "❌ ${name}: SMB Pflichtfelder fehlen"; err=1; }
      ;;
    nfs)
      [[ -n "${REMOTE:-}" && -n "${MOUNTPOINT:-}" && -n "${SUBDIR:-}" ]] || { echo "❌ ${name}: NFS Pflichtfelder fehlen"; err=1; }
      ;;
    s3)
      [[ -n "${RCLONE_REMOTE:-}" && -n "${MOUNTPOINT:-}" ]] || { echo "❌ ${name}: S3 Pflichtfelder fehlen"; err=1; }
      ;;
    *)
      echo "❌ ${name}: unbekannter TYPE=${TYPE}"
      err=1
      ;;
  esac

  if [[ "${WRITE_ONLY:-0}" == "1" ]]; then
    echo "ℹ️  ${name}: WRITE_ONLY aktiv (prune/compact werden in backup.sh übersprungen)."
  fi

  if [[ "$err" -eq 0 ]]; then
    echo "✅ ${name}: Konfiguration valide"
  fi
  return "$err"
}

show_provider_profile(){
  local provider="$1"
  case "${provider,,}" in
    hetzner)
      cat <<TXT
Provider-Profil: Hetzner Storage Box
- URL Schema: ssh://<user>@<host>:23/./home/<subdir>
- Empfehlung: add-hetzner-interactive [--write-only]
TXT
      ;;
    borgbase)
      cat <<TXT
Provider-Profil: BorgBase
- URL Schema: ssh://<repoid>@<repoid>.repo.borgbase.com/./repo
- Empfehlung: add-borgbase-interactive [--write-only]
TXT
      ;;
    rsyncnet|rsync.net)
      cat <<TXT
Provider-Profil: rsync.net
- URL Schema: ssh://<user>@<user>.rsync.net:22/./borg/<repo-name>
- Empfehlung: add-rsyncnet-interactive [--write-only]
TXT
      ;;
    *)
      die "Unknown provider profile: $provider"
      ;;
  esac
}

interactive_add_ssh(){
  require_root
  local name host port user base_dir key_dir key_file repo_url capacity_gb
  prompt_required name "Repo-Name"
  valid_name "$name"

  key_dir="${CONFIG_DIR}/ssh-keys"
  key_file="${key_dir}/${name}_ed25519"
  mkdir -p "$key_dir"
  chmod 700 "$key_dir" || true

  if [[ -f "$key_file" ]]; then
    echo "SSH key already exists: $key_file"
  else
    echo "Generating SSH key for repo '$name' ..."
    ssh-keygen -t ed25519 -N "" -C "borg-toolkit:${name}" -f "$key_file" >/dev/null
    chmod 600 "$key_file" || true
    chmod 644 "${key_file}.pub" || true
  fi

  echo
  echo "=== Public key (copy this to remote authorized_keys) ==="
  cat "${key_file}.pub"
  echo "========================================================="
  echo

  prompt_required host "Remote Host/IP"
  prompt_required port "Remote SSH Port" "22"
  prompt_required user "Remote SSH User" "backup"
  prompt_required base_dir "Remote Base Dir (Borg Repo Pfad, z.B. /srv/borg/repo1)"

  base_dir="/${base_dir#/}"
  repo_url="ssh://${user}@${host}:${port}/./${base_dir#/}"
  save_repo_ssh "$name" "$repo_url" "$key_file"
  prompt_optional capacity_gb "Maximale Repo-Größe in GB (optional, z.B. 500)"
  set_repo_capacity_gb "${REPOS_DIR}/${name}.conf" "$capacity_gb"
  if prompt_yes_no "Soll dieses Repo als Write-Only (append-only) konfiguriert werden?" "n"; then
    setup_repo_write_only "${REPOS_DIR}/${name}.conf"
  fi
  echo "SSH repo configured as: $repo_url"
  echo "Stored SSH key path: $key_file"
}

interactive_add_borgbase(){
  require_root
  local forced_write_only="${1:-0}"
  local name key_dir key_file repo_url capacity_gb

  echo "Interaktiver BorgBase-Assistent"
  prompt_required name "Repo-Name" "borgbase"
  valid_name "$name"

  key_dir="${CONFIG_DIR}/ssh-keys"
  key_file="${key_dir}/${name}_borgbase_ed25519"
  mkdir -p "$key_dir"
  chmod 700 "$key_dir" || true

  if [[ -f "$key_file" ]]; then
    echo "SSH key already exists: $key_file"
  else
    echo "Generating BorgBase SSH key for '$name' ..."
    ssh-keygen -t ed25519 -N "" -C "borg-toolkit:borgbase:${name}" -f "$key_file" >/dev/null
    chmod 600 "$key_file" || true
    chmod 644 "${key_file}.pub" || true
  fi

  echo
  echo "=== Public key (bei BorgBase hinterlegen) ==="
  cat "${key_file}.pub"
  echo "================================================"
  echo

  prompt_required repo_url "BorgBase REPO_URL (z. B. ssh://odx2p851@odx2p851.repo.borgbase.com/./repo)"
  [[ "$repo_url" == ssh://* ]] || die "Ungültige REPO_URL: muss mit ssh:// beginnen"
  save_repo_ssh "$name" "$repo_url" "$key_file"
  prompt_optional capacity_gb "Maximale Repo-Größe in GB (optional, z.B. 500)"
  set_repo_capacity_gb "${REPOS_DIR}/${name}.conf" "$capacity_gb"

  if [[ "$forced_write_only" == "1" ]] || prompt_yes_no "Soll dieses Repo als Write-Only (append-only) konfiguriert werden?" "n"; then
    setup_repo_write_only "${REPOS_DIR}/${name}.conf"
  fi

  echo "BorgBase repo configured as: $repo_url"
  echo "Stored SSH key path: $key_file"

  if ! prompt_yes_no "Soll jetzt die Initialisierung (borg init + Key-Export) gestartet werden?" "y"; then
    echo "Übersprungen. Später manuell ausführen: /opt/borg-toolkit/bin/repoinit.sh ${name}"
    return 0
  fi

  /opt/borg-toolkit/bin/repoinit.sh "$name"
}

interactive_add_rsyncnet(){
  require_root
  local forced_write_only="${1:-0}"
  local name user host port base_dir key_dir key_file repo_url capacity_gb

  echo "Interaktiver rsync.net-Assistent"
  prompt_required name "Repo-Name" "rsyncnet"
  valid_name "$name"
  prompt_required user "rsync.net SSH-User"
  prompt_required host "rsync.net Host" "${user}.rsync.net"
  prompt_required port "SSH-Port" "22"
  prompt_required base_dir "Repo-Unterverzeichnis unter Home" "borg/${name}"

  key_dir="${CONFIG_DIR}/ssh-keys"
  key_file="${key_dir}/${name}_rsyncnet_ed25519"
  mkdir -p "$key_dir"
  chmod 700 "$key_dir" || true

  if [[ -f "$key_file" ]]; then
    echo "SSH key already exists: $key_file"
  else
    echo "Generating rsync.net SSH key for '$name' ..."
    ssh-keygen -t ed25519 -N "" -C "borg-toolkit:rsyncnet:${name}" -f "$key_file" >/dev/null
    chmod 600 "$key_file" || true
    chmod 644 "${key_file}.pub" || true
  fi

  echo
  echo "=== Public key (bei rsync.net hinterlegen) ==="
  cat "${key_file}.pub"
  echo "==============================================="
  echo

  base_dir="/${base_dir#/}"
  repo_url="ssh://${user}@${host}:${port}/./${base_dir#/}"
  save_repo_ssh "$name" "$repo_url" "$key_file"
  prompt_optional capacity_gb "Maximale Repo-Größe in GB (optional, z.B. 500)"
  set_repo_capacity_gb "${REPOS_DIR}/${name}.conf" "$capacity_gb"

  if [[ "$forced_write_only" == "1" ]] || prompt_yes_no "Soll dieses Repo als Write-Only (append-only) konfiguriert werden?" "n"; then
    setup_repo_write_only "${REPOS_DIR}/${name}.conf"
  fi

  echo "rsync.net repo configured as: $repo_url"
  echo "Stored SSH key path: $key_file"
}

interactive_add_hetzner(){
  require_root
  local forced_write_only="${1:-0}"
  local name host port user base_dir key_dir key_file repo_url key_type key_bits key_label write_only capacity_gb

  echo "Interaktiver Hetzner-Standort-Assistent"
  echo ""
  prompt_required name "Name für den Remote-Standort"
  valid_name "$name"

  key_dir="${CONFIG_DIR}/ssh-keys"
  key_file="${key_dir}/${name}_ssh"
  mkdir -p "$key_dir"
  chmod 700 "$key_dir" || true

  echo "Hinweis: Ed25519-Keys sind kurz, aber kryptografisch sehr stark."
  echo "Wenn du explizit einen längeren Key möchtest, nutze RSA 4096."
  read -r -p "SSH-Key-Typ [rsa4096/ed25519] (Default: rsa4096): " key_type
  key_type="${key_type:-rsa4096}"
  case "${key_type,,}" in
    rsa4096|rsa)
      key_type="rsa"
      key_bits="4096"
      key_label="RSA 4096"
      ;;
    ed25519)
      key_type="ed25519"
      key_bits=""
      key_label="Ed25519"
      ;;
    *)
      die "Ungültiger SSH-Key-Typ: ${key_type} (erlaubt: rsa4096, ed25519)"
      ;;
  esac

  if [[ -f "$key_file" ]]; then
    echo "SSH-Key für Standort '$name' existiert bereits: $key_file"
  else
    echo "Generiere standort-spezifischen ${key_label}-SSH-Key für '$name' ..."
    if [[ "$key_type" == "rsa" ]]; then
      ssh-keygen -t rsa -b "$key_bits" -o -a 100 -N "" -C "borg-toolkit:hetzner:${name}" -f "$key_file" >/dev/null
    else
      ssh-keygen -t ed25519 -a 100 -N "" -C "borg-toolkit:hetzner:${name}" -f "$key_file" >/dev/null
    fi
    chmod 600 "$key_file" || true
    chmod 644 "${key_file}.pub" || true
  fi

  echo
  echo "=== Public Key (bei Hetzner hinterlegen) ==="
  cat "${key_file}.pub"
  echo "============================================"
  echo

  prompt_required host "Hetzner Host (z.B. u12345.your-storagebox.de)"
  prompt_required port "SSH-Port" "23"
  prompt_required user "SSH-User" "u12345"
  prompt_required base_dir "Hetzner Unterverzeichnis unter /home (z.B. borg/borg-local-a oder /home/borg/borg-local-a)"

  base_dir="${base_dir#/}"
  base_dir="${base_dir%/}"
  [[ -n "${base_dir}" ]] || die "Ungültiges Hetzner-Unterverzeichnis. Bitte z.B. borg/repo-a angeben."

  if [[ "${base_dir}" == home/* ]]; then
    base_dir="/${base_dir}"
  else
    base_dir="/home/${base_dir}"
  fi
  repo_url="ssh://${user}@${host}:${port}/./${base_dir#/}"
  save_repo_ssh "$name" "$repo_url" "$key_file"
  prompt_optional capacity_gb "Maximale Repo-Größe in GB (optional, z.B. 500)"
  set_repo_capacity_gb "${REPOS_DIR}/${name}.conf" "$capacity_gb"
  echo "Remote Hetzner-Standort konfiguriert: $repo_url"
  echo "SSH-Key für diesen Standort: $key_file"

  write_only="0"
  if [[ "$forced_write_only" == "1" ]]; then
    write_only="1"
    echo "WRITE_ONLY ist per Option erzwungen (--write-only)."
  elif prompt_yes_no "Soll dieses Repo als Write-Only (append-only) konfiguriert werden?" "y"; then
    write_only="1"
  fi
  if [[ "$write_only" == "1" ]]; then
    setup_repo_write_only "${REPOS_DIR}/${name}.conf"
    echo "Hinweis: Für Write-Only muss auf dem Ziel der append-only Modus gesetzt sein."
  fi

  echo
  echo "WICHTIG: Hinterlege den obigen Public Key zuerst im Hetzner Storage Box / SSH-Key-Panel."
  if ! prompt_yes_no "Soll jetzt die Initialisierung (borg init + Key-Export) gestartet werden?" "y"; then
    echo "Übersprungen. Später manuell ausführen: /opt/borg-toolkit/bin/repoinit.sh ${name}"
    return 0
  fi

  while true; do
    if /opt/borg-toolkit/bin/repoinit.sh "$name"; then
      break
    fi
    echo "Initiale Einrichtung fehlgeschlagen."
    if prompt_yes_no "Soll die Initialisierung erneut versucht werden?" "n"; then
      continue
    fi
    echo "Initialisierung abgebrochen oder weiterhin fehlgeschlagen."
    return 1
  done
}

interactive_add_nfs(){
  require_root
  local name remote mountpoint subdir opts capacity_gb
  prompt_required name "Repo-Name"
  valid_name "$name"
  prompt_required remote "NFS Remote (host:/export/path)"
  prompt_required mountpoint "Lokaler Mountpoint" "/mnt/repo/${name}"
  prompt_required subdir "Unterordner für diese Borg-Instanz" "borg-repo"
  prompt_required opts "NFS Optionen" "${NFS_DEFAULT_OPTS:-defaults}"
  save_repo_nfs "$name" "$remote" "$mountpoint" "$subdir" "$opts"
  prompt_optional capacity_gb "Maximale Repo-Größe in GB (optional, z.B. 500)"
  set_repo_capacity_gb "${REPOS_DIR}/${name}.conf" "$capacity_gb"
  if prompt_yes_no "Soll dieses Repo als Write-Only (append-only) konfiguriert werden?" "n"; then
    setup_repo_write_only "${REPOS_DIR}/${name}.conf"
  fi
  echo "NFS repo configured: ${mountpoint}/${subdir}"
}

interactive_remove(){
  require_root
  local selected cfg_files idx name cfg choice
  mapfile -t cfg_files < <(find "$REPOS_DIR" -maxdepth 1 -type f -name '*.conf' | sort)
  [[ ${#cfg_files[@]} -gt 0 ]] || die "No repos configured."

  echo "Configured repos:"
  idx=1
  for cfg in "${cfg_files[@]}"; do
    name="$(basename "$cfg" .conf)"
    echo "  [$idx] $name"
    idx=$((idx+1))
  done

  while true; do
    read -r -p "Select repo to remove (number): " choice
    [[ "$choice" =~ ^[0-9]+$ ]] || { echo "Invalid selection."; continue; }
    if (( choice >= 1 && choice <= ${#cfg_files[@]} )); then
      cfg="${cfg_files[$((choice-1))]}"
      selected="$(basename "$cfg" .conf)"
      break
    fi
    echo "Invalid selection."
  done

  echo "Selected: $selected"
  if ! prompt_yes_no "Remove repo config '$selected'?" "n"; then
    echo "Aborted."
    return 0
  fi

  load_conf "$cfg"
  rm -f "$cfg"
  echo "Removed repo config: $selected"

  if ! prompt_yes_no "Also delete repository data and repo folders?" "n"; then
    return 0
  fi

  case "${TYPE}" in
    ssh)
      if parse_ssh_repo_url "${REPO_URL}"; then
        if prompt_yes_no "Delete remote path ${SSH_REPO_PATH_PARSED} on ${SSH_USER_PARSED}@${SSH_HOST_PARSED}:${SSH_PORT_PARSED}?" "n"; then
          ssh -p "${SSH_PORT_PARSED}" -o StrictHostKeyChecking=accept-new "${SSH_USER_PARSED}@${SSH_HOST_PARSED}" "rm -rf --one-file-system '${SSH_REPO_PATH_PARSED}'"
          echo "Deleted remote SSH repo path: ${SSH_REPO_PATH_PARSED}"
        fi
      else
        echo "Could not parse REPO_URL (${REPO_URL}). Delete remote data manually."
      fi
      ;;
    nfs|smb)
      /opt/borg-toolkit/bin/mountctl.sh mount-repo "$selected" || true
      if [[ -n "${REPO_URL:-}" && -d "${REPO_URL}" ]]; then
        rm -rf --one-file-system "${REPO_URL}"
        echo "Deleted repo directory: ${REPO_URL}"
      fi
      if [[ -n "${MOUNTPOINT:-}" && -d "${MOUNTPOINT}" ]]; then
        rmdir "${MOUNTPOINT}" 2>/dev/null || true
      fi
      ;;
    s3)
      systemctl stop "rclone-mount@${selected}.service" || true
      if [[ -n "${MOUNTPOINT:-}" && -d "${MOUNTPOINT}" ]]; then
        rm -rf --one-file-system "${MOUNTPOINT}"
        echo "Deleted mountpoint: ${MOUNTPOINT}"
      fi
      ;;
    *)
      echo "Unknown repo type '${TYPE}'. Data deletion skipped."
      ;;
  esac
}

case "$CMD" in
  list)
    ls -1 "$REPOS_DIR" 2>/dev/null | sed 's/\.conf$//' || true
    ;;

  add-ssh)
    require_root
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    fi
    NAME="${1:-}"; REPO_URL="${2:-}"
    [[ -n "$NAME" && -n "$REPO_URL" ]] || { usage; exit 1; }
    save_repo_ssh "$NAME" "$REPO_URL"
    apply_write_only_if_requested "${REPOS_DIR}/${NAME}.conf" "$WRITE_ONLY_MODE"
    ;;

  add-ssh-interactive)
    interactive_add_ssh
    ;;

  add-borgbase-interactive)
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    elif [[ -n "${1:-}" ]]; then
      usage; exit 1
    fi
    interactive_add_borgbase "$WRITE_ONLY_MODE"
    ;;

  add-rsyncnet-interactive)
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    elif [[ -n "${1:-}" ]]; then
      usage; exit 1
    fi
    interactive_add_rsyncnet "$WRITE_ONLY_MODE"
    ;;

  add-hetzner-interactive)
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    elif [[ -n "${1:-}" ]]; then
      usage; exit 1
    fi
    interactive_add_hetzner "$WRITE_ONLY_MODE"
    ;;

  add-smb)
    require_root
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    fi
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; SUBDIR="${4:-}"; OPTS="${5:-vers=3.0,iocharset=utf8,nofail}"; CREDFILE="${6:-${CONFIG_DIR}/creds/${NAME}.cred}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" && -n "$SUBDIR" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="smb"
REMOTE="$REMOTE"
MOUNTPOINT="$MOUNTPOINT"
SUBDIR="$SUBDIR"
OPTIONS="$OPTS"
CREDENTIALS="$CREDFILE"
REPO_URL="${MOUNTPOINT}/${SUBDIR}"
EOF
    echo "Added repo: $NAME (smb)"
    apply_write_only_if_requested "${REPOS_DIR}/${NAME}.conf" "$WRITE_ONLY_MODE"
    ;;


  add-nfs)
    require_root
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    fi
    NAME="${1:-}"; REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; SUBDIR="${4:-}"; OPTS="${5:-${NFS_DEFAULT_OPTS:-defaults}}"
    [[ -n "$NAME" && -n "$REMOTE" && -n "$MOUNTPOINT" && -n "$SUBDIR" ]] || { usage; exit 1; }
    save_repo_nfs "$NAME" "$REMOTE" "$MOUNTPOINT" "$SUBDIR" "$OPTS"
    apply_write_only_if_requested "${REPOS_DIR}/${NAME}.conf" "$WRITE_ONLY_MODE"
    ;;

  add-nfs-interactive)
    interactive_add_nfs
    ;;

  add-s3)
    require_root
    WRITE_ONLY_MODE="0"
    if [[ "${1:-}" == "--write-only" ]]; then
      WRITE_ONLY_MODE="1"
      shift
    fi
    NAME="${1:-}"; RCLONE_REMOTE="${2:-}"; MOUNTPOINT="${3:-}"; RCLONE_OPTS="${4:-"--vfs-cache-mode writes --dir-cache-time 60s"}"
    [[ -n "$NAME" && -n "$RCLONE_REMOTE" && -n "$MOUNTPOINT" ]] || { usage; exit 1; }
    valid_name "$NAME"
    mkdir -p "$REPOS_DIR"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ ! -f "$CFG" ]] || die "Repo exists: $NAME"
    cat >"$CFG" <<EOF
REPO_NAME="$NAME"
TYPE="s3"
RCLONE_REMOTE="$RCLONE_REMOTE"
MOUNTPOINT="$MOUNTPOINT"
RCLONE_OPTS="$RCLONE_OPTS"
REPO_URL="$MOUNTPOINT"
EOF
    echo "Added repo: $NAME (s3 via rclone mount)"
    echo "Enable mount: systemctl enable --now rclone-mount@${NAME}.service"
    apply_write_only_if_requested "${REPOS_DIR}/${NAME}.conf" "$WRITE_ONLY_MODE"
    ;;

  validate)
    NAME="${1:-}"
    if [[ -n "$NAME" ]]; then
      valid_name "$NAME"
      CFG="${REPOS_DIR}/${NAME}.conf"
      [[ -f "$CFG" ]] || die "No such repo: $NAME"
      validate_repo_cfg "$CFG"
      exit $?
    fi
    shopt -s nullglob
    rc=0
    for cfg in "${REPOS_DIR}"/*.conf; do
      validate_repo_cfg "$cfg" || rc=1
    done
    exit $rc
    ;;

  profile)
    PROVIDER="${1:-}"
    [[ -n "$PROVIDER" ]] || { usage; exit 1; }
    show_provider_profile "$PROVIDER"
    ;;

  update)
    require_root
    NAME="${1:-}"; shift || true
    [[ -n "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    [[ $# -gt 0 ]] || die "Provide key=value updates"
    tmp="$(mktemp)"
    cp "$CFG" "$tmp"
    for kv in "$@"; do
      key="${kv%%=*}"; val="${kv#*=}"
      [[ "$key" != "$kv" ]] || die "Invalid update (need key=value): $kv"
      if grep -qE "^${key}=" "$tmp"; then
        sed -i "s|^${key}=.*|${key}=\"${val}\"|g" "$tmp"
      else
        echo "${key}=\"${val}\"" >>"$tmp"
      fi
    done
    mv "$tmp" "$CFG"
    echo "Updated repo: $NAME"
    ;;

  remove)
    require_root
    NAME="${1:-}"
    if [[ -z "$NAME" ]]; then
      interactive_remove
      exit 0
    fi
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    rm -f "$CFG"
    echo "Removed repo config: $NAME"
    ;;

  purge)
    require_root
    NAME="${1:-}"; CONFIRM="${2:-}"; TOKEN="${3:-}"
    [[ -n "$NAME" && "$CONFIRM" == "--i-know-what-im-doing" && "$TOKEN" == "$NAME" ]] || { usage; exit 1; }
    valid_name "$NAME"
    CFG="${REPOS_DIR}/${NAME}.conf"
    [[ -f "$CFG" ]] || die "No such repo: $NAME"
    load_conf "$CFG"
    [[ "${TYPE}" != "ssh" ]] || die "Refusing to purge SSH repo automatically. Remove config only and delete manually on the host."
    # ensure mounted and delete repo dir only
    if [[ "${TYPE}" == "smb" ]]; then
      /opt/borg-toolkit/bin/mountctl.sh mount-repo "$NAME"
      rm -rf --one-file-system "${REPO_URL}"
    elif [[ "${TYPE}" == "s3" ]]; then
      systemctl stop "rclone-mount@${NAME}.service" || true
      rm -rf --one-file-system "${MOUNTPOINT}"
    fi
    rm -f "$CFG"
    echo "Purged repo (local mount contents) and removed config: $NAME"
    ;;

  *)
    usage; exit 1;;
esac
