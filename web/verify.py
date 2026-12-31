"""Restore a uniformly sampled, bounded regular file to private scratch space."""
import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile

import jobs
import state


class NoSample(ValueError):
    pass


def records(*args):
    with subprocess.Popen(["borg", "list", "--json-lines", *args], stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            yield json.loads(line)
        if proc.wait():
            raise ValueError("Dateiliste unvollständig.")


def choose(archive, limit):
    choice = None
    count = 0
    for item in records("--", archive):
        if not item.get("healthy", True):
            raise ValueError("Borg meldet beschädigte Daten.")
        if (item["type"] != "-" or item.get("source") or not 0 < item["size"] <= limit
                or not jobs.safe_path(item["path"])):
            continue
        count += 1
        if not secrets.randbelow(count):
            choice = item
    if choice is None:
        raise NoSample("Keine geeignete Datei. Größenlimit und Archiv prüfen.")
    return choice


def verify(url, mode, max_mib, expected=None):
    # A rejected backup, foreign archive or checkpoint must not replace the
    # last successful backup in the test. Match both name and immutable ID.
    expected = expected or {}
    filters = ["--glob-archives", expected["archive"]] if expected else ["--last", "1"]
    listing = json.loads(subprocess.check_output(["borg", "list", "--json", *filters, "--", url]))
    archives = listing["archives"]
    if len(archives) != 1 or ".checkpoint" in archives[0]["name"]:
        raise ValueError("Kein passendes abgeschlossenes Archiv verfügbar.")
    if expected and (archives[0]["name"] != expected["archive"]
                     or expected.get("archiveId") and archives[0]["id"] != expected["archiveId"]
                     or expected.get("repoId") and listing["repository"]["id"] != expected["repoId"]):
        raise ValueError("Repository oder Archiv hat sich geändert.")
    archive = url + "::" + archives[0]["name"]
    if mode == "full":
        subprocess.run(["borg", "extract", "--dry-run", "--", archive], check=True)
    item = choose(archive, max_mib * 1024**2)
    pattern = "pp:" + item["path"]
    reference, = records("--format", "{path}{size}{sha256}", "--", archive, pattern)
    if reference["path"] != item["path"] or reference["type"] != "-":
        raise ValueError("Dateiauswahl hat sich geändert.")
    # No archive-controlled paths or metadata are written to the host.
    with tempfile.TemporaryFile(dir=state.STATE) as restored:
        subprocess.run(["borg", "extract", "--stdout", "--", archive, pattern],
                       stdout=restored, check=True)
        restored.flush()
        os.fsync(restored.fileno())
        restored.seek(0)
        digest = hashlib.sha256()
        for block in iter(lambda: restored.read(1024**2), b""):
            digest.update(block)
        if restored.tell() != item["size"] or digest.hexdigest() != reference["sha256"]:
            raise ValueError("Prüfsumme oder Dateigröße stimmt nicht überein.")
    return item["size"]


if __name__ == "__main__":
    try:
        expected = state.read_status().get("lastGood", {}).get(sys.argv[4])
        print(verify(sys.argv[1], sys.argv[2], int(sys.argv[3]), expected))
    except NoSample as error:
        print(error, file=sys.stderr)
        sys.exit(4)
