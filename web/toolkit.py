"""Install a specific main revision, keeping the previous tree for offline rollback."""
import ctypes
import http.client
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import time

import state
import supervise as versions

ROOT = versions.ROOT


def identity(path):
    if (path/".git").exists():
        if not (path/".git").is_dir() or versions.git("status", "--porcelain", directory=path):
            raise ValueError("Lokale Git-Änderungen zuerst sichern.")
        revision = versions.git("rev-parse", "HEAD", directory=path)
    else:
        revision = (path/"REVISION").read_text().strip()
    if not versions.HEX.fullmatch(revision):
        raise ValueError("Ungültige Basisrevision.")
    return revision


def exchange(a, b):
    # Both directories are on /opt. No gap where timers could see a missing tree.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(a), -100, os.fsencode(b), 2):
        raise OSError(ctypes.get_errno(), "Verzeichniswechsel fehlgeschlagen")


def activate(pending):
    subprocess.run(["./bin/install-units.sh"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["systemctl", "is-active", "--quiet", "borg-toolkit-runner.socket"], check=True)
    check_access(pending)


def check_access(expected=None):
    # Probe loopback without credentials, including self-signed deployments.
    for _ in range(20):
        conn = http.client.HTTPSConnection("127.0.0.1", 8787, timeout=2,
                                           context=ssl._create_unverified_context())
        try:
            conn.request("GET", "/api/access")
            response = conn.getresponse()
            if response.status == 200:
                data = json.load(response)
                if (isinstance(data, dict) and type(data.get("setup")) is bool
                        and data.get("authenticated") is False):
                    if expected is not None and data["setup"] is not expected:
                        raise RuntimeError("Einrichtungsstatus hat sich beim Update geändert.")
                    return data["setup"]
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            conn.close()
        time.sleep(0.5)
    raise RuntimeError("HTTPS-Startprüfung fehlgeschlagen")


def prepare(path, revision, base):
    preview = state.read_status().get("update", {})
    if (preview.get("base") != base or not 0 <= time.time()-preview.get("time", 0) <= 3600
            or revision not in [row["revision"] for row in preview.get("choices", [])]):
        raise ValueError("Versionsliste aktualisieren.")
    checkout = (ROOT/".git").exists()
    ssh = os.getenv("TOOLKIT_GIT_SSH") == "1"
    if checkout:
        ssh |= versions.git("remote", "get-url", "origin").removesuffix(".git") == versions.SSH_UPSTREAM.removesuffix(".git")
    upstream = versions.SSH_UPSTREAM if ssh else versions.UPSTREAM
    versions.git("clone", "--quiet", "--no-checkout", "--no-tags", "--single-branch",
                 "--branch", "main", upstream, str(path), directory=path.parent)
    head = versions.git("rev-parse", "origin/main", directory=path)
    if head != preview.get("head") or revision not in [r["revision"] for r in versions.choices(path, head)]:
        raise ValueError("Git-Stand geändert. Erneut prüfen.")
    if not versions.is_ancestor(path, base, head):
        raise ValueError("Abweichende lokale Historie.")
    versions.git("checkout", "-q", "-B", "main", revision, directory=path)
    # Newly cloned trees can inherit default directory ACLs from /opt.
    for file in [path, *path.rglob("*")]:
        if not file.is_symlink() and file.stat().st_mode & 0o022:
            file.chmod(file.stat().st_mode & ~0o022)
    if not checkout:
        shutil.rmtree(path/".git")
        (path/"REVISION").write_text(revision+"\n")
        (path/"REVISION").chmod(0o644)


def install(revision, base):
    if not all(versions.HEX.fullmatch(r) for r in (revision, base)) or revision == base or identity(ROOT) != base:
        raise ValueError("Installierter Stand geändert.")
    store = ROOT.parent/".borg-toolkit-versions"
    store.mkdir(mode=0o700, exist_ok=True)
    if store.is_symlink() or store.stat().st_uid != os.geteuid() or store.stat().st_mode & 0o077:
        raise ValueError("Unsicheres Versionsverzeichnis.")
    cache = store/revision
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        previous = state.read_status().get("previousToolkit", {})
        if cache.exists() and (previous.get("revision") != revision or previous.get("current") != base):
            # Revalidate cached versions that are not the last known installation.
            prepare(Path(tmp)/"verify", revision, base)
        if not cache.exists():
            staged = Path(tmp)/"candidate"
            prepare(staged, revision, base)
            staged.rename(cache)
        if cache.is_symlink() or identity(cache) != revision or not (cache/"web/toolkit.py").is_file() or not (cache/"web/UPDATE_V1").is_file():
            raise ValueError("Ungültige Zielversion.")
        for path in (ROOT, cache):
            for file in [path, *path.rglob("*")]:
                info = file.lstat()
                if file.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o022:
                    raise PermissionError(f"Unsichere Dateirechte im Toolkit {file} uid={info.st_uid} mode={info.st_mode:o}")
        previous = dict(current=revision, revision=base, version=(ROOT/"web/VERSION").read_text().strip())
        if (store/base).exists():
            raise ValueError("Sicherungspfad bereits belegt.")
        pending = check_access()
        exchange(ROOT, cache)
        try:
            activate(pending)
        except Exception:
            exchange(ROOT, cache)
            activate(pending)
            raise
        cache.rename(store/base)
        with state.transaction() as data:
            data.pop("update", None)
            data["previousToolkit"] = previous


if __name__ == "__main__":
    if ROOT != Path("/opt/borg-toolkit") or os.geteuid():
        sys.exit("Nur durch den lokalen Auftragsdienst.")
    os.umask(0o022)
    install(*sys.argv[1:])
