"""One-time SSH enrollment. Only the privileged runner opens connections."""
import base64
import hashlib
import re
import socket
from urllib.parse import urlsplit


class EnrollmentError(ValueError):
    pass


def endpoint(address):
    url = urlsplit(address)
    if not url.hostname or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+rsync\.net", url.hostname):
        raise ValueError("rsync.net-Host prüfen.")
    return url.hostname, url.port or 22, url.username


def fingerprint(raw):
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")


def register(sftp, key, inspect=False):
    path = ".ssh/authorized_keys"
    try:
        with sftp.open(path, "rb") as stream:
            content = stream.read(1024 * 1024 + 1)
    except FileNotFoundError:
        content = b""
        if not inspect:
            try:
                sftp.stat(".ssh")
            except FileNotFoundError:
                sftp.mkdir(".ssh", mode=0o700)
    if len(content) > 1024 * 1024:
        raise EnrollmentError("Schlüsselliste zu groß. Bitte beim Anbieter prüfen.")
    # Match the key material even for restricted entries. Never add an
    # unrestricted second copy of a key whose permissions are limited.
    blob = key.get_base64().encode() if key else None
    existing = False
    others = []
    for line in content.splitlines():
        if line.lstrip().startswith(b"#"):
            continue
        match = re.search(rb"(?:^|\s)(?:ssh-|ecdsa-|sk-)\S+\s+([A-Za-z0-9+/=]+)", line)
        if not match:
            continue
        if match[1] == blob:
            existing = True
        else:
            try:
                others.append(fingerprint(base64.b64decode(match[1], validate=True)))
            except ValueError:
                continue
    if not existing and not inspect:
        with sftp.open(path, "ab") as stream:
            prefix = b"\n" if content and not content.endswith(b"\n") else b""
            stream.write(prefix + b"ssh-ed25519 " + blob + b" borg-toolkit\n")
    return dict(inspect=inspect, reused=existing, fingerprint=fingerprint(key.asbytes()) if key else "",
                otherCount=len(others), others=others[:20])


def enroll(address, keyfile, credentials):
    try:
        import paramiko
    except ImportError:
        raise EnrollmentError("Auf der VM sudo apt install python3-paramiko ausführen.") from None
    host, port, user = endpoint(address)
    pin = keyfile.with_name(keyfile.name + ".known_hosts")
    phase = "SSH-Verbindung prüfen."
    try:
        key = paramiko.Ed25519Key.from_private_key_file(str(keyfile)) if keyfile.exists() else None
        for setup in (True, False):
            with socket.create_connection((host, port), timeout=15) as sock, paramiko.Transport(sock) as ssh:
                ssh.banner_timeout = ssh.auth_timeout = 15
                ssh.start_client(timeout=20)
                server = ssh.get_remote_server_key()
                if fingerprint(server.asbytes()) != credentials["fingerprint"]:
                    raise EnrollmentError("SSH-Hostschlüssel stimmt nicht überein. Fingerabdruck beim Anbieter prüfen.")
                label = host if port == 22 else f"[{host}]:{port}"
                record = f"{label} {server.get_name()} {server.get_base64()}\n"
                if pin.exists() and pin.read_text() != record:
                    raise EnrollmentError("Gespeicherter SSH-Hostschlüssel weicht ab. Standort prüfen.")
                if not setup:
                    phase = "Anmeldung nur mit Schlüssel fehlgeschlagen. SSH-Rechte bei rsync.net prüfen."
                    ssh.auth_publickey(user, key)
                    if not ssh.is_authenticated():
                        raise EnrollmentError(phase)
                    break
                phase = "rsync.net-Benutzer, Passwort und Freigabe der Passwortanmeldung prüfen."
                ssh.auth_password(user, credentials.pop("password"), fallback=False)
                if not ssh.is_authenticated():
                    raise EnrollmentError(phase)
                phase = "SFTP-Zugriff und Schreibrecht für .ssh bei rsync.net prüfen."
                with ssh.open_sftp_client() as sftp:
                    sftp.get_channel().settimeout(20)
                    report = register(sftp, key, credentials["inspect"])
                    if credentials["inspect"]:
                        return report
        if not pin.exists():
            with pin.open("x") as stream:
                stream.write(record)
        return report
    except EnrollmentError:
        raise
    except Exception:
        raise EnrollmentError(phase) from None
