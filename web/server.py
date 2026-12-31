"""Loopback-only dashboard. No Borg access, shell commands or arbitrary file serving."""
import argparse
import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import socket
import jobs

import state
import targets

ROOT = Path(__file__).parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/manage.js": ("manage.js", "text/javascript"),
          "/sites.js": ("sites.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/storage.svg": ("storage.svg", "image/svg+xml")}
WRITE_LOCK = threading.Lock()


FORMAT = "borg-toolkit/v1"


def check_bindings(current, values, inventory):
    # The browser may tune a connected destination, never redirect it.
    sites = values.get("sites", {})
    for name, registration in inventory.items():
        if name in current.get("sites", {}) and name not in sites:
            raise ValueError(f"{name} · Aktive Standorte können nur pausiert werden.")
        if name in sites and targets.binding(sites[name]) != registration["binding"]:
            raise ValueError(f"{name} · Zieladresse ist bereits gebunden. Bitte neuen Namen wählen.")


def import_config(document, current):
    if (type(document) is not dict or set(document) != {"format", "settings"}
            or document["format"] != FORMAT):
        raise ValueError("Keine Standorte-Datei im Format borg-toolkit/v1.")
    patch = state.validate(document["settings"])
    merged = {**current, **patch}
    merged["sites"] = {**current.get("sites", {}), **patch.get("sites", {})}
    return state.validate(merged)


class Handler(BaseHTTPRequestHandler):
    server_version = "BorgToolkit"
    sys_version = ""
    timeout = 8

    def reply(self, status, body, mime="application/json"):
        if mime == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Borg Toolkit"')
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        host = self.headers.get("Host", "")
        if host.partition(":")[0] not in ("127.0.0.1", "localhost"):
            self.reply(403, {})
            return False
        auth = self.headers.get("Authorization", "").encode("latin-1")
        if not hmac.compare_digest(auth, self.server.auth):
            self.reply(401, {})
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        if self.path == "/api/job":
            self.reply(200, state.read_job())
        elif self.path == "/api/export":
            try:
                self.reply(200, {"format": FORMAT, "settings": state.preferences()})
            except (OSError, ValueError, RecursionError):
                self.reply(503, {"error": "Konfiguration nicht lesbar."})
        elif self.path == "/api/status":
            try:
                self.reply(200, state.snapshot())
            except (OSError, ValueError, KeyError):
                self.reply(503, {"error": "Statusdatei nicht lesbar."})
        elif self.path in ASSETS:
            asset, mime = ASSETS[self.path]
            self.reply(200, (ROOT / asset).read_bytes(), mime)
        else:
            self.reply(404, {})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path not in ("/api/settings", "/api/sites", "/api/import", "/api/action"):
            return self.reply(404, {})
        if (self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("X-Borg-Toolkit") != "1"):
            return self.reply(403, {})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 3 * state.MAX_SIZE:
                return self.reply(413, {})
            request = json.loads(self.rfile.read(n))
            if self.path == "/api/action":
                jobs.validate(request)
                try:
                    with socket.socket(socket.AF_UNIX) as conn:
                        conn.settimeout(5)
                        conn.connect(jobs.SOCKET)
                        conn.sendall(json.dumps(request).encode() + b"\n")
                        with conn.makefile("rb") as stream:
                            job = json.loads(stream.readline(4096))
                except (OSError, ValueError):
                    return self.reply(503, {"error": "Auftragsdienst prüfen. Status vor erneutem Start aktualisieren."})
                return self.reply(409 if "error" in job else 202, job)
            with WRITE_LOCK:
                try:
                    current = state.preferences()
                except (ValueError, RecursionError):
                    return self.reply(409, {"error": "Einstellungsdatei defekt. Vor Änderungen auf dem Server prüfen."})
                if current != request["previous"]:
                    return self.reply(409, {"error": "Einstellungen wurden geändert. Bitte neu laden."})
                if self.path == "/api/import":
                    values = import_config(request["document"], current)
                else:
                    values = state.validate(request["settings"])
                    if self.path == "/api/settings":
                        if "sites" in values:
                            raise ValueError("Standorte separat bearbeiten.")
                        if "sites" in current:
                            values["sites"] = current["sites"]
                check_bindings(current, values, state.read_status().get("inventory", {}))
                if len(json.dumps({"format": FORMAT, "settings": values}).encode()) > state.MAX_SIZE:
                    raise ValueError("Konfiguration zu groß.")
                if self.path == "/api/import" and request.get("confirm") is not True:
                    return self.reply(200, values)
                state.atomic(state.PREFS, values)
        except (json.JSONDecodeError, UnicodeError):
            return self.reply(400, {"error": "Ungültiges JSON."})
        except ValueError as error:
            return self.reply(400, {"error": str(error)})
        except (TypeError, KeyError, RecursionError):
            return self.reply(400, {"error": "Bitte die Eingaben prüfen."})
        except OSError:
            return self.reply(500, {"error": "Speichern fehlgeschlagen. Dateirechte prüfen."})
        self.reply(200, values)


def create_server(port, password):
    if len(password) < 16:
        raise ValueError("Password must contain at least 16 characters")
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.auth = b"Basic " + base64.b64encode(("borg:" + password).encode())
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--password-file", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8787)
    options = parser.parse_args()
    with create_server(options.port, options.password_file.read_text().strip()) as httpd:
        httpd.serve_forever()
