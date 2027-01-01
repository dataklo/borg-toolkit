#!/usr/bin/env bash
# End-to-end test of a fresh runner and separate per-target policies.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 ]] || { echo "Run inside unshare -Ur"; exit 1; }
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME=$sandbox CONFIG_DIR=$sandbox/config STATE_DIR=$sandbox/state WEB_SETTINGS_DIR=$sandbox/prefs
unset BORG_REPO BORG_BASE_DIR BORG_CACHE_DIR BORG_SECURITY_DIR BORG_PASSCOMMAND BORG_KEYS_DIR BORG_PASSPHRASE_FD
mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$WEB_SETTINGS_DIR" "$HOME/photos" "$HOME/text"
export BORG_PASSPHRASE
BORG_PASSPHRASE=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
printf 'BORG_PASSPHRASE=%q\n' "$BORG_PASSPHRASE" > "$CONFIG_DIR/env"
echo photos > "$HOME/photos/photo"
echo report > "$HOME/text/report"
(
export CONFIG_DIR=$HOME/fresh-config STATE_DIR=$HOME/fresh-state WEB_SETTINGS_DIR=$HOME/fresh-web
mkdir "$CONFIG_DIR" "$STATE_DIR" "$WEB_SETTINGS_DIR"
python3 tests/actions.py --setup
)
if [[ "${1:-}" == --setup ]]; then exit 0; fi
bin/sourcectl.sh add-local photos "$HOME/photos"
bin/sourcectl.sh add-local text "$HOME/text"
python3 - <<'PY'
import os,sys
sys.path.insert(0,"web")
import targets,state
sites = {
    "daily": dict(targets.DEFAULT,kind="local",address=os.environ["HOME"]+"/daily",sources=["text"],
                  compression="lz4",keep=1),
    "monthly": dict(targets.DEFAULT,kind="local",address=os.environ["HOME"]+"/monthly",cadence="monthly",
                    compression="zstd,19",chunks="fine",append=True,capacity=100)
}
state.atomic(state.PREFS,state.validate(dict(sites=sites,jobs="all")))
PY
for repo in daily monthly; do echo "$repo" | bin/activate.sh "$repo"; done
bin/doctor.sh
./backup.sh --scheduled
test "$(borg list --short "$HOME/monthly" | wc -l)" = 0
./backup.sh --no-prune </dev/null
python3 - "$STATE_DIR/dashboard.json" <<'PY'
import json,sys
run=json.load(open(sys.argv[1]))["runs"][0]
a,b=run["repos"]
assert (a["files"],a["compression"],a["chunks"])==(1,"lz4","standard"), a
assert (b["files"],b["compression"],b["chunks"])==(2,"zstd,19","fine"), b
assert b["step"]=="append"
PY
for repo in daily monthly; do
  archive="$(borg list --last 1 --short "$HOME/$repo")"
  borg list --short "$HOME/$repo::$archive" | grep -F 'text/report'
done
borg list --short "$HOME/monthly::$archive" | grep -F 'photos/photo'
borg info --json "$HOME/monthly::$archive" | python3 -c 'import json,sys; c=json.load(sys.stdin)["archives"][0]["command_line"]; assert "zstd,19" in c and "buzhash,17,21,19,4095" in c,c'
./healthcheck.sh
# Simulate a missed daily slot. Monthly target stays current.
python3 - <<'PY'
import os,sys,time
sys.path.insert(0,"web")
import state
old=int(time.time())-3*86400
os.utime(state.CONFIG/"repos.d/daily.conf",(old,old))
d=state.read_status()
d["lastByRepo"]["daily"]=old
state.atomic(state.JOURNAL,d)
PY
if ./healthcheck.sh; then exit 1; fi
sleep 1
./backup.sh --scheduled
./backup.sh --scheduled
test "$(borg list --short "$HOME/monthly" | wc -l)" = 1
test "$(borg list --short "$HOME/daily" | wc -l)" = 1
python3 - "$STATE_DIR/dashboard.json" <<'PY'
import sys,json
runs=json.load(open(sys.argv[1]))["runs"]
assert len(runs)==2 and runs[0]["status"]=="scheduled" and [r["name"] for r in runs[0]["repos"]]==["daily"],runs
PY
./healthcheck.sh
recovery_phrase=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
bin/configctl.sh export "$HOME/recovery.btk" --passphrase-fd 3 3<<<"$recovery_phrase"
CONFIG_DIR=$HOME/clean STATE_DIR=$HOME/clean-state WEB_SETTINGS_DIR=$HOME/clean-web bin/configctl.sh import "$HOME/recovery.btk" --passphrase-fd 3 3<<<"$recovery_phrase"
cmp "$HOME/clean-web/settings.json" "$WEB_SETTINGS_DIR/settings.json"
CONFIG_DIR=$HOME/clean STATE_DIR=$HOME/clean-state WEB_SETTINGS_DIR=$HOME/clean-web bin/doctor.sh
python3 tests/actions.py
# An interrupted source should only retry its own failed target. Preserve all archives.
mv "$HOME/text" "$HOME/offline"
if ./backup.sh --repo daily --no-prune; then exit 1; fi
mv "$HOME/offline" "$HOME/text"
./backup.sh --scheduled
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
data=state.read_status()
assert data["runs"][0]["status"]=="error" and data["attempts"]["daily"]==1
values=state.preferences()
values["sites"]["daily"]["cadence"]="manual"
data["failedByRepo"]["daily"]-=3601
state.atomic(state.PREFS,values)
state.atomic(state.JOURNAL,data)
PY
sleep 1
./backup.sh --scheduled
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
data=state.read_status()
job,=data["runs"][0]["repos"]
assert (job["name"],job["attempt"],job["step"],job["status"])==("daily",2,"retained","ok"),job
assert "daily" not in data["attempts"]
PY
echo "Site profiles OK"
