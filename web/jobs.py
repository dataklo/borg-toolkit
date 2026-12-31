"""Restricted messages shared by the dashboard and the local job runner."""
import json
import re
import targets

SOCKET = "/run/borg-toolkit-runner.sock"
ACTIONS = {"backup", "archives", "browse", "search", "restore", "dryrun", "capacity", "doctor",
           "verify", "smoke", "updates", "monitor", "safetest", "enable", "disable"}
ARCHIVE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:.+-]{0,240}")


def safe_path(path):
    return (len(path) <= 4096 and path.isprintable()
            and all(part not in ("", ".", "..") for part in path.split("/"))
            and "\ufffd" not in path)


def validate(request):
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
    if action in ("archives", "browse", "search", "restore", "dryrun", "safetest") or action == "backup" and name:
        if not targets.valid_name(name):
            raise ValueError("Ziel prüfen.")
    elif name:
        raise ValueError("Ziel nicht erlaubt.")
    if action in ("browse", "search", "restore", "dryrun"):
        if not ARCHIVE.fullmatch(archive) or "::" in archive or (path and not safe_path(path)):
            raise ValueError("Archiv oder Pfad prüfen.")
        if action == "search" and not 1 <= len(path.strip()) <= 160:
            raise ValueError("Suchbegriff prüfen.")
    elif archive or path:
        raise ValueError("Kein Archiv erwartet.")
    return action, name, archive, path
