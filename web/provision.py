"""Root runner only. New connections require explicit delegation by the installer."""
import fcntl
import os
from pathlib import Path
import subprocess
import sys

import state
import targets

BIN = Path(__file__).resolve().parents[1] / "bin"


class Invalid(ValueError):
    """Fixed, non-sensitive feedback for an administrator."""


def check_path(address, roots, source):
    path = Path(address)
    if (str(path) != address or path.resolve() != path or
            any(p in (path, *path.parents) for p in (Path("/mnt/repo"), Path("/mnt/src")))):
        raise Invalid("Lokalen Pfad prüfen. Keine Verweise oder verwalteten Mountpunkte verwenden.")
    root = next((p for p in roots if p != Path("/") and p in path.parents), None)
    if root is None or not root.is_dir():
        raise Invalid("Lokalen Unterordner in einem freigegebenen Verzeichnis wählen.")
    # No other account may redirect a configured path by replacing its components.
    current = root
    for part in ("", *path.relative_to(root).parts):
        current /= part
        if current == path and (source or not path.exists()):
            break
        if not current.is_dir():
            raise Invalid("Der übergeordnete Ordner muss schon vorhanden sein.")
        info = current.stat()
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise Invalid("Der übergeordnete Ordner und das Ziel müssen gegen fremde Änderungen geschützt sein.")
    if source and not path.is_dir():
        raise Invalid("Der Quellordner existiert auf dem Server nicht.")
    if not source and path.exists() and any(path.iterdir()):
        raise Invalid("Für ein neues Repository einen leeren Zielordner wählen.")


def check(request):
    flag = state.CONFIG/"web-setup.enabled"
    if not flag.is_file() or flag.is_symlink() or flag.stat().st_uid or flag.stat().st_mode & 0o022:
        raise Invalid("Der Server erlaubt keine Webfreigaben.")
    name = request["name"]
    source = request["action"] == "sourceAdd"
    kind = request.get("kind")
    if request["action"] == "targetRemove":
        if not targets.inventory(state.CONFIG, [name]).get(name):
            raise Invalid("Standortkonfiguration nicht gefunden.")
        return
    if request["action"] == "sshKey":
        if kind != "ssh":
            raise Invalid("SSH-Verbindung prüfen.")
        return
    if kind == "local":
        roots = [Path(p) for p in flag.read_text().splitlines() if p.startswith("/")]
        check_path(request["address"], roots, source)
    entry = targets.inventory(state.CONFIG, [name]).get(name)
    if (state.CONFIG/"sources.d"/(name+".conf")).exists() or (source and entry):
        raise Invalid("Kennung bereits vergeben.")
    if not source:
        site = state.preferences().get("sites", {}).get(name)
        if (not site or targets.binding(site) != targets.binding(request)
                or entry and (not entry["pending"] or entry["binding"] != targets.binding(request))):
            raise Invalid("Standort geändert oder bereits eingerichtet. Bitte neu laden.")
    if kind == "smb":
        existing = (state.CONFIG/"creds"/(name+".cred")).exists()
        if existing and (not entry or "smb" in request):
            raise Invalid("SMB-Zugangsdaten bereits belegt. Andere Kennung wählen oder beim erneuten Versuch leer lassen.")
        if not existing and "smb" not in request:
            raise Invalid("SMB-Zugangsdaten erforderlich.")
    if kind == "ssh" and request["action"] == "targetAdd" and not ssh_key(name).is_file():
        raise Invalid("Bitte zuerst den öffentlichen SSH-Schlüssel abrufen und beim Anbieter hinterlegen.")


def ssh_key(name):
    return state.CONFIG/"ssh-keys"/(name+"_ed25519")


def invoke(args, data="", **options):
    subprocess.run(args, input=data, text=True, check=True, stdout=sys.stderr, **options)


def credentials(request):
    if "smb" in request:
        auth = request["smb"]
        invoke([BIN/"smb-credentials.sh", request["name"]],
               "\n".join([auth["user"], auth["domain"], auth["password"], ""]))


def run(request):
    action, name = request["action"], request["name"]
    if action == "targetRemove":
        invoke([BIN/"repoctl.sh", "remove", name])
        settings = state.preferences()
        settings.setdefault("sites", {}).pop(name, None)
        directory = state.PREFS.parent.stat()
        state.atomic(state.PREFS, state.validate(settings), owner=(directory.st_uid, directory.st_gid))
        invoke([BIN/"web-job.sh", "sync", "", "", ""])
        return {}
    kind = request["kind"]
    if action == "sshKey":
        key = ssh_key(name)
        key.parent.mkdir(mode=0o700, exist_ok=True)
        if not key.exists():
            invoke(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key, "-C", "borg-toolkit:"+name])
        public = key.with_name(key.name+".pub").read_text().strip()
        if not public.startswith("ssh-ed25519 ") or "\n" in public:
            raise Invalid("Öffentlichen Schlüssel prüfen.")
        return {"publicKey": public}
    if action == "sourceAdd":
        with (state.STATE/"backup.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            verb = {"local":"add-local", "smb":"add", "nfs":"add-nfs"}[kind]
            args = [BIN/"sourcectl.sh", verb, name, request["address"]]
            if kind != "local":
                options = ("vers=3.0,iocharset=utf8," if kind == "smb" else "")+"ro,nosuid,nodev,noexec"
                args.extend(["/mnt/src/"+name, options])
            credentials(request)
            invoke(args)
            invoke([BIN/"web-job.sh", "sync", "", "", ""])
    else:
        credentials(request)
        invoke([BIN/"activate.sh", name], name+"\n", env=dict(os.environ, WEB_EXPECT_BINDING=targets.binding(request)))
    return {}
