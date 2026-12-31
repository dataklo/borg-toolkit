"""Debian / Ubuntu maintenance. Only a confirmed, fresh APT plan may install."""
import fcntl
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

import state


TOOLS = ("borgbackup", "rclone", "cifs-utils", "nfs-common", "fuse3", "openssh-client",
         "python3", "python3-cryptography", "python3-fido2", "git", "curl", "ca-certificates", "util-linux", "coreutils",
         "hostname", "mount", "passwd", "procps", "gawk", "findutils")
SCOPES = ("tools", "system")
VALID_SECONDS = 3600
APT = "/usr/bin/apt-get"
REBOOT = Path("/run/reboot-required")
CONFIG = ["-o", "Acquire::Retries=2", "-o", "Acquire::http::Timeout=30",
          "-o", "Acquire::https::Timeout=30", "-o", "DPkg::Lock::Timeout=10"]
ENV = dict(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C", HOME="/root",
           DEBIAN_FRONTEND="noninteractive", NEEDRESTART_MODE="l")
INSTALL_LINE = re.compile(r"Inst ([a-z0-9][a-z0-9.+:-]*) (?:\[([^\s\]]+)\] )?\(([^\s)]+)")
SUMMARY = re.compile(r"^(\d+) upgraded, (\d+) newly installed, (\d+) to remove and (\d+) not upgraded\.", re.M)


def command(*args, install=False):
    # No inherited backup credentials, user-supplied flags or shell expansion.
    # Do not terminate dpkg in the middle of a package transaction.
    result = subprocess.run(args, stdin=subprocess.DEVNULL, env=ENV, umask=0o022,
                            stdout=sys.stderr if install else subprocess.PIPE, text=True,
                            errors="replace", timeout=None if install else 600, check=True)
    return result.stdout


def installed_versions():
    rows = command("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Abbrev} ${Package} ${Architecture} ${Version}\\n")
    installed, held = {}, set()
    for row in rows.splitlines():
        fields = row.split()
        if len(fields) != 4 or fields[0][1:] != "i":
            continue
        status, name, arch, version = fields
        installed[name+":"+arch] = version
        installed[name] = version
        if status.startswith("h"):
            held.add(name)
    return installed, held


def installed_tools():
    installed, held = installed_versions()
    return {k:installed[k] for k in TOOLS if k in installed}, sorted(held.intersection(TOOLS))


def arguments(scope, installed, held):
    if scope == "system":
        return ["--no-remove", "upgrade"]
    if scope != "tools":
        raise ValueError("Unbekannter Paketumfang.")
    names = [name for name in TOOLS if name in installed and name not in held]
    return ["--no-remove", "--only-upgrade", "install", "--", *names] if names else []


def parse_plan(output):
    changes = []
    summary = SUMMARY.search(output)
    for line in output.splitlines():
        if line.startswith(("Remv ", "Purg ")):
            raise ValueError("Entfernen von Paketen nicht erlaubt.")
        if line.startswith("Inst "):
            match = INSTALL_LINE.match(line)
            if not match:
                raise ValueError("Unbekanntes Paketformat.")
            name, old, new = match.groups()
            changes.append(dict(name=name, old=old, new=new))
    if (not summary or int(summary[3]) or int(summary[1])+int(summary[2]) != len(changes)
            or len(changes) > 2000):
        raise ValueError("Unvollständige oder zu umfangreiche APT-Vorschau.")
    blocked = any(row["name"].split(":")[0] == "borgbackup" and
                  not re.match(r"^(?:\d+:)?1\.(?:[2-9]|[1-9]\d+)\.", row["new"]) for row in changes)
    return dict(changes=changes, blocked=blocked, deferred=int(summary[4]))


def simulate(args):
    if not args:
        return dict(changes=[], blocked=False, deferred=0)
    return parse_plan(command(APT, *CONFIG, "--simulate", *args))


def inspect():
    installed, held = installed_tools()
    plans = {scope: simulate(arguments(scope, installed, held)) for scope in SCOPES}
    policy = command("/usr/bin/apt-cache", "policy", "borgbackup")
    candidate = re.search(r"^  Candidate: (\S+)", policy, re.M)
    return dict(installed=installed, held=held, plans=plans, reboot=REBOOT.exists(),
                candidate=candidate[1] if candidate else None)


def publish(status, **fields):
    now = int(time.time())
    record = dict(status=status, time=now, reboot=REBOOT.exists())
    record.update(fields)
    if status == "ready":
        record.update(id=secrets.token_hex(16), expires=now+VALID_SECONDS)
    with state.transaction() as data:
        if "lastInstall" not in record and data.get("packages", {}).get("lastInstall"):
            record["lastInstall"] = data["packages"]["lastInstall"]
        data["packages"] = record
    return record


def check():
    try:
        command(APT, *CONFIG, "-o", "APT::Update::Error-Mode=any", "update")
        values = inspect()
        return publish("ready", **values)
    except (OSError, ValueError, subprocess.SubprocessError):
        publish("error", reason="check")
        raise


def apply(scope, plan_id):
    snapshot = state.read_status().get("packages", {})
    now = int(time.time())
    if (scope not in SCOPES or snapshot.get("status") != "ready" or not plan_id
            or snapshot.get("id") != plan_id or not snapshot["time"] <= now < snapshot["expires"]):
        raise ValueError("Paketvorschau fehlt oder ist veraltet. Erneut prüfen.")
    expected = snapshot["plans"][scope]
    if expected["blocked"] or not expected["changes"]:
        raise ValueError("Kein zulässiges Update.")
    reason = "changed"
    try:
        installed, held = installed_tools()
        args = arguments(scope, installed, held)
        if (installed != snapshot["installed"] or held != snapshot["held"]
                or simulate(args) != expected or time.time() >= snapshot["expires"]):
            raise ValueError("APT-Vorschau hat sich geändert. Erneut prüfen.")
        publish("installing", scope=scope)
        reason = "install"
        command(APT, *CONFIG, "-y", "-o", "Dpkg::Options::=--force-confold", *args, install=True)
        reason = "verify"
        versions, _ = installed_versions()
        if any(versions.get(row["name"]) != row["new"] for row in expected["changes"]):
            raise ValueError("Installierte Versionen weichen von der Vorschau ab.")
        result = inspect()
        return publish("ready", lastInstall=dict(time=int(time.time()), scope=scope,
                                                 count=len(expected["changes"])), **result)
    except (OSError, ValueError, subprocess.SubprocessError):
        publish("error", reason=reason)
        raise


def describe(record):
    for scope in SCOPES:
        plan = record["plans"][scope]
        print(f"{scope} · {len(plan['changes'])} Paketupdates")
        for line in plan["changes"]:
            print(f"  {line['name']}  {line['old'] or 'neu'} → {line['new']}")
        if plan["blocked"]:
            print("  Gesperrt. Borg 1.2–1.x erforderlich.")
    if record["reboot"]:
        print("Neustart erforderlich. Bitte separat planen.")


def main(action, *args):
    if os.geteuid() != 0:
        sys.exit("Root-Rechte erforderlich.")
    state.STATE.mkdir(parents=True, exist_ok=True)
    with (state.STATE / "backup.lock").open("a") as lock:
        os.fchmod(lock.fileno(), 0o644)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "packages" and not args:
            describe(check())
        elif action == "applyPackages" and len(args) == 2:
            describe(apply(*args))
        elif action == "interactive" and len(args) == 1 and args[0] in SCOPES:
            record = check()
            describe(record)
            scope = args[0]
            plan = record["plans"][scope]
            if plan["blocked"] or not plan["changes"]:
                sys.exit("Keine installierbaren Updates für diese Auswahl.")
            if not sys.stdin.isatty() or input(f"Zur Installation {scope} eingeben: ") != scope:
                sys.exit("Abgebrochen.")
            describe(apply(scope, record["id"]))
        else:
            sys.exit("Ungültiger Paketauftrag.")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except BlockingIOError:
        sys.exit("Backup oder Wartung läuft.")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"APT · {error}")
