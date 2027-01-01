#!/usr/bin/env bash
# A barrier before the real borg create proves workers overlap, even on fast hosts.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID -eq 0 ]] || { echo "Run: unshare -Ur bash tests/parallel.sh"; exit 1; }
# Test the production gate with a simulated clock and a busy, then idle, two-core VM.
(
  source lib/pacing.sh
  declare -A workers=(["$$"]=1)
  cores=2
  stagger=5
  threshold=100
  unset SECONDS  # Do not let real elapsed time affect the simulated clock.
  SECONDS=0
  previous_start=0
  seen=""
  journal(){ seen+=" $2"; }
  read_load(){ if (( SECONDS < 310 )); then echo 2.4; else echo 0.3; fi; }
  sleep(){ SECONDS=$((SECONDS + $1)); }
  pace_workers next
  [[ "$seen" == " stagger load " && "$SECONDS" -ge 310 ]]
)
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME=$sandbox CONFIG_DIR=$sandbox/config STATE_DIR=$sandbox/state WEB_SETTINGS_DIR=$sandbox/web
unset BORG_REPO BORG_BASE_DIR BORG_CACHE_DIR BORG_SECURITY_DIR BORG_PASSCOMMAND BORG_KEYS_DIR BORG_PASSPHRASE_FD
mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$WEB_SETTINGS_DIR" "$HOME/bin" "$HOME/src"
export SOURCE_PATHS=$HOME/src BORG_PASSPHRASE REAL_BORG
BORG_PASSPHRASE=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
REAL_BORG=$(command -v borg)
echo test > "$HOME/src/data"
for name in a b c; do
  bin/repoctl.sh add-local "$name" "$HOME/$name"
  bin/repoinit.sh "$name" >/dev/null
done
cat > "$HOME/bin/borg" <<'WRAPPER'
#!/usr/bin/env bash
set -eu
if [[ $1 == create ]]; then
  touch "$GATE/$BASHPID"
  for _ in {1..100}; do
    started=("$GATE"/*)
    if (( ${#started[@]} >= EXPECTED )); then break; fi
    sleep 0.1
  done
  (( ${#started[@]} >= EXPECTED )) || { echo "Too few simultaneous workers" >&2; exit 1; }
fi
exec "$REAL_BORG" "$@"
WRAPPER
chmod +x "$HOME/bin/borg"
export PATH="$HOME/bin:$PATH"

trial(){
  local limit=$1
  shift
  export GATE="$HOME/gate-$limit" EXPECTED="$limit"
  mkdir "$GATE"
  ./backup.sh --no-prune "$@" </dev/null
  python3 - "$STATE_DIR/dashboard.json" "$limit" <<'PY'
import json, sys
run = json.load(open(sys.argv[1]))["runs"][0]
assert run["jobs"] == run["peak"] == int(sys.argv[2]), run
assert len(run["repos"]) == 3 and all(repo["status"] == "ok" for repo in run["repos"])
PY
  sleep 1
}

echo '{"jobs":"all"}' > "$WEB_SETTINGS_DIR/settings.json"
trial 3
trial 2 --jobs 2
trial 1 --jobs 1
if ./backup.sh --jobs 0; then exit 1; fi
for name in a b c; do
  test "$(borg list --short "$HOME/$name" | wc -l)" -eq 3
done
bin/repoctl.sh add-local copy "$HOME/a/"
if bin/doctor.sh; then exit 1; fi
if ./backup.sh --jobs all --no-prune </dev/null; then exit 1; fi
grep -q 'error (duplicate)' "$STATE_DIR/last_report"
test "$(borg list --short "$HOME/a" | wc -l)" -eq 4
echo '{"resources":{"available":1000000,"timeout":1,"interval":1,"events":["timeout"]}}' > "$WEB_SETTINGS_DIR/settings.json"
if ./backup.sh --repo b --no-prune </dev/null; then exit 1; fi
grep -q 'error (timeout)' "$STATE_DIR/last_report"
grep -q timeout "$STATE_DIR/resource-events.json"
echo '{"resources":{"timeout":1,"interval":1,"nice":5,"io":"low"}}' > "$WEB_SETTINGS_DIR/settings.json"
(
  exec 8>>"$STATE_DIR/repo-locks/b.lock"
  flock 8
  if ./backup.sh --repo b --no-prune </dev/null; then exit 1; fi
  grep -q 'error (timeout)' "$STATE_DIR/last_report"
)
test "$(borg list --short "$HOME/b" | wc -l)" -eq 4
./backup.sh --repo b --no-prune --compression auto,zstd,19 </dev/null
test "$(borg list --short "$HOME/b" | wc -l)" -eq 5
grep -q auto,zstd,19 "$STATE_DIR/dashboard.json"
echo "Parallelism OK"
