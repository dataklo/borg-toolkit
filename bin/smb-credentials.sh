#!/usr/bin/env bash
# Store CIFS credentials without putting passwords on a command line.
set -euo pipefail
cd "$(dirname "$0")/.."
source lib/common.sh
require_root
valid_name "${1:-}"
dir="$CONFIG_DIR/creds"
install -d -m 0700 "$dir"
file="$dir/$1.cred"
[[ ! -e "$file" && ! -L "$file" ]] || die "Datei vorhanden. Zum Ändern sudoedit $file verwenden."
read -r -p "SMB-Benutzer: " user
read -r -p "Domäne (optional): " domain
IFS= read -r -s -p "SMB-Passwort: " password
echo
[[ -n "$user" && -n "$password" ]] || die "Benutzer und Passwort erforderlich"
tmp=$(mktemp "$dir/.smb.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
printf 'username=%s\npassword=%s\n' "$user" "$password" >"$tmp"
if [[ -n "$domain" ]]; then printf 'domain=%s\n' "$domain" >>"$tmp"; fi
ln "$tmp" "$file"
echo "SMB-Zugangsdaten angelegt: $file"
