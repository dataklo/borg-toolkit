"""Small, secret-free backup journal and typed preferences shared with the UI."""
import fcntl
from contextlib import contextmanager
import json
import os
from pathlib import Path
import targets
import resources
import socket
import stat
import sys
import tempfile
import time

CONFIG = Path(os.environ.get("CONFIG_DIR", "/etc/borg-toolkit"))
STATE = Path(os.environ.get("STATE_DIR", "/var/lib/borg-toolkit"))
JOB = STATE / "web-job.json"
JOURNAL = STATE / "dashboard.json"
PREFS = Path(os.environ.get("WEB_SETTINGS_DIR", "/var/lib/borg-toolkit-web")) / "settings.json"
DEFAULTS = {"compression": "zstd,3", "jobs": 1, "hours": 26}
LIMITS = {"jobs": 8, "hours": 720, "stagger": 120, "load": 300, "monitorMinutes": 1440, "updateDays": 30, "packageDays": 30, "alerts": 1}


def validate(values):
    if not isinstance(values, dict) or values.keys() - (LIMITS.keys() | DEFAULTS.keys() | {"sites", "resources"}):
        raise ValueError("Unbekannte Einstellung")
    for key, value in values.items():
        if key == "sites":
            targets.validate(value)
        elif key == "resources":
            resources.validate(value)
        elif key == "compression":
            if not isinstance(value, str) or not targets.COMPRESSION.fullmatch(value):
                raise ValueError("Ungültige Kompression")
        elif key == "jobs" and value == "all":
            continue
        elif type(value) is not int or not (0 if key in ("load", "stagger", "monitorMinutes", "updateDays", "packageDays", "alerts") else 1) <= value <= LIMITS[key]:
            raise ValueError("Wert außerhalb des erlaubten Bereichs")
    return values


MAX_SIZE = 512 * 1024


def preferences():
    # The unprivileged service can replace this file. Never source it in Bash.
    try:
        fd = os.open(PREFS, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Keine reguläre Datei")
        raw = stream.read(MAX_SIZE + 1)
        if len(raw) > MAX_SIZE:
            raise ValueError("Datei zu groß")
        return validate(json.loads(raw))


def atomic(path, data, mode=0o600, owner=None):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            if owner:
                os.fchown(fd, *owner)
            os.fchmod(fd, mode)
            os.fsync(fd)
        os.replace(temp, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temp).unlink(missing_ok=True)


def read_status():
    try:
        return json.loads(JOURNAL.read_bytes())
    except FileNotFoundError:
        return {"runs": [], "defaults": DEFAULTS, "host": socket.gethostname()}


@contextmanager
def transaction():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / ".journal.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_status()
        yield data
        atomic(JOURNAL, data, 0o644)


def interrupted(run):
    run.update(status="interrupted", step="interrupted")
    for repo in run["repos"]:
        if repo["status"] in ("running", "pending"):
            repo["status"] = "interrupted"


def run_forecast(data, now):
    """Estimate remaining wall time from recent successful per-target runs."""
    runs = data.get("runs", [])
    if not runs or runs[0].get("status") != "running":
        return None
    current = runs[0]
    tasks, sample_counts, running = [], [], []
    for repo in current.get("repos", []):
        status = repo.get("status")
        if status not in ("running", "pending"):
            continue
        samples = []
        for past in runs[1:]:
            prior = next((item for item in past.get("repos", [])
                          if item.get("name") == repo.get("name") and item.get("status") == "ok"
                          and isinstance(item.get("start"), (int, float))
                          and isinstance(item.get("end"), (int, float))), None)
            if prior and prior["end"] > prior["start"]:
                samples.append(prior["end"] - prior["start"])
                if len(samples) == 5:
                    break
        if not samples:
            prior = data.get("lastGood", {}).get(repo.get("name"), {})
            if isinstance(prior.get("start"), (int, float)) and isinstance(prior.get("end"), (int, float)) and prior["end"] > prior["start"]:
                samples.append(prior["end"] - prior["start"])
        if not samples:
            return None
        samples.sort()
        middle = len(samples) // 2
        typical = (samples[middle] if len(samples) % 2 else
                   (samples[middle - 1] + samples[middle]) / 2)
        sample_counts.append(len(samples))
        if status == "running":
            elapsed = max(0, now - repo.get("start", now))
            if elapsed >= typical:
                return dict(uncertain=True, samples=min(sample_counts))
            running.append(max(0, typical - elapsed))
        else:
            tasks.append(typical)

    if not sample_counts:
        return None
    slots_count = min(max(1, int(current.get("jobs", 1))), len(sample_counts))
    slots = running[:slots_count]
    slots.extend([0] * (slots_count - len(slots)))
    for task in sorted(tasks, reverse=True):
        slot = min(range(slots_count), key=slots.__getitem__)
        slots[slot] += task
    waiting = current.get("waiting") or {}
    pause = max(0, waiting.get("until", now) - now)
    return dict(uncertain=False, seconds=int(max(slots, default=0) + pause),
                samples=min(sample_counts))


def read_job(setup=False):
    try:
        job = json.loads(((STATE/"setup-job.json") if setup else JOB).read_bytes())
        if job["status"] == "running":
            try:
                with (STATE / ("setup-job.lock" if setup else "web-job.lock")).open() as lock:
                    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    job["status"] = "interrupted"
            except BlockingIOError:
                pass
        return job
    except (OSError, ValueError):
        return {}


def snapshot():
    data = read_status()
    if data["runs"] and data["runs"][0]["status"] == "running":
        # The kernel releases this lock even after power loss or SIGKILL.
        try:
            with (STATE / "backup.lock").open() as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                interrupted(data["runs"][0])
        except BlockingIOError:
            pass
        except FileNotFoundError:
            interrupted(data["runs"][0])
    try:
        data["overrides"] = preferences()
    except (ValueError, OSError, RecursionError):
        data.update(overrides={}, invalid=True)
    data["now"] = int(time.time())
    data["forecast"] = run_forecast(data, data["now"])
    data["defaults"] = dict(monitorMinutes=15, updateDays=1, packageDays=0, alerts=1, **data["defaults"])
    if "packages" in data:
        data["packages"]["reboot"] = Path("/run/reboot-required").exists()
    data["version"] = Path(__file__).with_name("VERSION").read_text().strip()
    data["job"] = {k:v for k,v in read_job().items() if k not in ("items", "archives", "preview", "publicKey")}
    data["cpu"] = dict(cores=len(os.sched_getaffinity(0)), load=round(os.getloadavg()[0], 2))
    prefs = data["overrides"]
    try:
        data["metrics"] = resources.dashboard_sample()
    except (OSError,ValueError,KeyError):
        data["metrics"] = None
    running = data["runs"] and data["runs"][0]["status"] == "running"
    policy = data["runs"][0].get("limits",{}) if running else prefs.get("resources",{})
    data["resourceDefaults"] = resources.DEFAULT
    data["limits"] = resources.validate(policy)
    data["rate"],data["paused"] = resources.bandwidth(data["limits"])
    data["targets"] = targets.status(data, prefs.get("sites", {}), prefs.get("hours", data["defaults"]["hours"]), data["now"])
    data["storage"] = {name:usage(entry, prefs.get("sites", {}).get(name, {}).get("capacity", 0))
                       for name, entry in data.get("storage", {}).items() if name in data.get("repos", [])}
    data["timezone"] = time.strftime("%Z")
    for record in data["targets"].values():
        for key in ("next", "retry"):
            if record[key]:
                record[key+"Text"] = time.strftime("%d.%m.%Y, %H:%M %Z", time.localtime(record[key]))
    return data


def measure(data, name, now, size, path, limit=0):
    entry = data.setdefault("storage", {}).setdefault(name, {"samples": []})
    samples = entry["samples"]
    if samples and samples[-1][0] // 86400 == now // 86400:
        samples.pop()
    samples.append([now, int(size)])
    del samples[:-180]
    if limit is not None:
        entry["limit"] = int(limit)
    entry.update(total=0, free=0)
    if path.startswith("/"):
        try:
            fs = os.statvfs(path)
            entry.update(total=fs.f_blocks * fs.f_frsize, free=fs.f_bavail * fs.f_frsize)
        except OSError:
            pass


def usage(entry, manual_gb):
    samples = entry["samples"]
    now, used = samples[-1]
    limit = manual_gb * 10**9 or entry.get("limit", 0)
    total = limit or entry["total"]
    free = max(0, limit-used) if limit else entry["free"]
    if limit and entry["total"]:
        free = min(free, entry["free"])
    start, previous = next((s for s in samples if s[0] >= now-30*86400), samples[0])
    if start == now:
        start, previous = samples[max(0, len(samples)-2)]
    growth = round((used-previous)*86400/(now-start)) if now-start >= 3600 else None
    days = int(free/growth) if total and growth and growth > 0 else None
    return dict(samples=samples, total=total, free=free, used=used, growth=growth, days=days,
                source="manual" if manual_gb else "server" if limit else "filesystem" if total else "unknown")


def apply_event(data, event, args):
    now = int(time.time())
    runs = data["runs"]
    if event == "sync":
        timer, next_run, compression, jobs, hours, *repos = args
        import protection
        try:
            data["encryptedStorage"] = not any(protection.unprotected([CONFIG, STATE, PREFS.parent]))
        except OSError:
            data["encryptedStorage"] = False
        data["timer"] = dict(status=timer, next=int(next_run), recorded=now,
                             supervision=os.getenv("SUPERVISION_STATUS", "unknown"))
        if data.get("repos") != repos:
            data.pop("checks", None)
        data["defaults"] = dict(compression=compression, jobs="all" if jobs == "all" else int(jobs), hours=int(hours))
        data["defaults"].update(stagger=int(os.getenv("REPO_STAGGER_MIN", "0")), load=int(os.getenv("REPO_LOAD_PERCENT", "0")))
        if (CONFIG/"smtp.json").exists():
            import mail_alerts
            try:
                data["mail"] = mail_alerts.public(mail_alerts.load())
            except (ValueError, OSError, KeyError, TypeError):
                data["mail"] = {"invalid": True}
        else:
            data.pop("mail", None)
            data.pop("mailDelivery", None)
        data["webSetup"] = (CONFIG/"web-setup.enabled").is_file()
        data["inventory"] = targets.inventory(CONFIG, repos)
        data["sources"] = sorted(f.stem for f in (CONFIG/"sources.d").glob("*.conf") if targets.valid_name(f.stem))
        data["sourceVersions"] = {name: str((CONFIG/"sources.d"/(name+".conf")).stat().st_mtime_ns)
                                  for name in data["sources"]}
        data["repos"] = repos
        data["host"] = socket.gethostname()
        success = STATE / "last_success"
        if success.exists():
            from datetime import datetime
            data["success"] = int(datetime.fromisoformat(success.read_text().strip()).timestamp())
        else:
            data.pop("success", None)
    elif event == "recover":
        # Called only by the runner with backup.lock exclusively held. Persist
        # a power loss / SIGKILL before selecting any new or retrying targets.
        if runs and runs[0]["status"] == "running":
            interrupted(runs[0])
            apply_event(data, "finish", ("interrupted", "interrupted"))
    elif event == "check":
        check, status = args
        data.setdefault("checks", {})[check] = dict(status=status, time=now)
    elif event == "begin":
        work, mode, *start_args = args
        apply_event(data, "start", start_args)
        runs[0]["scheduled"] = mode == "scheduled"
        runs[0].update(load=int(os.getenv("REPO_LOAD_PERCENT","0")),
                       stagger=int(os.getenv("REPO_STAGGER_MIN","0")))
        config = Path(work)/"resources.json"
        if config.exists():
            runs[0]["limits"] = {k:v for k,v in json.loads(config.read_text()).items() if v != resources.DEFAULT[k]}
        for repo in runs[0]["repos"]:
            data.setdefault("overlaps", {}).pop(repo["name"], None)
            policy = Path(work) / (repo["name"] + ".policy")
            fields = dict(line.split("=", 1) for line in policy.read_text().splitlines())
            selected = fields["sources"].split() or data.get("sources", [])
            repo["sources"] = {source: data.get("sourceVersions", {}).get(source) for source in selected}
            repo["excludeCount"] = len((Path(work)/(repo["name"]+".excludes")).read_text().splitlines())
            repo.update(upload=int(fields.get("upload",0)),network=fields.get("network","internet"),compression=fields["compression"], chunks=fields["chunks"], attempt=int(fields["attempt"]), checkpoint=int(fields["checkpoint"]))
        levels = {repo["compression"] for repo in runs[0]["repos"]}
        if levels:
            runs[0]["compression"] = next(iter(levels)) if len(levels) == 1 else "Je Ziel"
    elif event == "start":
        archive, compression, jobs, *names = args
        if runs and runs[0]["status"] == "running":
            interrupted(runs[0])
        runs.insert(0, dict(archive=archive, start=now, jobs=int(jobs), peak=0, compression=compression,
                            status="running", repos=[dict(name=n, status="pending") for n in names]))
        del runs[60:]
    elif event == "capacity":
        name, size, path, limit = args
        measure(data, name, now, size, path, limit)
    elif event == "waiting":
        reason, name, until, load = args
        current = runs[0]
        if reason:
            current["waiting"] = dict(reason=reason, name=name, until=int(until), load=load)
        elif not name or (current.get("waiting") or {}).get("name") == name:
            current["waiting"] = None
        for repo in current["repos"]:
            if not name or repo["name"] == name:
                if reason:
                    repo.update(waitReason=reason)
                else:
                    repo.pop("waitReason",None)
    elif event == "repo":
        name, status, step, kind, stats_file, *paths = args
        repo = next(r for r in runs[0]["repos"] if r["name"] == name)
        repo.update(status=status, step=step, kind=kind)
        if status == "running":
            repo.setdefault("start", now)
            active = sum(r["status"] == "running" for r in runs[0]["repos"])
            runs[0]["peak"] = max(active, runs[0]["peak"])
        else:
            repo["end"] = now
            if stats_file:
                details = json.loads(Path(stats_file).read_bytes())
                stats = details["archive"]["stats"]
                size = details.get("cache", {}).get("stats", {}).get("unique_csize")
                if size is not None:
                    measure(data, name, now, size, paths[0] if paths and kind != "s3" else "", None)
                repo.update(size=stats["original_size"], added=stats["deduplicated_size"],
                            files=stats["nfiles"], repoId=details.get("repository", {}).get("id"),
                            archiveId=details["archive"].get("id"))
    elif event == "finish":
        status, step = args
        runs[0].update(status=status, step=step, end=now, waiting=None)
        for repo in runs[0]["repos"]:
            if repo["status"] in ("pending", "running"):
                repo["status"] = "skipped"
            # Keep the latest result for infrequent targets beyond the 60-run list.
            data.setdefault("lastResult", {})[repo["name"]] = dict(repo, archive=runs[0]["archive"])
            if repo["status"] == "ok" and step in ("backup", "complete", "interrupted"):
                data.setdefault("lastGood", {})[repo["name"]] = dict(repo, archive=runs[0]["archive"])
                data.setdefault("lastByRepo", {})[repo["name"]] = repo["end"]
                data.setdefault("failedByRepo", {}).pop(repo["name"], None)
                data.setdefault("attempts", {}).pop(repo["name"], None)
            else:
                data.setdefault("failedByRepo", {})[repo["name"]] = now
                data.setdefault("attempts", {})[repo["name"]] = repo.get("attempt", 1)
        if status == "ok":
            data["success"] = now
        # The global lock also blocks other destinations while this run is
        # active. Coalesce missed slots rather than replaying a backlog.
        if status != "interrupted":
            try:
                profiles = preferences().get("sites", {})
            except (OSError, ValueError, RecursionError):
                return
            for name, registration in data.get("inventory", {}).items():
                site = profiles.get(name, targets.DEFAULT)
                slot, _ = targets.slots(site, now)
                if (slot and runs[0]["start"] < slot <= now and slot >= registration["since"]
                        and not registration["pending"] and registration["binding"] == targets.binding(site)):
                    action = site["overlap"]
                    data.setdefault("overlaps", {})[name] = dict(slot=slot, action=action)
                    runs[0].setdefault("overlap", {})[name] = action

    else:
        raise ValueError(event)


def main(event, *args):
    if event == "alerts":
        print(preferences().get("alerts", 1))
        return
    if event == "export":
        atomic(Path(args[0]), preferences())
        return
    if event in ("validate", "restore"):
        config = Path(args[0])
        if config.stat().st_size > MAX_SIZE:
            sys.exit("Konfiguration zu groß")
        values = validate(json.loads(config.read_bytes()))
        if event == "restore":
            PREFS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            directory = PREFS.parent.stat()
            atomic(PREFS, values, owner=(directory.st_uid, directory.st_gid))
        return
    if event == "allow-purge":
        site = preferences().get("sites", {}).get(args[0], {})
        if site.get("protect") or site.get("append"):
            sys.exit("Geschütztes Repository. Löschen abgelehnt.")
        return
    if event == "limit":
        name, = args
        print(preferences().get("sites", {}).get(name, {}).get("capacity", 0) * 10**9)
        return
    if event == "activate":
        name, = args
        site = preferences().get("sites", {}).get(name)
        if not site or site["kind"] == "native":
            sys.exit("Kein neuer Standort mit dieser Kennung.")
        print(site["kind"], site["address"], int(site["append"]), targets.binding(site), sep="\n")
        return
    if event in ("plan", "health"):
        prefs = preferences()
        data = read_status()
        data["repos"] = sorted(p.stem for p in (CONFIG/"repos.d").glob("*.conf") if not p.name.startswith("."))
        data["inventory"] = targets.inventory(CONFIG, data["repos"])
        if event == "plan":
            work, mode, requested, compression, hours = args
            resources.freeze(Path(work),prefs.get("resources",{}))
            targets.plan(data, prefs, Path(work), mode, requested, compression, int(hours))
        elif prefs.get("sites"):
            checks = targets.status(data, prefs["sites"], int(args[0]), int(time.time()))
            warnings = []
            for name in checks:
                if not prefs["sites"].get(name, targets.DEFAULT)["enabled"]:
                    continue
                if not checks[name]["ready"]:
                    warnings.append(f"{name} (nicht bereit)")
                elif checks[name]["exhausted"]:
                    warnings.append(f"{name} (Wiederholungen erschöpft)")
                elif checks[name]["late"]:
                    warnings.append(f"{name} (überfällig)")
            print(", ".join(warnings) or "ok")
        else:
            print("legacy")
        return
    if event == "preferences":
        try:
            values = preferences()
        except (ValueError, OSError, RecursionError):
            print("Ungültige Web-Einstellungen, verwende env.", file=sys.stderr)
            return
        for key, value in values.items():
            if key not in ("sites","resources"):
                print(f"{key}={value}")
        return
    if event == "recover":
        runs = read_status()["runs"]
        if not runs or runs[0]["status"] != "running":
            return
    with transaction() as data:
        apply_event(data, event, args)
        if event == "finish" and "queue" in data["runs"][0].get("overlap", {}).values():
            print("queue")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(f"Borg Toolkit: {error}")
