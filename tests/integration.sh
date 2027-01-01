#!/usr/bin/env bash
# Run as root inside a disposable user namespace (unshare -Ur).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 ]] || { echo "Run: unshare -Ur bash tests/integration.sh"; exit 1; }
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME=$sandbox CONFIG_DIR=$sandbox/config STATE_DIR=$sandbox/state WEB_SETTINGS_DIR=$sandbox/prefs
unset BORG_REPO BORG_BASE_DIR BORG_CACHE_DIR BORG_SECURITY_DIR BORG_PASSCOMMAND BORG_KEYS_DIR BORG_PASSPHRASE_FD
mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$WEB_SETTINGS_DIR" "$HOME/data"
export SOURCE_PATHS=$HOME/data BORG_PASSPHRASE
BORG_PASSPHRASE=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
echo 'Backup roundtrip' > "$HOME/data/sample"
printf 'COMPRESSION="zstd,19"\nBORG_PASSPHRASE=%q\n' "$BORG_PASSPHRASE" > "$CONFIG_DIR/env"
# Submit preferences through the real loopback API, then let backup.sh consume them.
python3 - <<'PY_API'
import sys
sys.path[:0] = ["web", "tests"]
import state, web_client
httpd, code, context = web_client.start(state.PREFS.parent/"private")
host = "127.0.0.1:" + str(httpd.server_port)
_, cookie = web_client.setup(host, context, code)
payload = dict(settings=dict(compression="zstd,3", jobs="all", hours=48), previous={})
assert web_client.post(host, context, "/api/settings", payload, cookie)[0] == 200
httpd.shutdown()
httpd.server_close()
PY_API
bin/sourcectl.sh add-local files "$HOME/data"
bin/repoctl.sh add-local --write-only primary "$HOME/main"
bin/repoctl.sh add-local second "$HOME/second"
bin/repoctl.sh validate
echo 1 | bin/repoinit.sh
bin/repoinit.sh second
test -s "$STATE_DIR/keys/primary.key"
bin/doctor.sh
borg create --timestamp 2021-01-01T10:00:00 "$HOME/second::foreign" "$HOME/data"
# Age two local archives outside retention. An unrelated archive must survive.
for day in 01 02; do
  borg create --timestamp "2021-01-${day}T10:00:00" "$HOME/second::full-$(hostname -s)-2021-01-${day}T10:00:00" "$HOME/data"
done
KEEP_WITHIN=1H KEEP_DAILY=1 KEEP_WEEKLY=0 KEEP_MONTHLY=0 ./backup.sh </dev/null
test "$(borg list --short "$HOME/second" | grep -c '2021-01')" -eq 1
test -s "$STATE_DIR/last_success"
./healthcheck.sh
python3 - "$STATE_DIR/dashboard.json" <<'PY'
import json,sys
run=json.load(open(sys.argv[1]))['runs'][0]
assert run['compression']=='zstd,3' and run['status']=='ok'
assert run['jobs']==2
assert [r['step'] for r in run['repos']]==['append','complete']
assert all(r['files']==1 for r in run['repos'])
PY
borg list --short "$HOME/second" | grep -Fx foreign
./weekly-check.sh
SMOKE_TEST_PATH="$HOME/data/sample" ./restore-smoke.sh
python3 - "$STATE_DIR/dashboard.json" <<'PY'
import json, sys
checks = json.load(open(sys.argv[1]))["checks"]
assert all(checks[k]["status"] == "ok" for k in ("doctor", "smoke", "verify"))
PY
if SMOKE_TEST_PATH=missing ./restore-smoke.sh; then exit 1; fi
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["checks"]["smoke"]["status"] == "error"' "$STATE_DIR/dashboard.json"
./capacity-forecast.sh
grep -E '^BYTES=[1-9]' "$STATE_DIR/capacity/second.state"
archive="$(borg list --short "$HOME/main")"
printf '0\n0\n%s\n%s\n\n\n' "$archive" "$HOME/out" | ./restore.sh
cmp "$HOME/data/sample" "$HOME/out/${HOME#/}/data/sample"
borg init --encryption=keyfile-blake2 "$HOME/keyfile-repo"
borg key export "$HOME/keyfile-repo" "$STATE_DIR/keys/keyfile.key"
recovery_phrase=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
bin/configctl.sh export "$HOME/config.btk" --passphrase-fd 3 3<<<"$recovery_phrase"
CONFIG_DIR=$HOME/import STATE_DIR=$HOME/keys WEB_SETTINGS_DIR=$HOME/new-web bin/configctl.sh import "$HOME/config.btk" --passphrase-fd 3 3<<<"$recovery_phrase"
cmp "$STATE_DIR/keys/primary.key" "$HOME/keys/keys/primary.key"
cmp "$CONFIG_DIR/env" "$HOME/import/env"
# Rehearse a VM migration with clean Borg caches, imported credentials and no web overrides.
(
  unset BORG_PASSPHRASE SOURCE_PATHS
  export CONFIG_DIR="$sandbox/import" STATE_DIR="$sandbox/keys" HOME="$sandbox/new-vm" WEB_SETTINGS_DIR="$sandbox/new-web"
  mkdir -p "$HOME"
  (source lib/common.sh; borg list "$sandbox/keyfile-repo")
  bin/doctor.sh
  python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["lastGood"]["primary"]["files"] == 1' "$STATE_DIR/dashboard.json"
  ./backup.sh --no-prune </dev/null
  printf '0\n0\n%s\n%s\n\n\n' "$archive" "$HOME/restore" | ./restore.sh
  cmp "$sandbox/data/sample" "$HOME/restore/${sandbox#/}/data/sample"
)
./backup.sh --no-prune </dev/null
grep -q "second: ok (retained)" "$STATE_DIR/last_report"
sleep 1
# Deliberately fail the first target. The following repo must still be archived.
before=$(cat "$STATE_DIR/last_success")
bin/repoctl.sh add-local broken "$HOME/missing"
mkdir -p "$CONFIG_DIR/hooks/post.d"
printf '#!/bin/sh\ntouch "$HOME/post"\n' > "$CONFIG_DIR/hooks/post.d/mark.sh"
chmod +x "$CONFIG_DIR/hooks/post.d/mark.sh"
echo '{"jobs":1}' > "$WEB_SETTINGS_DIR/settings.json"
if ./backup.sh </dev/null; then exit 1; fi
test -e "$HOME/post"
test "$before" = "$(cat "$STATE_DIR/last_success")"
python3 - "$STATE_DIR/dashboard.json" <<'PY'
import json,sys
runs=json.load(open(sys.argv[1]))['runs']
assert len(runs)==3 and runs[0]['status']=='error'
assert [r['status'] for r in runs[0]['repos']]==['error','ok','ok']
PY
date -Is -d '2 days ago' > "$STATE_DIR/last_success"
if ./healthcheck.sh; then exit 1; fi
# Neither a conflicting lock nor a failed pre-hook may mark the run successful.
(
  flock -n 8
  rc=0
  ./backup.sh </dev/null || rc=$?
  test "$rc" = 75
) 8>>"$STATE_DIR/backup.lock"
mkdir -p "$CONFIG_DIR/hooks/pre.d"
printf '#!/bin/sh\nexit 1\n' > "$CONFIG_DIR/hooks/pre.d/fail.sh"
chmod +x "$CONFIG_DIR/hooks/pre.d/fail.sh"
mv "$HOME/post" "$HOME/post-before"
if ./backup.sh </dev/null; then exit 1; fi
test -e "$HOME/post"
grep -q '"step": "pre_hook"' "$STATE_DIR/dashboard.json"
# The rsync.net host comes from the provider, independently of the account number.
printf 'swiss\n12345\nch-s011.rsync.net\n\n./backup-server01\n\nn\n' |
  bin/repoctl.sh add-rsyncnet-interactive >/dev/null
bin/repoctl.sh validate swiss
grep -Fxq 'REPO_URL=ssh://12345@ch-s011.rsync.net:22/./backup-server01' "$CONFIG_DIR/repos.d/swiss.conf"
echo 'Borg integration OK'
