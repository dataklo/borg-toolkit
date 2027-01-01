"""Target profiles are data, never shell commands or arbitrary Borg options."""
import calendar
import os
from urllib.parse import urlsplit
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import time

CHUNKS = {
    "standard": "buzhash,19,23,21,4095",
    "fine": "buzhash,17,21,19,4095",
    "extra": "buzhash,15,19,17,4095",
}
DEFAULT = dict(kind="native", address="", location="", offsite=False, append=False,
               enabled=True, cadence="daily", day=1, at="02:30", compression="",
               chunks="standard", keep=0, upload=0, io="", network="internet", sources=[], capacity=0, retries=3, delay=5,
               overlap="queue", checkpoint=5, monitor=True, protect=False,
               externalDays=0, integrityDays=0, restoreTest="off", testDays=7, sampleMiB=64, days=[], excludes=[],
               minFiles=1, maxDrop=50, maxSizeDrop=0, keepDaily=0, keepWeekly=0,
               keepMonthly=0, keepYearly=0)
RETENTION = {"keep": "last", "keepDaily": "daily", "keepWeekly": "weekly",
             "keepMonthly": "monthly", "keepYearly": "yearly"}
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}")
COMPRESSION = re.compile(r"lz4|none|(?:auto,)?zstd,([1-9]|1[0-9]|2[0-2])")
HOST = r"[A-Za-z0-9][A-Za-z0-9.-]*"
PATH = r"/[a-zA-Z0-9_./~-]+"
ADDRESSES = {
    "native": "",
    "local": PATH,
    "ssh": rf"ssh://[A-Za-z0-9_][A-Za-z0-9_.-]*@{HOST}(?::[1-9][0-9]{{0,4}})?{PATH}",
    "nfs": rf"{HOST}:{PATH}",
    "smb": rf"//{HOST}/[\w.-][\w .$-]*",
    "s3": r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*:[a-zA-Z0-9_./-]+",
}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def rsync_endpoint(address):
    url = urlsplit(address)
    if not url.hostname or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+rsync\.net", url.hostname):
        raise ValueError("rsync.net-Host prüfen.")
    return url.hostname, url.port or 22, url.username


def valid_name(value):
    return isinstance(value, str) and NAME.fullmatch(value) and value != "__proto__"


def validate(sites):
    require(type(sites) is dict and len(sites) <= 128, "Bis zu 128 Standorte möglich.")
    addresses = set()
    for name, site in sites.items():
        require(valid_name(name), "Ungültiger Standortname.")
        if type(site) is dict:
            for field in ("io", "network", "capacity", "retries", "delay", "overlap", "checkpoint", "monitor",
                          "protect", "restoreTest", "testDays", "sampleMiB", "days", "excludes",
                          "minFiles", "maxDrop", "maxSizeDrop", "keepDaily", "keepWeekly",
                          "keepMonthly", "keepYearly", "externalDays", "integrityDays"):
                site.setdefault(field, DEFAULT[field])
        require(type(site) is dict and site.keys() == DEFAULT.keys(),
                f"{name} · Unvollständige oder unbekannte Felder.")
        for key, default in DEFAULT.items():
            require(type(site[key]) is type(default), f"{name} · Ungültiges Feld {key}.")
        kind, addr = site["kind"], site["address"]
        require(kind in ADDRESSES and len(addr) <= 512 and re.fullmatch(ADDRESSES[kind], addr)
                and ".." not in addr.split("/") and addr not in ("/", "/.", "/./") and addr == addr.strip()
                and (kind != "smb" or addr.rsplit("/", 1)[-1] != "."),
                f"{name} · Zieladresse prüfen. Keine Passwörter in der Adresse.")
        if addr:
            if kind == "ssh":
                server = addr.split("/", 3)[2]
                require(":" not in server or int(server.rsplit(":", 1)[1]) <= 65535,
                        f"{name} · SSH-Port muss zwischen 1 und 65535 liegen.")
            dest = (kind, addr.rstrip("/"))
            require(dest not in addresses, f"{name} · Adresse bereits verwendet.")
            addresses.add(dest)
        require(re.fullmatch(r"[\w .()/+-]{0,64}", site["location"]), f"{name} · Ortsangabe prüfen.")
        require(site["cadence"] in ("hourly", "daily", "weekly", "weekdays", "monthly", "manual")
                and re.fullmatch(r"(?:[01][0-9]|2[0-3]):(?:00|15|30|45)", site["at"])
                and 1 <= site["day"] <= (7 if site["cadence"] == "weekly" else 31),
                f"{name} · Zeitplan prüfen.")
        require(site["chunks"] in CHUNKS and (not site["compression"] or COMPRESSION.fullmatch(site["compression"])),
                f"{name} · Kompression oder Blockgröße prüfen.")
        days = site["days"]
        require(all(type(day) is int and 1 <= day <= 7 for day in days) and len(set(days)) == len(days)
                and (site["cadence"] != "weekdays" or days), f"{name} · Wochentage prüfen.")
        require(all(0 <= site[key] <= 9999 for key in RETENTION)
                and not ((site["append"] or site["protect"]) and any(site[key] for key in RETENTION)),
                f"{name} · Aufbewahrung und Löschschutz prüfen.")
        require(0 <= site["minFiles"] <= 10**9 and 0 <= site["maxDrop"] <= 100
                and 0 <= site["maxSizeDrop"] <= 100, f"{name} · Sicherheitsgrenzen prüfen.")
        patterns = site["excludes"]
        require(len(patterns) <= 64 and all(
            isinstance(p, str) and re.fullmatch(r"[\w .+*?@()/-]{1,160}", p)
            and p == p.strip(" /") and ".." not in p.split("/") and p not in (".", "*", "**")
            for p in patterns), f"{name} · Ausschlüsse prüfen. Ein Muster je Zeile, maximal 64.")
        require(site["io"] in ("","system","normal","low","idle"), f"{name} · Ungültige I/O-Priorität.")
        require(site["network"] in ("internet","vpn","local"), f"{name} · Ungültige Netzklasse.")
        require(0 <= site["upload"] <= 10000000 and (not site["upload"] or kind in ("ssh", "native")),
                f"{name} · Upload-Limit nur für SSH.")
        require(0 <= site["capacity"] <= 10000000, f"{name} · Kapazität in GB prüfen.")
        require(0 <= site["retries"] <= 8 and 1 <= site["delay"] <= 1440,
                f"{name} · Wiederholungen und Wartezeit prüfen.")
        require(site["overlap"] in ("queue", "skip") and 1 <= site["checkpoint"] <= 60,
                f"{name} · Überschneidungen und Checkpoints prüfen.")
        require(all(0 <= site[k] <= 365 for k in ("externalDays", "integrityDays")), "Prüfintervall prüfen.")
        require(site["restoreTest"] in ("off", "sample", "full") and 0 <= site["testDays"] <= 90
                and 1 <= site["sampleMiB"] <= 2048, f"{name} · Restore-Test prüfen.")
        sources = site["sources"]
        require(len(sources) <= 128 and all(valid_name(s) for s in sources) and len(set(sources)) == len(sources),
                f"{name} · Quellenauswahl prüfen.")
    return sites


def binding(site):
    if site["kind"] == "native":
        return ""
    fields = [site[k] for k in ("kind", "address", "append")]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def inventory(config, names):
    """Expose no credentials or paths from CLI configuration files."""
    result = {}
    for name in names:
        cfg = config / "repos.d" / (name + ".conf")
        if not cfg.is_file():
            continue
        text = cfg.read_text()
        match = re.search(r"^WEB_BINDING=([0-9a-f]{64})$", text, re.M)
        result[name] = dict(binding=match[1] if match else "", since=int(cfg.stat().st_mtime),
                            protected=bool(re.search(r"""^WRITE_ONLY=["']?1["']?\s*$""", text, re.M)),
                            pending=bool(match and not re.search(r"^WEB_READY=1$", text, re.M)))
    return result


def slots(site, now):
    """Most recent and next wall-clock slots in the server's local timezone."""
    if site["cadence"] == "manual" or not site["enabled"]:
        return None, None
    hour, minute = map(int, site["at"].split(":"))
    if site["cadence"] == "hourly":
        current = datetime.fromtimestamp(now)
        latest = int(now) - current.second - ((current.minute-minute) % 60) * 60
        return latest, latest+3600
    base = datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0)
    day = site["day"]
    if site["cadence"] == "weekdays":
        choices = [base+timedelta(days=i) for i in range(-7, 8)]
        times = [int(x.timestamp()) for x in choices if x.isoweekday() in site["days"]]
        return max(t for t in times if t <= now), min(t for t in times if t > now)

    def candidate(offset):
        if site["cadence"] == "monthly":
            year, month = divmod(base.year * 12 + base.month - 1 + offset, 12)
            result = base.replace(year=year, month=month+1, day=min(day, calendar.monthrange(year, month+1)[1]))
        elif site["cadence"] == "weekly":
            result = base + timedelta(days=day - base.isoweekday(), weeks=offset)
        else:
            result = base + timedelta(days=offset)
        return int(result.timestamp())

    index = 0 if candidate(0) <= now else -1
    return candidate(index), candidate(index+1)


def status(data, sites, hours, now):
    result = {}
    inventory_data = data.get("inventory", {})
    for name in sorted(set(data.get("repos", [])) | sites.keys()):
        site = sites.get(name, DEFAULT)
        item = inventory_data.get(name)
        ready = bool(item and not item["pending"] and binding(site) == item["binding"])
        last = data.get("lastByRepo", {}).get(name, 0)
        failed = data.get("failedByRepo", {}).get(name, 0)
        latest, following = slots(site, now)
        overlap = data.get("overlaps", {}).get(name, {})
        crossed = bool(latest and overlap.get("slot") == latest)
        queued = crossed and overlap.get("action") == "queue"
        skipped = crossed and overlap.get("action") == "skip"
        due = bool(ready and latest and latest >= item["since"] and (last < latest or queued) and not skipped)
        count = data.get("attempts", {}).get(name, 0) if failed and failed >= (latest or 0) else 0
        retry = 0
        exhausted = False
        if ready and site["enabled"] and count:
            exhausted = count > site["retries"]
            if not exhausted:
                retry = failed + site["delay"] * 60
        # A 26 h daily threshold gives each calendar slot an additional 2 h.
        grace = max(0, hours - 24) * 3600
        late = bool(due and now - latest >= grace)
        if ready and site["enabled"] and site["cadence"] == "hourly":
            late = bool(due and (now-latest >= min(grace, 900) or (last and now-last >= 7200)))
        if ready and last and site["enabled"] and site["cadence"] == "daily":
            late = now - last > hours * 3600
        result[name] = dict(ready=ready, last=last, next=following if ready else None,
                            due=due, late=late, retry=retry, attempts=count, exhausted=exhausted,
                            queued=queued, skipped=skipped)
    return result


def plan(data, prefs, work, mode, requested, compression, hours):
    """Freeze a single configuration snapshot for all parallel workers."""
    override = os.getenv("TOOLKIT_COMPRESSION","")
    require(COMPRESSION.fullmatch(override or compression), "Ungültige Kompression")
    now = int(time.time())
    sites = prefs.get("sites", {})
    info = status(data, sites, hours, now)
    names = []
    for name in data["repos"]:
        if requested and name != requested:
            continue
        require(valid_name(name), "Ungültiger Repo-Name.")
        site, summary = sites.get(name, DEFAULT), info[name]
        if not summary["ready"]:
            if not requested:
                if site["enabled"] and not data["inventory"].get(name, {}).get("pending"):
                    with (work / "blocked").open("a") as out:
                        print(name, file=out)
                continue
            raise ValueError(f"{name} · Zuordnung zum Ziel fehlt oder wurde verändert. Konfiguration prüfen.")
        if not site["enabled"] and not requested:
            continue
        retrying = mode == "scheduled" and bool(summary["retry"])
        if mode == "scheduled" and (summary["exhausted"] or summary["retry"] > now
                                    or not (summary["due"] or retrying)):
            continue
        names.append(name)
        (work / (name+".rules")).write_text(json.dumps(sites.get(name)))
        (work / (name+".excludes")).write_text("".join(p+"\n" for p in site["excludes"]))
        fields = dict(compression=override or site["compression"] or compression, chunks=site["chunks"],
                      params=CHUNKS[site["chunks"]], upload=site["upload"], network=site["network"], io=site["io"],
                      keep=0 if retrying else int(any(site[k] for k in RETENTION)) if name in sites else "server",
                      minFiles=site["minFiles"],
                      attempt=summary["attempts"]+1 if retrying else 1,
                      checkpoint=site["checkpoint"]*60, append=int(site["append"] or site["protect"]), sources=" ".join(site["sources"]))
        require(all("\n" not in str(v) for v in fields.values()), "Ungültiges Profil.")
        (work / (name+".policy")).write_text("".join(f"{k}={v}\n" for k,v in fields.items()))
    require(not requested or names, "Unbekanntes oder noch nicht freigeschaltetes Ziel.")
    (work / "selected").write_text("".join(n+"\n" for n in names))
