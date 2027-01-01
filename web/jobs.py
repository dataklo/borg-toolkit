"""Restricted messages shared by the dashboard and the local job runner."""
import json
import re
import targets
import rsyncnet
import mail_alerts

SOCKET = "/run/borg-toolkit-runner.sock"
ACTIONS = {"backup", "archives", "browse", "search", "restore", "dryrun", "capacity", "doctor",
           "external", "integrity", "verify", "smoke", "updates", "monitor", "safetest", "enable", "disable"}
PROVISION = ("sourceAdd", "targetAdd", "targetRemove", "sshKey")
ARCHIVE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:.+-]{0,240}")


def safe_path(path):
    return (len(path) <= 4096 and path.isprintable()
            and all(part not in ("", ".", "..") for part in path.split("/"))
            and "\ufffd" not in path)


def setup_job(request):
    action = request["action"]
    source = action == "sourceAdd"
    if action == "targetRemove":
        if set(request) != {"action", "name"} or not targets.valid_name(request.get("name")):
            raise ValueError("Standortkennung prüfen.")
        return action, request["name"], "", ""
    if action == "sshKey" and set(request) in ({"action", "name", "kind"},
                                                {"action", "name", "kind", "address", "append"}):
        if not targets.valid_name(request.get("name")) or request.get("kind") != "ssh":
            raise ValueError("Kennung und SSH-Verbindung prüfen.")
        if "address" in request:
            targets.validate({request["name"]: dict(targets.DEFAULT, kind="ssh",
                            address=request["address"], append=request["append"])})
        return action, request["name"], "", ""
    fields = {"action", "name", "kind", "address"}
    if not source:
        fields.add("append")
    name, kind = request.get("name"), request.get("kind")
    if kind == "smb" and "smb" in request:
        fields.add("smb")
        credentials = request["smb"]
        if (type(credentials) is not dict or set(credentials) != {"user", "domain", "password"}
                or not all(isinstance(v, str) and v.isprintable() and len(v) <= 256
                           for v in credentials.values())
                or not credentials["user"].strip() or not credentials["password"]):
            raise ValueError("SMB-Zugangsdaten prüfen.")
    if action == "targetAdd" and kind == "ssh" and "rsync" in request:
        fields.add("rsync")
        auth = request["rsync"]
        if (type(auth) is not dict or set(auth) != {"password", "fingerprint", "inspect"} or type(auth["inspect"]) is not bool
                or not isinstance(auth["password"], str) or not 1 <= len(auth["password"]) <= 512
                or not auth["password"].isprintable() or not isinstance(auth["fingerprint"], str)
                or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", auth["fingerprint"])):
            raise ValueError("rsync.net-Passwort und SHA256-Fingerabdruck prüfen.")
    if (set(request) != fields or not targets.valid_name(name)
            or kind not in ("local", "nfs", "smb", "ssh") or (source and kind == "ssh")
            or (action == "sshKey" and kind != "ssh")):
        raise ValueError("Kennung und Verbindungstyp prüfen.")
    targets.validate({name: dict(targets.DEFAULT, kind=kind, address=request["address"],
                                 append=request.get("append", False))})
    if "rsync" in request:
        rsyncnet.endpoint(request["address"])
    return action, name, "", ""


def validate(request):
    if type(request) is dict and request.get("action") in ("mailSave", "mailTest"):
        fields = {"action", "previous"}
        if request["action"] == "mailSave":
            fields.add("config")
            mail_alerts.validate(request.get("config"))
        if set(request) != fields or not isinstance(request["previous"], str):
            raise ValueError("E-Mail-Einstellungen prüfen.")
        return request["action"], "", "", ""
    if type(request) is dict and request.get("action") == "installToolkit":
        if (set(request) != {"action", "revision", "base", "confirm"} or request["confirm"] is not True
                or not all(isinstance(request[k], str) and re.fullmatch("[0-9a-f]{40}", request[k])
                           for k in ("revision", "base")) or request["base"] == request["revision"]):
            raise ValueError("Versionsauswahl prüfen und bestätigen.")
        return "installToolkit", "", request["revision"], request["base"]
    if type(request) is dict and request.get("action") in PROVISION:
        return setup_job(request)
    if type(request) is dict and request.get("action") == "packages":
        if set(request) != {"action"}:
            raise ValueError("Keine Paketparameter erlaubt.")
        return "packages", "", "", ""
    if type(request) is dict and request.get("action") == "applyPackages":
        if (set(request) != {"action", "scope", "plan", "confirm"} or request["confirm"] is not True
                or request["scope"] not in ("tools", "system") or type(request["plan"]) is not str
                or not re.fullmatch("[0-9a-f]{32}", request["plan"])):
            raise ValueError("Paketvorschau prüfen und Installation bestätigen.")
        return "applyPackages", "", request["scope"], request["plan"]
    if type(request) is dict and request.get("action") == "preview":
        rules = request.get("rules")
        if (set(request) != {"action", "name", "rules"} or not targets.valid_name(request.get("name"))
                or type(rules) is not dict or rules.keys() != targets.RETENTION.keys()
                or not all(type(v) is int and 0 <= v <= 9999 for v in rules.values())):
            raise ValueError("Aufbewahrungsregeln prüfen.")
        return "preview", request["name"], json.dumps(rules), ""
    if (type(request) is not dict or set(request) - {"action", "name", "archive", "path"}
            or any(type(v) is not str for v in request.values())):
        raise ValueError("Ungültiger Auftrag.")
    action = request.get("action")
    name = request.get("name", "")
    archive = request.get("archive", "")
    path = request.get("path", "")
    if action not in ACTIONS:
        raise ValueError("Unbekannter Auftrag.")
    if action in ("archives", "browse", "search", "restore", "dryrun", "safetest", "external", "integrity") or action == "backup" and name:
        if not targets.valid_name(name):
            raise ValueError("Ziel prüfen.")
    elif name:
        raise ValueError("Ziel nicht erlaubt.")
    if action == "external" and (path or ".checkpoint" in archive):
        raise ValueError("Vollständiges Archiv wählen.")
    if action in ("browse", "search", "restore", "dryrun", "external"):
        if not ARCHIVE.fullmatch(archive) or "::" in archive or (path and not safe_path(path)):
            raise ValueError("Archiv oder Pfad prüfen.")
        if action == "search" and not 1 <= len(path.strip()) <= 160:
            raise ValueError("Suchbegriff prüfen.")
    elif archive or path:
        raise ValueError("Kein Archiv erwartet.")
    return action, name, archive, path
