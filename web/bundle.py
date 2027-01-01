"""Portable authenticated recovery envelope. Never extract user-provided paths."""
from base64 import b64decode, b64encode
import json
import os
import stat

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

import state

MAGIC = b"BORG-TOOLKIT\x00\x01"
LIMIT = 16 * 1024**2
FOLDERS = {"config/repos.d", "config/sources.d", "config/creds", "config/ssh-keys",
           "config/hooks/pre.d", "config/hooks/post.d", "keys"}
SINGLE = {"history/dashboard.json", "config/env", "config/smtp.json", "config/web-setup.enabled", "config/rclone.conf",
          "web/settings.json", "web/private/tls.json", "web/private/account.json"}
TIMERS = {"backup.timer", "borg-supervise.timer", "capacity-forecast.timer",
          "healthcheck.timer", "weekly-check.timer", "restore-smoke.timer"}


def read_file(root, name, limit=LIMIT):
    # The dashboard can change both private/ and its files concurrently.
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        *parents, leaf = name.split("/")
        for part in parents:
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        with os.fdopen(os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                               dir_fd=fd), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Keine reguläre Einzeldatei.")
            content = stream.read(limit + 1)
            if len(content) > limit:
                raise ValueError("Größenlimit überschritten.")
            return content, bool(info.st_mode & 0o111)
    finally:
        os.close(fd)


def cipher(password, salt):
    return AESGCM(Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password))


def validate(files, timers):
    if not isinstance(timers, list) or not set(timers) <= TIMERS:
        raise ValueError("Unbekannter Timer.")
    if not files.get("config/env", (b"",))[0] or len(files) > 4096:
        raise ValueError("Unvollständige oder zu große Konfiguration.")
    for name, (content, executable) in files.items():
        folder, _, leaf = name.rpartition("/")
        if name not in SINGLE and (folder not in FOLDERS or leaf in ("", ".", "..", ".previous")
                                   or not leaf.isprintable() or len(leaf.encode()) > 255):
            raise ValueError("Ungültiger Dateiname im Paket.")
        if type(executable) is not bool or executable and not folder.startswith("config/hooks/"):
            raise ValueError("Nur Hooks dürfen ausführbar sein.")
        if name == "history/dashboard.json":
            baseline = json.loads(content)
            if not all(isinstance(baseline[key], dict) for key in ("lastGood", "lastByRepo")):
                raise ValueError("Ungültige Vergleichswerte.")
        if name == "web/settings.json":
            if len(content) > state.MAX_SIZE:
                raise ValueError("Webprofile zu groß.")
            state.validate(json.loads(content))
        if name == "web/private/account.json":
            if json.loads(content)["method"] not in ("scrypt-v1", "scrypt-fido2"):
                raise ValueError("Ungültiges Webkonto.")


def seal(files, timers, password):
    validate(files, timers)
    rows = [[name, b64encode(raw).decode(), flag] for name, (raw, flag) in files.items()]
    payload = json.dumps([rows, timers], separators=(",", ":")).encode()
    salt, nonce = os.urandom(16), os.urandom(12)
    header = MAGIC + salt + nonce
    if len(header) + len(payload) + 16 > LIMIT:
        raise ValueError("Paket größer als 16 MiB.")
    return header + cipher(password, salt).encrypt(nonce, payload, header)


def unseal(blob, password):
    end = len(MAGIC) + 28
    if not blob.startswith(MAGIC) or not end + 16 < len(blob) <= LIMIT:
        raise ValueError("Kein unterstütztes .btk-Paket.")
    try:
        header = blob[:end]
        plain = cipher(password, header[-28:-12]).decrypt(header[-12:], blob[end:], header)
        rows, timers = json.loads(plain)
        files = {name: (b64decode(raw, validate=True), flag) for name, raw, flag in rows}
        if len(files) != len(rows):
            raise ValueError
        validate(files, timers)
        return files, timers
    except InvalidTag:
        raise ValueError("Wiederherstellungsphrase falsch oder Paket beschädigt.") from None
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("Ungültiger Paketinhalt.") from None
