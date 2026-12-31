#!/usr/bin/env bash
# Real Borg, a disposable workspace and simulated kernel CIFS mount responses.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 ]] || { echo "Use unshare -Ur"; exit 1; }
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME=$sandbox CONFIG_DIR=$sandbox/config STATE_DIR=$sandbox/state WEB_SETTINGS_DIR=$sandbox/web
unset BORG_REPO BORG_BASE_DIR BORG_CACHE_DIR BORG_SECURITY_DIR BORG_PASSCOMMAND BORG_KEYS_DIR BORG_PASSPHRASE_FD
mkdir -p "$CONFIG_DIR/hooks/pre.d" "$STATE_DIR" "$WEB_SETTINGS_DIR" "$HOME/source" "$HOME/share" "$HOME/bin"
export BORG_PASSPHRASE
BORG_PASSPHRASE=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
printf 'file contents\n' >"$HOME/source/my file.txt"
printf 'sample\n\ntest only\n' | bin/smb-credentials.sh from
printf 'sample\n\ntest only\n' | bin/smb-credentials.sh to
test "$(stat -c %a "$CONFIG_DIR/creds/to.cred")" = 600
cat > "$HOME/bin/mountpoint" <<'STUB'
#!/usr/bin/env bash
[[ -f "$HOME/mounted-${2##*/}" ]]
STUB
cat > "$HOME/bin/mount" <<'STUB'
#!/usr/bin/env bash
set -eu
[[ "$1" == -t && "$2" == cifs && "$5" == -o && "$6" == credentials=* ]]
if [[ "$4" == "$HOME/source" ]]; then [[ ",$6," == *,ro,* ]]; fi
printf '%s' "$3" >"$HOME/mounted-${4##*/}"
STUB
cat > "$HOME/bin/findmnt" <<'STUB'
#!/usr/bin/env bash
if [[ "$3" == FSTYPE ]]; then echo cifs; else
  printf '{"filesystems":[{"source":"%s"}]}' "$(cat "$HOME/mounted-${5##*/}")"
fi
STUB
chmod +x "$HOME/bin/"*
export PATH="$HOME/bin:$PATH"
bin/sourcectl.sh add from "//nas/Documents Team" "$HOME/source"
bin/repoctl.sh add-smb --write-only to "//nas/Backups" "$HOME/share" borg
bin/repoctl.sh add-local local "$HOME/local"
bin/repoctl.sh add-smb overlap "//NAS/documents team" "$HOME/second-mount" borg
if bin/mountctl.sh mount-repo overlap >"$HOME/overlap" 2>&1; then exit 1; fi
grep -F 'überschneiden' "$HOME/overlap"
mv "$CONFIG_DIR/repos.d/overlap.conf" "$HOME/overlap.conf"
bin/repoinit.sh to
bin/repoinit.sh local
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import targets,state
profiles=dict(to=dict(targets.DEFAULT,restoreTest="full",testDays=0,cadence="manual"),
              local=dict(targets.DEFAULT,cadence="manual"))
state.atomic(state.PREFS, state.validate(dict(sites=profiles,monitorMinutes=1,updateDays=0,alerts=0)))
PY
./backup.sh --no-prune </dev/null
bin/supervise.sh auto
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
data=state.snapshot()
assert data["reachability"]["repo"]=={"local":"ok","to":"ok"},data
assert data["reachability"]["source"]=={"from":"ok"}
test=data["restoreTests"]["to"]
assert test["status"]=="ok" and test["size"]==14 and test["mode"]=="full",test
assert data["inventory"]["to"]["protected"]
PY
# Alternate share and unreachable repository must be detected, with recovery.
printf '//wrong/Backups' >"$HOME/mounted-share"
if bin/supervise.sh monitor >"$HOME/one"; then exit 1; fi
grep -F '1 von 2 Ziele' "$HOME/one"
mv "$HOME/local" "$HOME/away"
if bin/supervise.sh monitor >"$HOME/all"; then exit 1; fi
grep -F 'Alle Ziele' "$HOME/all"
printf '//nas/Backups' >"$HOME/mounted-share"
mv "$HOME/away" "$HOME/local"
bin/supervise.sh monitor >"$HOME/again"
grep -F 'wieder erreichbar' "$HOME/again"
# The destructive CLI path must refuse protected repositories *before* mounting.
if bin/repoctl.sh purge to --i-know-what-im-doing to; then exit 1; fi
test -f "$HOME/share/borg/config"
# Kill our own test process after the journaled start and before Borg runs.
cat >"$CONFIG_DIR/hooks/pre.d/stop.sh" <<'HOOK'
#!/usr/bin/env bash
touch "$HOME/ready"
sleep 1
HOOK
chmod +x "$CONFIG_DIR/hooks/pre.d/stop.sh"
python3 - <<'PY'
import os,subprocess,time
from pathlib import Path
with subprocess.Popen(["./backup.sh","--repo","local","--no-prune"]) as job:
    for _ in range(100):
        if (Path.home()/"ready").exists():
            break
        time.sleep(.05)
    else:
        raise AssertionError("test process never reached hook")
    job.kill()
    assert job.wait() == -9
time.sleep(1.3)
PY
chmod -x "$CONFIG_DIR/hooks/pre.d/stop.sh"
./backup.sh --scheduled
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
data=state.read_status()
assert data["runs"][0]["status"]=="interrupted",data
assert state.snapshot()["targets"]["local"]["retry"]>0
data["failedByRepo"]["local"]-=301
state.atomic(state.JOURNAL,data)
PY
./backup.sh --scheduled
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
run=state.read_status()["runs"][0]
item,=run["repos"]
assert (item["name"],item["attempt"],item["status"])==("local",2,"ok"),item
PY
test "$(borg list --short "$HOME/share/borg" | wc -l)" = 1
# Simulate a backup that crossed today's due time. Verify both policies
# through the production shell runner, including immediate follow-up.
cat >"$HOME/bin/systemctl" <<'STUB'
#!/usr/bin/env bash
[[ "$1" == is-active ]] && exit 0
exit 1
STUB
chmod +x "$HOME/bin/systemctl"
python3 - <<'PY'
import os,sys,time
sys.path.insert(0,"web")
import state
values=state.preferences()
for name,policy in (("local","queue"),("to","skip")):
    values["sites"][name].update(cadence="daily",at="00:00",overlap=policy)
    old=time.time()-172800
    os.utime(state.CONFIG/"repos.d"/(name+".conf"),(old,old))
state.atomic(state.PREFS,values)
PY
cat >"$CONFIG_DIR/hooks/pre.d/cross.sh" <<'HOOK'
#!/usr/bin/env bash
set -eu
if [[ ! -e "$HOME/crossed" ]]; then
  touch "$HOME/crossed"
  python3 - <<'PY'
import sys,time
sys.path.insert(0,"web")
import state,targets
with state.transaction() as data:
    slot,_=targets.slots(state.preferences()["sites"]["local"],time.time())
    data["runs"][0]["start"]=slot-1
PY
  sleep 1
fi
HOOK
chmod +x "$CONFIG_DIR/hooks/pre.d/cross.sh"
sleep 1
./backup.sh --no-prune </dev/null
python3 - <<'PY'
import sys
sys.path.insert(0,"web")
import state
data=state.read_status()
follow,original=data["runs"][:2]
assert original["overlap"]=={"local":"queue","to":"skip"},original
assert follow["scheduled"] and [t["name"] for t in follow["repos"]]==["local"],follow
assert all(not t["due"] for t in state.snapshot()["targets"].values())
PY
echo "Recovery, CIFS adapter, overlap and monitoring OK"
