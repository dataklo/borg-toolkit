"""Root runner only. New connections require explicit delegation by the installer."""
import tempfile
import os
from pathlib import Path
import subprocess
import sys

import state
import targets
import rsyncnet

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
    if kind == "ssh" and request["action"] == "targetAdd" and "rsync" not in request and not ssh_key(name).is_file():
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
    report = {}
    if action == "sshKey" or "rsync" in request:
        key = ssh_key(name)
        key.parent.mkdir(mode=0o700, exist_ok=True)
        if not key.exists() and not request.get("rsync", {}).get("inspect"):
            invoke(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key, "-C", "borg-toolkit:"+name])
        if "rsync" in request:
            try:
                report["sshKeys"] = rsyncnet.enroll(request["address"], key, request.pop("rsync"))
                if report["sshKeys"]["inspect"]:
                    return report
            except rsyncnet.EnrollmentError as error:
                raise Invalid(str(error)) from None
        else:
            public = key.with_name(key.name+".pub").read_text().strip()
            if not public.startswith("ssh-ed25519 ") or "\n" in public:
                raise Invalid("Öffentlichen Schlüssel prüfen.")
            return {"publicKey": public}
    if action == "sourceAdd":
        # Publish only a complete configuration after a successful mount and read.
        with tempfile.TemporaryDirectory(dir=state.CONFIG) as stage:
            env = dict(os.environ, CONFIG_DIR=stage)
            verb = {"local":"add-local", "smb":"add", "nfs":"add-nfs"}[kind]
            args = [BIN/"sourcectl.sh", verb, name, request["address"]]
            if kind != "local":
                options = ("vers=3.0,iocharset=utf8," if kind == "smb" else "")+"ro,nosuid,nodev,noexec"
                args.extend(["/mnt/src/"+name, options])
            cred = state.CONFIG/"creds"/(name+".cred")
            if kind == "smb":
                args.append(cred)
            credentials(request)
            try:
                invoke(args, env=env)
                result = subprocess.run(["timeout", "-k", "5", "90", BIN/"probe.sh", "source", name], env=env)
                if result.returncode == 3:
                    raise Invalid("Quelle leer. Keine reguläre Datei gefunden.")
                if result.returncode:
                    raise Invalid("Quelle nicht lesbar. Freigabe, Mount und Zugriffsrechte prüfen.")
                folder = state.CONFIG/"sources.d"
                folder.mkdir(exist_ok=True)
                os.link(Path(stage)/"sources.d"/(name+".conf"), folder/(name+".conf"))
            except Exception:
                if kind == "smb":
                    cred.unlink(missing_ok=True)
                raise
            invoke([BIN/"web-job.sh", "sync", "", "", ""])
    else:
        credentials(request)
        invoke([BIN/"activate.sh", name], name+"\n", env=dict(os.environ, WEB_EXPECT_BINDING=targets.binding(request)))
    return report
