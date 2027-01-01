"""Bounded, opt-in operations on approved endpoints. Never repairs a repository."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import tempfile

import packages
import state
import targets

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/dataklo/borg-toolkit.git"
SSH_UPSTREAM = "git@github.com:dataklo/borg-toolkit.git"
HEX = re.compile("[0-9a-f]{40}")


def git(*args, directory=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=15")
    return subprocess.check_output(["git", "-C", str(directory or ROOT), *args],
                                   text=True, timeout=60, env=env).strip()


VERSION = re.compile(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-rc\.(\d{1,6}))?")


def version_key(text):
    match = VERSION.fullmatch(text)
    if not match:
        raise ValueError("Keine gültige Toolkit-Version.")
    major, minor, patch, rc = match.groups()
    return int(major), int(minor), int(patch), rc is None, int(rc or 0)


def is_ancestor(directory, older, newer):
    try:
        git("merge-base", "--is-ancestor", older, newer, directory=directory)
        return True
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return False
        raise


def git_status(history, local, remote, checkout):
    if remote == local:
        return "current"
    if checkout and is_ancestor(history, remote, local):
        return "local"
    if is_ancestor(history, local, remote):
        return "available"
    return "diverged"


def choices(directory, head):
    # Only first-parent commits with the HTTPS-capable updater can switch back.
    rows = []
    for revision in git("rev-list", "--first-parent", "-30", head, directory=directory).splitlines():
        if not git("ls-tree", "--name-only", revision, "web/UPDATE_V1", directory=directory):
            continue
        version = git("show", revision+":web/VERSION", directory=directory)
        if VERSION.fullmatch(version):
            rows.append(dict(revision=revision, version=version,
                             date=git("show", "-s", "--format=%cs", revision, directory=directory)))
    return rows


def version_check():
    """Use one Git transport, including for private repositories and deploy keys."""
    checkout = (ROOT / ".git").exists()
    local = git("rev-parse", "HEAD") if checkout else (ROOT / "REVISION").read_text().strip()
    if not HEX.fullmatch(local):
        raise ValueError("Keine gültige Git-Revision.")
    upstream = SSH_UPSTREAM if os.getenv("TOOLKIT_GIT_SSH") == "1" else UPSTREAM
    if checkout:
        origin = git("remote", "get-url", "origin")
        if origin.removesuffix(".git") == SSH_UPSTREAM.removesuffix(".git"):
            upstream = SSH_UPSTREAM
    # The temporary bare repository never checks out or executes remote code.
    # A local alternate lets Git compare divergent histories and saves transfers.
    with tempfile.TemporaryDirectory() as work:
        git("init", "--quiet", "--bare", directory=work)
        if checkout:
            objects = git("rev-parse", "--path-format=absolute", "--git-path", "objects")
            (Path(work)/"objects/info/alternates").write_text(objects+"\n")
        git("remote", "add", "origin", upstream, directory=work)
        git("fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "--filter=blob:none",
            "origin", "refs/heads/main", directory=work)
        remote = git("rev-parse", "--verify", "FETCH_HEAD", directory=work)
        if not HEX.fullmatch(remote):
            raise ValueError("Keine gültige Git-Revision.")
        result = dict(local=local[:10], remote=remote[:10], checkout=checkout,
                      base=local, head=remote, choices=choices(work, remote))
        if checkout:
            result["modified"] = bool(git("status", "--porcelain"))
        try:
            result["status"] = git_status(work, local, remote, checkout)
        except subprocess.CalledProcessError:
            # Archives may refer to a commit absent from the upstream history.
            result["status"] = "unknown"
        version = (ROOT / "web/VERSION").read_text().strip()
        latest = git("show", remote+":web/VERSION", directory=work)
        here, there = version_key(version), version_key(latest)
        result.update(installed=version, latest=latest,
                      versionStatus="available" if there > here else "local" if there < here else "current")
        return result


def update_check(before, now):
    try:
        result = version_check()
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError) as error:
        print(f"Versionsprüfung fehlgeschlagen: {error}", file=sys.stderr)
        result = dict(status="error")
    result["time"] = now
    with state.transaction() as data:
        data["update"] = result
    print("Versionsprüfung:", result, file=sys.stderr)
    if result.get("versionStatus") == "available":
        if before.get("latest") != result["latest"] or before.get("versionStatus") != "available":
            print(f"Borg Toolkit {result['latest']} auf GitHub verfügbar.")
    elif before.get("status") != result["status"]:
        if result["status"] == "available":
            print("Borg Toolkit · Neuer Git-Stand verfügbar.")
        elif result["status"] == "error":
            print("⚠️ Borg Toolkit · Versionsprüfung fehlgeschlagen.")
    if result.get("latest"):
        print(f"Borg Toolkit {result['installed']} · GitHub {result['latest']}", file=sys.stderr)
    return result["status"] != "error"


def scheduled_packages():
    days = state.preferences().get("packageDays", 0)
    previous = state.read_status().get("packages", {})
    if not days or time.time()-previous.get("time", 0) < days*86400:
        return True
    try:
        with (state.STATE / "backup.lock").open("a") as lock:
            os.fchmod(lock.fileno(), 0o644)
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = packages.check()
    except BlockingIOError:
        return True
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"APT: {error}", file=sys.stderr)
        print("⚠️ Systemupdates konnten nicht geprüft werden.")
        return False
    if result["plans"] != previous.get("plans"):
        counts = [len(result["plans"][key]["changes"]) for key in packages.SCOPES]
        if any(counts):
            print(f"Paketupdates verfügbar · Backup-Werkzeuge {counts[0]} · Gesamtsystem {counts[1]}")
    if result["reboot"] and not previous.get("reboot"):
        print("Neustart der VM erforderlich.")
    return True


def call_probe(kind, name, size=0):
    testing = kind in ("sample", "full")
    proc = subprocess.Popen([str(ROOT / "bin/probe.sh"), kind, name, str(size)],
                            stdout=subprocess.PIPE, start_new_session=True)
    try:
        raw, _ = proc.communicate(timeout=86400 if testing else 45)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        return dict(status="timeout")
    if proc.returncode:
        return dict(status="error", reason="noSample" if testing and proc.returncode == 4 else "failed")
    return dict(status="ok", size=int(raw)) if testing else dict(status="ok")


def probe(item):
    key, name, light = item
    return key, name, call_probe("light" if light and key == "repo" else key, name)


def monitor(before, repos, sources, light=False):
    items = [("repo", name, light) for name in repos] + [("source", name, light) for name in sources]
    result = {"repo": {}, "source": {}, "light": light}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for kind, name, value in pool.map(probe, items):
            result[kind][name] = value["status"]
    result["time"] = int(time.time())
    with state.transaction() as data:
        data["reachability"] = result
    healthy = True
    for kind, title in (("repo", "Ziele"), ("source", "Quellen")):
        current = result[kind]
        old = before.get(kind, {})
        down = [n for n, value in current.items() if value != "ok"]
        back = [n for n, value in current.items() if value == "ok" and old.get(n) in ("error", "timeout")]
        if down:
            healthy = False
            if any(old.get(n) != current[n] for n in down) or (len(down) == len(current) and old != current):
                count = "Alle" if len(down) == len(current) else f"{len(down)} von {len(current)}"
                print(f"❌ {count} {title} nicht erreichbar oder Prüfung fehlgeschlagen · " + ", ".join(down))
        if back and (kind != "repo" or not light):
            print(f"✅ {title} wieder erreichbar · " + ", ".join(back))
    print("Endpunktprüfung:", result, file=sys.stderr)
    return healthy


def due_test(previous, profile, last, now):
    if not last or profile["restoreTest"] == "off":
        return False
    if previous.get("status") != "ok":
        return now - previous.get("time", 0) >= 3600
    if profile["restoreTest"] != previous["mode"]:
        return True
    days = profile["testDays"]
    return now >= previous["time"] + days * 86400 if days else last > previous.get("backup", 0)


def test_archive(name, profile, last):
    mode = "full" if profile["restoreTest"] == "full" else "sample"
    result = call_probe(mode, name, profile["sampleMiB"])
    result.update(time=int(time.time()), mode=mode, backup=last)
    with state.transaction() as data:
        data.setdefault("restoreTests", {})[name] = result
    if result["status"] != "ok":
        print(f"❌ Wiederherstellungstest fehlgeschlagen · {name}")
        return False
    print(f"✅ {name} · {result['size']} Bytes wiederhergestellt und geprüft.")
    return True


def deep_check(kind, key, archive):
    started = int(time.time())
    proc = subprocess.run([ROOT/"bin/probe.sh", kind, key, archive], stdout=subprocess.PIPE)
    result = dict(status="error")
    if not proc.returncode:
        result = json.loads(proc.stdout) if kind == "external" else {}
        result["status"] = "ok"
    now = int(time.time())
    result.update(time=now, duration=now-started)
    with state.transaction() as data:
        history = data.setdefault(kind, {}).get(key, [])
        data[kind][key] = (history+[result])[-100:]
    print(("❌" if proc.returncode else "✅"), key, "·", "Externer Restore-Test" if kind=="external" else "Borg-Datenprüfung")
    return not proc.returncode


def run(action="auto", name="", archive=""):
    now = int(time.time())
    prefs = state.preferences()
    old = state.read_status()
    healthy = True
    automatic = action in ("auto", "survey")
    period = prefs.get("updateDays", 1)
    if action == "updates" or (automatic and period and
                               now - old.get("update", {}).get("time", 0) >= period*86400):
        healthy = update_check(old.get("update", {}), now)
    if action == "updates":
        return healthy
    interval = prefs.get("monitorMinutes", 15)
    before = old.get("reachability", {})
    check = action == "monitor" or (automatic and interval and now-before.get("time", 0) >= interval*60)
    profiles = prefs.get("sites", {})
    repos = sorted(p.stem for p in (state.CONFIG/"repos.d").glob("*.conf") if targets.valid_name(p.stem))
    inventory = targets.inventory(state.CONFIG, repos)
    available = {}
    for key, record in inventory.items():
        profile = profiles.get(key, targets.DEFAULT)
        if not record["pending"] and record["binding"] == targets.binding(profile):
            available[key] = profile
    if action in ("safetest", "external", "integrity") and name not in available:
        raise ValueError("Kein freigegebenes Ziel.")
    tests = []
    for key, profile in available.items():
        last = old.get("lastByRepo", {}).get(key, 0)
        if (action == "safetest" and key == name) or (action in ("auto", "tests") and profile["enabled"] and
                due_test(old.get("restoreTests", {}).get(key, {}), profile, last, now)):
            tests.append((key, profile, last))
    deep = []
    for key, profile in available.items():
        for kind in ("external", "integrity"):
            days = profile[kind+"Days"]
            previous = (old.get(kind, {}).get(key) or [{}])[-1]
            when = previous.get("time", 0)
            interval = days*86400 if previous.get("status") == "ok" else 3600
            if (action == kind and name == key or
                    action in ("tests", "auto") and days and profile["enabled"] and now >= when+interval):
                deep.append((when, kind, key))
    if not check and not tests and not deep:
        return healthy
    # Active backups win. A busy runner is not an endpoint outage.
    with (state.STATE / "backup.lock").open("a") as lock:
        os.fchmod(lock.fileno(), 0o644)
        light = False
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            light = True
            if action in ("safetest", "external", "integrity"):
                return False
            tests = []
            deep = []
        if check:
            observed = [n for n, p in available.items() if p["monitor"] and p["enabled"]]
            sources = sorted(p.stem for p in (state.CONFIG/"sources.d").glob("*.conf") if targets.valid_name(p.stem))
            healthy = monitor(before, observed, sources, light) and healthy
        # Run one automatic restore test at a time. Recheck schedules before the next.
        if tests:
            healthy = test_archive(*tests[0]) and healthy
        elif deep:
            _, kind, key = min(deep)
            healthy = deep_check(kind, key, archive) and healthy
    return healthy


if __name__ == "__main__":
    healthy = run(*sys.argv[1:])
    if len(sys.argv) == 1 or sys.argv[1] in ("survey", "auto"):
        healthy = scheduled_packages() and healthy
    sys.exit(0 if healthy else 1)
