"""Read back every regular file of one Borg archive on a pinned network mount."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile

import jobs
import state

MOUNT = "/mnt/borg-restore-test"
BLOCK = 1024**2


def volume():
    expected = os.getenv("RESTORE_TEST_SOURCE")
    if not expected:
        raise ValueError("RESTORE_TEST_SOURCE fehlt")
    fd = os.open(MOUNT, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Check the open descriptor, then use only descriptor-relative operations.
        identifier = next(line.split()[1] for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
                          if line.startswith("mnt_id:"))
        entry = next(line for line in Path("/proc/self/mountinfo").read_text().splitlines()
                     if line.split()[0] == identifier)
        fs, source, *_ = entry.split(" - ", 1)[1].split()
        if (entry.split()[4] != MOUNT or fs not in ("cifs", "smb3", "nfs", "nfs4")
                or source.replace(r"\040", " ") != expected):
            raise ValueError("Falscher Restore-Mount")
        return fd
    except BaseException:
        os.close(fd)
        raise


def capacity(fd, size):
    stats = os.fstatvfs(fd)
    if stats.f_frsize * (stats.f_bavail - stats.f_blocks * .15) < size:
        raise ValueError("Zu wenig Speicher für 15 % Reserve")


def digest(stream, dest=None):
    sha = hashlib.sha256()
    for block in iter(lambda: stream.read(BLOCK), b""):
        sha.update(block)
        if dest is not None:
            dest.write(block)
    return sha.digest()


def restore(fd, stream):
    # Never materialize archive-controlled paths, links or device nodes as root.
    total = count = 0
    prefix = ".borg-probe-" + secrets.token_hex(16)
    try:
        with tarfile.open(fileobj=stream, mode="r|", bufsize=BLOCK) as archive:
            for member in archive:
                archive.members.clear()
                if not member.isfile():
                    continue
                total += member.size
                # Count only files we created.
                name = f"{prefix}-{count+1}"
                out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                count += 1
                with os.fdopen(out, "wb") as target, archive.extractfile(member) as source:
                    expected = digest(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb") as check:
                    if digest(check) != expected:
                        raise ValueError("Prüfsumme abweichend")
        while stream.read(BLOCK):
            pass
        if not count:
            raise ValueError("Keine regulären Dateien")
        return dict(size=total, files=count)
    finally:
        for index in range(1, count+1):
            os.unlink(f"{prefix}-{index}", dir_fd=fd)


def choose(records, requested, history):
    options = [a for a in records if jobs.ARCHIVE.fullmatch(a["name"]) and "::" not in a["name"]
               and ".checkpoint" not in a["name"]]
    if requested:
        options = [a for a in options if a["name"] == requested]
    if not options:
        raise ValueError("Kein passendes Archiv")
    tested = {r["archiveId"]: r["time"] for r in history if r["status"] == "ok"}
    return min(options, key=lambda a: tested.get(a["id"], 0))


def main(url, name, requested):
    fd = volume()
    try:
        listing = json.loads(subprocess.check_output(["borg", "list", "--json", "--", url]))
        history = state.read_status().get("external", {}).get(name, [])
        chosen = choose(listing["archives"], requested, history)
        spec = url + "::" + chosen["name"]
        def info():
            record, = json.loads(subprocess.check_output(["borg", "info", "--json", "--", spec]))["archives"]
            if record["id"] != chosen["id"]:
                raise ValueError("Archiv geändert")
            return record
        capacity(fd, info()["stats"]["original_size"])
        with subprocess.Popen(["borg", "export-tar", "--", spec, "-"], stdout=subprocess.PIPE) as proc:
            try:
                result = restore(fd, proc.stdout)
            finally:
                proc.stdout.close()
            if proc.wait():
                raise ValueError("Borg-Export unvollständig")
        info()
        print(json.dumps(dict(result, archive=chosen["name"], archiveId=chosen["id"])))
    finally:
        os.close(fd)


if __name__ == "__main__":
    main(*sys.argv[1:])
