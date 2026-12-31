"""One local, socket-activated job. No network listener, no shell interpolation."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import jobs
import mail_alerts
import signal
import provision
import state
import targets

SCRIPT = Path(__file__).resolve().parents[1] / "bin/web-job.sh"


def reply(payload):
    print(json.dumps(payload), flush=True)


def browse(stream, path, search=False):
    # Bound memory independently of the size of the archive.
    prefix = path + "/" if path else ""
    needle = path.casefold()
    children = {}
    more = False
    for line in stream:
        item = json.loads(line)
        name = item["path"]
        if search:
            if needle not in name.casefold() or not jobs.safe_path(name):
                continue
            child, separator = name, ""
        else:
            if not name.startswith(prefix) or not jobs.safe_path(name):
                continue
            child, separator, _ = name[len(prefix):].partition("/")
        if child in children:
            continue
        if len(children) >= 300:
            more = True
            continue
        children[child] = dict(name=child, directory=bool(separator or item.get("type") == "d"),
                               size=item.get("size", 0))
    return dict(items=sorted(children.values(), key=lambda row: (not row["directory"], row["name"])), more=more)


def execute(job, arguments):
    action, _, _, path = arguments
    listing = action in ("archives", "browse", "search", "preview")
    with subprocess.Popen([str(SCRIPT), *arguments, job["id"]], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE if listing else sys.stderr) as child:
        if action == "archives":
            records = json.load(child.stdout)["archives"]
            job["archives"] = [a["name"] for a in reversed(records)
                               if jobs.ARCHIVE.fullmatch(a["name"]) and "::" not in a["name"]]
        elif action == "preview":
            job["preview"] = json.load(child.stdout)
        elif action in ("browse", "search"):
            job.update(browse(child.stdout, path, search=action == "search"))
        if child.wait():
            raise ValueError("Borg-Auftrag fehlgeschlagen.")
    if action == "restore":
        job["destination"] = str(state.STATE / "restores" / job["id"])


def main():
    os.umask(0o077)
    state.STATE.mkdir(parents=True, exist_ok=True)
    # The systemd instance handles one request and exits after the job.
    lock = (state.STATE / "web-job.lock").open("a")
    os.fchmod(lock.fileno(), 0o644)
    try:
        if sys.stdin.isatty():
            raise ValueError("Nur über lokalen Dienst.")
        raw = sys.stdin.buffer.readline(32769)
        if len(raw) > 32768 or not raw.endswith(b"\n"):
            raise ValueError("Auftrag zu groß.")
        request = json.loads(raw)
        arguments = jobs.validate(request)
        action, name, _, _ = arguments
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action not in ("enable", "disable", "updates", "monitor", "mailSave", "mailTest"):
            with (state.STATE / "backup.lock").open("a") as backup:
                os.fchmod(backup.fileno(), 0o644)
                fcntl.flock(backup, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ("mailSave", "mailTest"):
            try:
                mail = mail_alerts.prepare(request)
            except ValueError as error:
                return reply({"error": str(error)})
        elif action in jobs.PROVISION:
            provision.check(request)
        elif name:
            entry = targets.inventory(state.CONFIG, [name]).get(name)
            profile = state.preferences().get("sites", {}).get(name, targets.DEFAULT)
            if not entry or entry["pending"] or entry["binding"] != targets.binding(profile):
                raise ValueError("Standort noch nicht freigegeben.")
    except BlockingIOError:
        return reply({"error": "Backup oder Wartung läuft. Bitte später erneut versuchen."})
    except provision.Invalid as error:
        return reply({"error": str(error)})
    except (ValueError, RuntimeError, OSError):
        return reply({"error": "Ungültiger Auftrag oder fehlende Freigabe."})
    job = dict(action=action, name=name, id=uuid.uuid4().hex, status="running", start=int(time.time()))
    state.atomic(state.JOB, job, 0o644)
    try:
        reply(job)
        if action == "mailSave":
            mail_alerts.save(mail)
        elif action == "mailTest":
            signal.signal(signal.SIGALRM, mail_alerts.timeout)
            signal.alarm(25)
            try:
                if not mail_alerts.send(mail, "Testnachricht des Borg Toolkit. Der SMTP-Versand ist eingerichtet.", test=True):
                    raise ValueError("Testmail fehlgeschlagen.")
            finally:
                signal.alarm(0)
        elif action in jobs.PROVISION:
            job.update(provision.run(request))
        else:
            execute(job, arguments)
        job["status"] = "ok"
    except Exception as error:
        print("Job failed:", error, file=sys.stderr)
        job["status"] = "error"
        if action in ("restore", "dryrun", "doctor", "applyPackages", "installToolkit", "targetAdd", "targetRemove", "sourceAdd"):
            try:
                subprocess.run([sys.executable, "-B", str(SCRIPT.parent.parent/"web/mail_alerts.py")],
                               input=f"❌ Webauftrag fehlgeschlagen · {action} {name}", text=True,
                               stdout=subprocess.DEVNULL, timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                print("E-Mail-Versand fehlgeschlagen.", file=sys.stderr)
    finally:
        job["end"] = int(time.time())
        state.atomic(state.JOB, job, 0o644)


if __name__ == "__main__":
    main()
