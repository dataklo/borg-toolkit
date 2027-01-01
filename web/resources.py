"""Linux host measurements, admission policy and per-run SSH traffic pacing."""
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import threading
import sys
import time

DEFAULT = dict(cpu=0, available=0, memory=0, reserve=0, warnRam=0, lowRam="wait",
               interval=5, timeout=0, nice=0, io="system", minRate=0, rate=0, unit="Mbit/s",
               windows=[], events=[], sustained=120, cooldown=3600)
EVENTS = dict(cpu="CPU-Auslastung dauerhaft hoch", ram="Zu wenig Arbeitsspeicher",
              timeout="Maximale Wartezeit überschritten", control="Fehler bei der Ressourcensteuerung",
              recovery="Normalzustand wiederhergestellt")


def validate(values):
    def check(ok):
        if not ok:
            raise ValueError("Ressourcen prüfen. Grenzen, Zeitfenster und Einheiten beachten.")

    def rate(entry):
        check(entry["unit"] in ("Mbit/s", "MiB/s") and type(entry["rate"]) in (int, float)
              and (entry["rate"] == 0 or .01 <= entry["rate"] <= 100000))

    check(type(values) is dict and values.keys() <= DEFAULT.keys())
    r = {**DEFAULT, **values}
    for key, low, high in (("cpu",0,100), ("memory",0,100), ("warnRam",0,100), ("nice",-20,19),
                           ("interval",1,300), ("timeout",0,604800), ("sustained",0,86400),
                           ("cooldown",0,604800)):
        check(type(r[key]) is int and low <= r[key] <= high)
    for key in ("available","reserve","minRate"):
        check(type(r[key]) in (int,float) and 0 <= r[key] <= 1000000)
    check(r["lowRam"] in ("wait","skip") and r["io"] in ("system","normal","low","idle"))
    check(type(r["events"]) is list and all(type(e) is str and e in EVENTS for e in r["events"])
          and len(set(r["events"])) == len(r["events"]))
    rate(r)
    check(type(r["windows"]) is list and len(r["windows"]) <= 32)
    for w in r["windows"]:
        check(type(w) is dict and w.keys() == {"start","end","days","rate","unit","pause"})
        check(type(w["pause"]) is bool and type(w["days"]) is list and w["days"]
              and all(type(d) is int and 1 <= d <= 7 for d in w["days"])
              and len(set(w["days"])) == len(w["days"]))
        check(all(type(w[k]) is str and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", w[k], re.ASCII)
                  for k in ("start","end")) and w["start"] != w["end"])
        rate(w)
    return r


def bandwidth(r, now=None):
    """First matching local-time window wins. Overnight windows belong to the start day."""
    now = now or datetime.now()
    at = now.strftime("%H:%M")
    for w in r["windows"]:
        start, end = w["start"], w["end"]
        day = now.isoweekday()
        if start > end and at < end:
            day = (day-2) % 7 + 1
        elif not (start <= at < end or start > end and at >= start):
            continue
        if day in w["days"]:
            break
    else:
        w = r
    return int(w["rate"] * (125000 if w["unit"] == "Mbit/s" else 1048576)), w.get("pause", False)


def memory(proc=Path("/proc"), root=Path("/sys/fs/cgroup")):
    fields = {a: int(b)*1024 for a,b in re.findall(r"^(MemAvailable|MemTotal):\s+(\d+)",
                                                    (proc/"meminfo").read_text(), re.M)}
    total, free = fields["MemTotal"], fields["MemAvailable"]
    constrained = False
    try:
        groups = (proc/"self/cgroup").read_text().splitlines()
    except OSError:
        groups = []
    for group in groups:
        _, controllers, path = group.split(":",2)
        if controllers and "memory" not in controllers.split(","):
            continue
        base = root/"memory" if controllers else root
        limit, usage = ("memory.limit_in_bytes","memory.usage_in_bytes") if controllers else ("memory.max","memory.current")
        folder = base/path.lstrip("/") if ".." not in Path(path).parts else base
        while folder.is_relative_to(base):
            try:
                maximum = (folder/limit).read_text().strip()
                if maximum != "max":
                    cap = int(maximum)
                    remaining = max(0, cap-int((folder/usage).read_text()))
                    constrained |= cap < total or remaining < free
                    total, free = min(total,cap), min(free,remaining)
            except FileNotFoundError:
                pass
            folder = folder.parent
    if total <= 0 or not 0 <= free <= total:
        raise ValueError("Ungültiger Speicherwert")
    return dict(total=total, available=free, used=total-free, constrained=constrained,
                percent=100*(total-free)/total)


def counters():
    with open("/proc/stat") as stream:
        ticks = list(map(int,stream.readline().split()[1:9]))
    rx = tx = 0
    for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
        interface, fields = line.split(":",1)
        if interface.strip() != "lo":
            words = fields.split()
            rx += int(words[0])
            tx += int(words[8])
    return time.monotonic(), sum(ticks), sum(ticks[3:5]), rx, tx


_lock = threading.Lock()
_previous = None
_recent = None


def dashboard_sample():
    # Keep one rolling sample in the web service. Repeated polls must not
    # delay navigation or distort measurements for other sessions.
    global _previous, _recent
    with _lock:
        now = counters()
        if _recent and now[0]-_previous[0] < .25:
            return _recent
        _recent = sample(_previous)
        _previous = counters()
        return _recent


def sample(before=None):
    if before is None:
        before = counters()
        time.sleep(.15)
    ram = memory()
    after = counters()
    elapsed, ticks, idle, rx, tx = [a-b for a,b in zip(after,before)]
    if ticks <= 0:
        raise ValueError("Keine CPU-Messung")
    return dict(cpu=max(0,min(100,100*(ticks-idle)/ticks)), ram=ram,
                download=max(0,rx/elapsed), upload=max(0,tx/elapsed))


def pressure(r, stats, active):
    ram = stats["ram"]
    minimum = (r["available"] + (r["reserve"] if active else 0))*10**9
    if ram["available"] < minimum or (r["memory"] and ram["percent"] >= r["memory"]):
        return "ram"
    if active and r["cpu"] and stats["cpu"] >= r["cpu"]:
        return "cpu"
    return ""


def freeze(work, values):
    r = validate(values)
    (work/"resources.json").write_text(json.dumps(r))
    gate = any(r[k] for k in ("cpu","memory","available","reserve","minRate","windows"))
    monitor = gate or bool(r["events"])
    shaped = r["rate"] or any(w["rate"] for w in r["windows"])
    fields = [r["interval"],r["timeout"] or (3600 if gate else 0),r["nice"],r["io"],r["lowRam"],int(monitor),int(bool(shaped))]
    (work/"pacing").write_text(" ".join(map(str,fields))+"\n")


def events(r, history, stats, now, problem="", admitted=False):
    """Return transitions and rate-limited reminders, using persisted wall-clock timestamps."""
    enabled = r["events"]
    active = {}
    if stats:
        active["cpu"] = bool(r["cpu"] and stats["cpu"] >= r["cpu"])
        active["ram"] = pressure(r,stats,False) == "ram" or bool(r["warnRam"] and stats["ram"]["percent"] >= r["warnRam"])
    if problem:
        active[problem] = True
    if stats and not problem:
        active["control"] = False
        if admitted:
            active["timeout"] = False
    for key, high in active.items():
        item = history.setdefault(key,{})
        if high:
            since = item.setdefault("since",now)
            if key == "cpu" and now-since < r["sustained"]:
                continue
            if key in enabled and now-item.get("last",-10**12) >= r["cooldown"]:
                item.update(last=now, sent=True)
                yield ("❌ " if key in ("timeout","control") else "⚠️ ")+EVENTS[key]
        else:
            item.pop("since",None)
            if item.pop("sent",False) and "recovery" in enabled and now-item.get("recovery",-10**12) >= r["cooldown"]:
                item["recovery"] = now
                yield "✅ Ressourcen · "+EVENTS["recovery"]+" · "+EVENTS[key]


def observe(r, stats, problem="", name="", admitted=False):
    if not r["events"]:
        return
    import state
    with (state.STATE/"resources.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path = state.STATE/"resource-events.json"
        history = json.loads(path.read_text()) if path.exists() else {}
        messages = list(events(r,history,stats,int(time.time()),problem,admitted))
        if messages:
            for msg in messages:
                print(msg+(" · "+name if name else ""))
        state.atomic(path,history)


def check(command, args):
    import state
    if command == "monitor":
        r = validate(state.preferences().get("resources",{}))
        if not r["events"]:
            return
    else:
        r = validate(json.loads((Path(args[0])/"resources.json").read_text()))
    if command == "event":
        return observe(r,None,args[1],args[2])
    try:
        stats = sample()
    except (OSError,ValueError,KeyError):
        if command == "gate":
            print("control")
        return observe(r,None,"control")
    if command == "gate":
        reason = pressure(r,stats,int(args[1]))
        if not reason and args[2]=="external":
            rate, pause = bandwidth(r)
            if pause or rate and rate < (int(args[3])+1)*r["minRate"]*125000:
                reason = "bandwidth"
        print(reason or "ok")
        return observe(r,stats,"ram" if reason=="ram" else "",admitted=not reason)
    observe(r,stats)


if __name__ == "__main__":
    check(sys.argv[1],sys.argv[2:])
