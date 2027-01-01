"""LAN and loopback dashboard. No Borg access, shell commands or arbitrary file serving."""
import argparse
import hashlib
import tempfile
import time
import os
import bundle
import ipaddress
import re
import ssl
from http.cookies import SimpleCookie, CookieError
import security
import tls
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
          "/resources.js": ("resources.js", "text/javascript"),
          "/sites.js": ("sites.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/storage.svg": ("storage.svg", "image/svg+xml")}
PUBLIC = {"/theme.js": ("theme.js", "text/javascript"), "/theme.css": ("theme.css", "text/css"),
          "/access.js": ("access.js", "text/javascript"), "/access.css": ("access.css", "text/css"),
          "/storage.svg": ASSETS["/storage.svg"]}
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

    def log_request(self, *args, **kwargs):
        # URLs and input are intentionally absent from the journal.
        pass

    def reply(self, status, body, mime="application/json", cookie=None):
        if mime == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        if cookie is not None:
            age = security.LIFETIME if cookie else 0
            self.send_header("Set-Cookie", f"{security.COOKIE}={cookie}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age={age}")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        host = self.headers.get("Host", "").lower()
        match = re.fullmatch(r"([a-z0-9.-]+)(?::([0-9]{1,5}))?", host)
        local = self.connection.getsockname()[0]
        allowed = tls.LOCAL if local == "127.0.0.1" else {local}
        return bool(len(self.headers.get_all("Host", [])) == 1 and match and
                    match[1] in allowed | ({self.server.certificate["host"]} - tls.LOCAL) and
                    (not match[2] or 1 <= int(match[2]) <= 65535))

    def session(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(security.COOKIE)
            return cookie.value if cookie else ""
        except CookieError:
            return ""

    def asset(self, item):
        asset, mime = item
        self.reply(200, (ROOT / asset).read_bytes(), mime)

    def do_GET(self):
        if not self.valid_host():
            return self.reply(403, {})
        access = self.server.access
        polling = self.path in ("/api/status", "/api/job") and self.headers.get("X-Borg-Poll") == "1"
        logged_in = access.active(self.session(), touch=not polling)
        if self.path == "/api/access":
            result = dict(setup=access.pending, authenticated=logged_in)
            if logged_in:
                result["certificate"] = self.server.certificate
                result["keys"] = [{"id": uid, "name": key["name"]}
                                  for uid, key in access.record.get("keys", {}).items()]
                result["rp"] = access.record.get("rp")
            return self.reply(200, result)
        if self.path in PUBLIC:
            return self.asset(PUBLIC[self.path])
        if self.path == "/access" or (self.path == "/" and not logged_in):
            return self.asset(("access.html", "text/html"))
        if not logged_in:
            return self.reply(401, {})
        if self.path in ("/api/job", "/api/setup-job"):
            self.reply(200, state.read_job(self.path == "/api/setup-job"))
        elif self.path == "/api/export":
            try:
                self.reply(200, {"format": FORMAT, "settings": state.preferences()})
            except (OSError, ValueError, RecursionError):
                self.reply(503, {"error": "Konfiguration nicht lesbar."})
        elif self.path == "/api/status":
            try:
                self.reply(200, dict(state.snapshot(), tlsExpires=self.server.certificate["expires"]))
            except (OSError, ValueError, KeyError):
                self.reply(503, {"error": "Statusdatei nicht lesbar."})
        elif self.path in ASSETS:
            self.asset(ASSETS[self.path])
        else:
            self.reply(404, {})

    def do_POST(self):
        # Consume bounded requests before rejecting them, otherwise TLS can
        # reset the connection with an unread body and hide the HTTP error.
        entry = self.path in ("/api/setup", "/api/login", "/api/assertKey")
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.reply(400, {})
        upload = self.path == "/api/recovery-upload"
        if upload and not self.server.access.active(self.session()):
            return self.reply(401, {})
        if not 0 < n <= (bundle.LIMIT + 4096 if upload else 16384 if self.path == "/api/assertKey" else 4096 if entry else 3 * state.MAX_SIZE):
            return self.reply(413, {})
        raw = self.rfile.read(n)
        if (not self.valid_host() or len(self.headers.get_all("Origin", [])) != 1
                or self.headers.get("Origin") != "https://" + self.headers["Host"]
                or self.headers.get_content_type() != ("application/octet-stream" if upload else "application/json")
                or self.headers.get("X-Borg-Toolkit") != "1"):
            return self.reply(403, {})
        access = self.server.access
        session = self.session()
        if not entry and not access.active(session):
            return self.reply(401, {})
        if not entry and self.path not in ("/api/settings", "/api/sites", "/api/import", "/api/action",
                                           "/api/recovery-download", "/api/recovery-upload",
                                           "/api/danger", "/api/logout", "/api/password", "/api/certificate",
                                           "/api/register", "/api/saveKey", "/api/removeKey"):
            return self.reply(404, {})
        try:
            if upload:
                raw, _, blob = raw.partition(b"\n")
                if len(raw) > 4096 or not blob.startswith(bundle.MAGIC) or len(blob) > bundle.LIMIT:
                    raise ValueError("Bitte ein verschlüsseltes .btk-Paket bis 16 MiB wählen.")
            request = json.loads(raw)
            if type(request) is not dict:
                return self.reply(400, {})
            origin = self.headers["Origin"]
            action = self.path.split("/")[-1]
            if self.path in ("/api/register", "/api/saveKey", "/api/removeKey"):
                return self.reply(200, access.manage_key(action, request, session, origin))
            if entry or self.path == "/api/password":
                token = access.authenticate(action, request, session, origin)
                if isinstance(token, dict):
                    return self.reply(200, token)
                return self.reply(200, {"ok": True}, cookie=token)
            if self.path == "/api/danger":
                with access.lock:
                    if session not in access.sessions:
                        raise security.Rejected
                    access.verify(request.get("current"))
                return self.reply(200, {"ok": True})
            if self.path == "/api/logout":
                access.logout(session)
                return self.reply(200, {}, cookie="")
            if upload or self.path == "/api/recovery-download":
                with access.lock:
                    if session not in access.sessions:
                        raise security.Rejected
                    access.verify(request.get("current"))
                root = state.PREFS.parent
                with WRITE_LOCK:
                    if upload:
                        # Only stage ciphertext. No web request can install shell code.
                        with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
                            try:
                                stream.write(blob)
                                stream.flush()
                                os.fsync(stream.fileno())
                                os.replace(stream.name, root/"upload.btk")
                            finally:
                                Path(stream.name).unlink(missing_ok=True)
                        result = {"sha256": hashlib.sha256(blob).hexdigest()}
                    else:
                        path = root/"download.btk"
                        if not path.exists() or not 0 <= time.time()-path.stat().st_mtime <= 600:
                            path.unlink(missing_ok=True)
                            raise ValueError("Kein aktuelles Paket. Bitte export-web erneut ausführen.")
                        result, _ = bundle.read_file(root, path.name)
                        path.unlink()
                return self.reply(200, result, "application/json" if upload else "application/octet-stream")
            if self.path == "/api/certificate":
                with access.lock:
                    if session not in access.sessions:
                        raise security.Rejected
                    access.verify(request.get("current"))
                    if request.get("mode") == "self":
                        record = tls.self_signed()
                    elif request.get("mode") == "custom" and isinstance(request.get("host"), str):
                        record = dict(mode="custom", host=request["host"].strip().lower(),
                                      cert=request.get("cert"), key=request.get("key"))
                    else:
                        raise ValueError("Zertifikat auswählen.")
                    if access.record.get("rp") not in (None, "localhost", record["host"]):
                        raise ValueError("Vor dem Hostwechsel zuerst die Passkeys entfernen.")
                    self.server.transport = tls.replace(self.server.directory, record)
                    access.sessions.clear()
                    access.ceremonies.pending.clear()
                return self.reply(200, self.server.certificate, cookie="")
            if self.path == "/api/action":
                if request.get("action") in (*jobs.PROVISION, "installToolkit", "mailSave", "mailTest"):
                    with access.lock:
                        if session not in access.sessions:
                            raise security.Rejected
                        access.verify(request.pop("current", None))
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
        except security.Rejected:
            return self.reply(401, {"error": "Passwort oder Einrichtungscode ungültig oder abgelaufen."})
        except security.Throttled:
            return self.reply(429, {"error": "Zu viele Fehlversuche. Bitte eine Minute warten."})
        except (json.JSONDecodeError, UnicodeError):
            return self.reply(400, {"error": "Ungültiges JSON."})
        except ValueError as error:
            return self.reply(400, {"error": str(error)})
        except (TypeError, KeyError, RecursionError):
            return self.reply(400, {"error": "Bitte die Eingaben prüfen."})
        except OSError:
            return self.reply(500, {"error": "Speichern fehlgeschlagen. Dateirechte prüfen."})
        self.reply(200, values)


class Dashboard(ThreadingHTTPServer):
    def verify_request(self, request, client_address):
        # Check both socket endpoints before spawning a worker or negotiating TLS.
        peer = ipaddress.IPv4Address(client_address[0])
        local = ipaddress.IPv4Address(request.getsockname()[0])
        if local == ipaddress.IPv4Address("127.0.0.1"):
            return peer.is_loopback
        return local in tls.LAN and peer in tls.LAN

    @property
    def certificate(self):
        return self.transport[1]

    def finish_request(self, request, client_address):
        # Handshake in the worker. Plain HTTP never reaches the handler.
        request.settimeout(8)
        try:
            with self.transport[0].wrap_socket(request, server_side=True) as secure:
                super().finish_request(secure, client_address)
        except (ssl.SSLError, ConnectionError, TimeoutError):
            return


def create_server(port, directory, *, lan=False):
    access = security.Access(directory)
    transport = tls.load(directory)
    server = Dashboard(("0.0.0.0" if lan else "127.0.0.1", port), Handler)
    server.access = access
    server.directory = directory
    server.transport = transport
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    options = parser.parse_args()
    with create_server(options.port, security.PRIVATE, lan=True) as httpd:
        httpd.serve_forever()
