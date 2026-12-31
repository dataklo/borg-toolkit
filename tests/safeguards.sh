#!/usr/bin/env bash
# Real encrypted archives. Deliberately shrink and swap disposable test data.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 ]] || { echo "Use unshare -Ur"; exit 1; }
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME=$sandbox CONFIG_DIR=$sandbox/config STATE_DIR=$sandbox/state WEB_SETTINGS_DIR=$sandbox/web
unset BORG_REPO BORG_BASE_DIR BORG_CACHE_DIR BORG_SECURITY_DIR BORG_PASSCOMMAND BORG_KEYS_DIR BORG_PASSPHRASE_FD
mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$WEB_SETTINGS_DIR" "$HOME/source/Cache/nested" "$HOME/aside"
export BORG_PASSPHRASE
BORG_PASSPHRASE=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
for i in {1..4}; do echo "entry $i" >"$HOME/source/$i.txt"; done
echo ignored >"$HOME/source/Cache/nested/file"
echo ignored >"$HOME/source/ignore.tmp"
bin/sourcectl.sh add-local docs "$HOME/source"
bin/repoctl.sh add-local vault "$HOME/vault"
bin/repoinit.sh vault
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import targets,state
profile=dict(targets.DEFAULT,sources=["docs"],keep=1,excludes=["Cache","*.tmp"])
state.atomic(state.PREFS, state.validate(dict(sites={"vault":profile})))
PY
mv "$HOME/vault" "$HOME/original"
borg init --encryption=repokey-blake2 "$HOME/vault"
if ./backup.sh --repo vault; then exit 1; fi
grep -F 'error (mismatch)' "$STATE_DIR/last_report"
test "$(borg list --short "$HOME/vault" | wc -l)" = 0
mv "$HOME/vault" "$HOME/other"
mv "$HOME/original" "$HOME/vault"
./backup.sh --repo vault
original=$(borg list --short "$HOME/vault")
test -n "$original"
mv "$HOME/source/"{2,3,4}.txt "$HOME/aside"
if ./backup.sh --repo vault; then exit 1; fi
grep -F 'error (drop)' "$STATE_DIR/last_report"
mv "$HOME/source/1.txt" "$HOME/aside"
if ./backup.sh --repo vault; then exit 1; fi
grep -F 'error (empty)' "$STATE_DIR/last_report"
test "$(borg list --short "$HOME/vault" | wc -l)" = 3
borg list --short "$HOME/vault" | grep -Fx "$original"
# The most recent archive is empty. Safe-test must use the last accepted one.
bin/supervise.sh safetest vault
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
d=state.snapshot()
good=d["lastGood"]["vault"]
assert good["files"]==4 and good["excludeCount"]==2,good
assert good["sources"]==d["sourceVersions"] and good["archiveId"]
assert d["lastResult"]["vault"]["files"]==0 and d["failedByRepo"]["vault"]
assert d["restoreTests"]["vault"]["size"]==8
PY
mv "$HOME/aside/"*.txt "$HOME/source"
mv "$HOME/vault" "$HOME/original"
borg init --encryption=repokey-blake2 "$HOME/vault"
if ./backup.sh --repo vault; then exit 1; fi
grep -F 'error (mismatch)' "$STATE_DIR/last_report"
test "$(borg list --short "$HOME/vault" | wc -l)" = 0
mv "$HOME/vault" "$HOME/unrelated"
mv "$HOME/original" "$HOME/vault"
borg create "$HOME/vault::foreign" "$HOME/source"
./backup.sh --repo vault
test "$(borg list --short "$HOME/vault" | wc -l)" = 2
borg list --short "$HOME/vault" | grep -Fx foreign
echo "Safeguards OK"
