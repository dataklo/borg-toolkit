"""Safety checks and the shared Borg 1.x retention policy for the root runner."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

import state
import targets


def policy_args(site):
    if site is None:
        return [f"--keep-{key}={os.getenv('KEEP_'+key.upper()) or fallback}"
                for key, fallback in (("within", "14d"), ("daily", "28"), ("weekly", "12"), ("monthly", "-1"))]
    if site.get("protect") or site.get("append"):
        return []
    return [f"--keep-{flag}={site[key]}" for key, flag in targets.RETENTION.items() if site[key]]


def scope():
    host = socket.gethostname().split(".")[0]
    targets.require(re.fullmatch(r"[a-zA-Z0-9_-]+", host), "Ungültiger Hostname")
    pair = "[0-9][0-9]"
    return f"full-{host}-{pair}{pair}-{pair}-{pair}T{pair}:{pair}:{pair}"


def preview(url, rules):
    result = dict(kept=0, removed=0, archives=[])
    flags = policy_args(rules)
    if not flags:
        return result
    args = ["borg", "prune", "--dry-run", "--log-json", "--list", "--glob-archives", scope(), *flags, url]
    with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          env=dict(os.environ, LC_ALL="C.UTF-8")) as proc:
        for line in proc.stderr:
            entry = json.loads(line)
            if entry.get("name") != "borg.output.list":
                continue
            message = entry["message"]
            if message.startswith("Keeping archive"):
                result["kept"] += 1
            elif message.startswith("Would prune:"):
                archive = message.split(":", 1)[1].split()[0]
                result["removed"] += 1
                if len(result["archives"]) < 100:
                    result["archives"].append(archive)
            else:
                raise ValueError("Unbekannte Borg-Ausgabe")
        if proc.wait():
            raise ValueError("Borg-Vorschau fehlgeschlagen")
    return result


def compare(site, stats, previous):
    if stats["nfiles"] < site["minFiles"]:
        return "empty"
    for key, metric, field, reason in (("maxDrop", "nfiles", "files", "drop"),
                                       ("maxSizeDrop", "original_size", "size", "shrink")):
        old = previous.get(field, 0)
        if site[key] and old > 0 and stats[metric] * 100 <= old * (100-site[key]):
            return reason
    return "ok"


def repo_id(url):
    info = json.loads(subprocess.check_output(["borg", "info", "--lock-wait", "2", "--json", url]))
    identity = info["repository"]["id"]
    targets.require(re.fullmatch("[0-9a-f]{64}", identity), "Ungültige Repository-ID")
    return identity


def matches(name, identity, prior):
    if prior.get("repoId") and prior["repoId"] != identity:
        return False
    # The offline export starts with the repository ID. Do not copy any key
    # material into the journal, even when the file is malformed.
    try:
        with (state.STATE / "keys" / (name+".key")).open("rb") as stream:
            return stream.readline(100).strip() == b"BORG_KEY " + identity.encode("ascii")
    except FileNotFoundError:
        return True


def main(action, name, directory, url=""):
    prior = state.read_status().get("lastGood", {}).get(name, {})
    if action == "check":
        identity = repo_id(directory)
        targets.require(matches(name, identity, prior), "Repository-ID stimmt nicht überein")
        print(identity)
        return
    if action == "preview":
        print(json.dumps(preview(directory, json.loads(url))))
        return
    work = Path(directory)
    if action == "reserve":
        identity = repo_id(url)
        if not matches(name, identity, prior):
            return print("mismatch")
        try:
            (work / ("id-"+identity)).mkdir()
        except FileExistsError:
            return print("duplicate")
        (work / (name+".identity")).write_text(identity)
        return print("ok")
    rules = json.loads((work / (name+".rules")).read_text())
    identity = (work / (name+".identity")).read_text()
    if action == "guard":
        details = json.loads((work / (name+".json")).read_bytes())
        if details["repository"]["id"] != identity:
            return print("mismatch")
        return print(compare(rules or targets.DEFAULT, details["archive"]["stats"], prior))
    if action == "prune":
        flags = policy_args(rules)
        targets.require(flags and identity == repo_id(url), "Ziel vor der Bereinigung prüfen")
        current = state.preferences().get("sites", {}).get(name)
        targets.require(rules == current, "Profil während des Backups geändert. Bereinigung gestoppt.")
        subprocess.run(["borg", "prune", "-v", "--list", "--glob-archives", scope(), *flags, url], check=True)
        return
    raise ValueError("Unbekannte Aktion")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Borg Toolkit: {error}")
