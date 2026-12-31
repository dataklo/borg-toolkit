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
import urllib.request

import state
import targets

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/dataklo/borg-toolkit.git"
HEX = re.compile("[0-9a-f]{40}")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, timeout=30,
                                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).strip()


def version_check():
    """Compare Git history without executing the downloaded code."""
    checkout = (ROOT / ".git").exists()
    local = git("rev-parse", "HEAD") if checkout else (ROOT / "REVISION").read_text().strip()
    remote = git("ls-remote", "--exit-code", UPSTREAM, "refs/heads/main").split()[0]
    if not HEX.fullmatch(local) or not HEX.fullmatch(remote):
        raise ValueError("Keine gültige Git-Revision.")
    result = dict(local=local[:10], remote=remote[:10], checkout=checkout)
    if checkout:
        result["modified"] = bool(git("status", "--porcelain"))
    if remote == local:
        result["status"] = "current"
    else:
        # A different SHA alone cannot establish that upstream is newer.
        url = f"https://api.github.com/repos/dataklo/borg-toolkit/compare/{local}...{remote}?per_page=1"
        with urllib.request.urlopen(url, timeout=15) as stream:
            comparison = json.load(stream)
        result["status"] = {"ahead": "available", "behind": "local", "diverged": "diverged",
                            "identical": "current"}[comparison["status"]]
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
    if before.get("status") != result["status"]:
        if result["status"] == "available":
            print("Borg Toolkit · Neue Version auf GitHub verfügbar.")
        elif result["status"] == "error":
            print("⚠️ Borg Toolkit · Versionsprüfung fehlgeschlagen.")
    return result["status"] != "error"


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


def run(action="auto", name=""):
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
    if action == "safetest" and name not in available:
        raise ValueError("Kein freigegebenes Ziel.")
    tests = []
    for key, profile in available.items():
        last = old.get("lastByRepo", {}).get(key, 0)
        if (action == "safetest" and key == name) or (action in ("auto", "tests") and profile["enabled"] and
                due_test(old.get("restoreTests", {}).get(key, {}), profile, last, now)):
            tests.append((key, profile, last))
    if not check and not tests:
        return healthy
    # Active backups win. A busy runner is not an endpoint outage.
    with (state.STATE / "backup.lock").open("a") as lock:
        os.fchmod(lock.fileno(), 0o644)
        light = False
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            light = True
            if action == "safetest":
                return False
            tests = []
        if check:
            observed = [n for n, p in available.items() if p["monitor"] and p["enabled"]]
            sources = sorted(p.stem for p in (state.CONFIG/"sources.d").glob("*.conf") if targets.valid_name(p.stem))
            healthy = monitor(before, observed, sources, light) and healthy
        # Run one automatic restore test at a time. Recheck schedules before the next.
        if tests:
            healthy = test_archive(*tests[0]) and healthy
    return healthy


if __name__ == "__main__":
    sys.exit(0 if run(*sys.argv[1:]) else 1)
