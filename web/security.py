"""Local dashboard credentials, bounded in-memory sessions and password checks."""
from collections import deque
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import threading
import time
import unicodedata
from urllib.parse import urlsplit

import passkeys
import state

COOKIE = "__Host-borg"
IDLE = 30 * 60
LIFETIME = 12 * 3600
SETUP_TTL = 24 * 3600
PRIVATE = Path("/var/lib/borg-toolkit-web/private")


def password_check(password):
    if not isinstance(password, str) or not 16 <= len(password) <= 128:
        raise ValueError("Verwende 16 bis 128 Zeichen.")
    if not password.isprintable() or password != password.strip():
        raise ValueError("Bitte keine Steuerzeichen oder Leerzeichen am Anfang und Ende verwenden.")
    plain = unicodedata.normalize("NFKC", password).casefold()
    compact = re.sub(r"[\W_]", "", plain)
    if len(set(plain)) < 8 or re.fullmatch(r"(.{1,32})\1+", plain):
        raise ValueError("Vermeide Wiederholungen und verwende mindestens acht verschiedene Zeichen.")
    easy = compact.translate(str.maketrans("01345789", "oieastbg"))
    common = ("password", "passwort", "changeme", "letmein", "administrator", "willkommen",
              "welcome", "borgtoolkit", "borgbackup", "iloveyou", "qwert", "asdfgh", "abcdef")
    if (any(word in compact or word in easy for word in common)
            or re.search(r"123456|654321|098765|987654", compact)):
        raise ValueError("Vermeide geläufige Passwörter, Tastaturfolgen und den Produktnamen.")
    classes = sum(any(check(c) for c in password)
                  for check in (str.islower, str.isupper, str.isdigit, lambda c: not c.isalnum()))
    if classes < 3 and len(password) < 22:
        raise ValueError("Verwende mehr Zeichentypen oder eine längere Passphrase mit mindestens 22 Zeichen.")


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3,
                          maxmem=64*1024**2, dklen=32).hex()


def password_record(password):
    salt = secrets.token_hex(16)
    return dict(method="scrypt-v1", salt=salt, digest=derive(password, salt))


def provision(directory, *, reset=False, legacy=None):
    """Installer only. The server never enables first use on a missing file."""
    path = directory / "account.json"
    if path.exists() and not reset:
        return None
    if legacy and not 16 <= len(legacy) <= 128:
        raise ValueError("Altes Webpasswort prüfen oder den Zugang zurücksetzen.")
    token = legacy or secrets.token_urlsafe(24)
    state.atomic(path, dict(method="setup", token=hashlib.sha256(token.encode()).hexdigest(),
                            expires=int(time.time())+SETUP_TTL))
    return None if legacy else token


class Rejected(Exception):
    pass


class Throttled(Exception):
    pass


class Access:
    def __init__(self, directory):
        self.path = directory / "account.json"
        self.record = json.loads(self.path.read_bytes())
        self.ceremonies = passkeys.Ceremonies()
        if (self.record.get("method") not in ("setup", "scrypt-v1", "scrypt-fido2")
                or (self.record["method"] == "scrypt-fido2") != bool(self.record.get("keys"))):
            raise ValueError("Webzugang beschädigt. Bitte auf dem Server zurücksetzen.")
        self.lock = threading.Lock()
        self.sessions = {}
        self.failures = deque()

    @property
    def pending(self):
        return self.record["method"] == "setup"

    def active(self, token, *, touch=True):
        with self.lock:
            now = time.monotonic()
            start, seen = self.sessions.get(token, (None, None))
            if start is None or now-start >= LIFETIME or now-seen >= IDLE:
                self.sessions.pop(token, None)
                return False
            if touch:
                self.sessions[token] = start, now
            return True

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def verify(self, value):
        # Caller holds the lock, bounding simultaneous password derivations.
        now = time.monotonic()
        while self.failures and now-self.failures[0] >= 60:
            self.failures.popleft()
        if len(self.failures) >= 5:
            raise Throttled
        valid = False
        if isinstance(value, str) and 1 <= len(value) <= 128:
            if self.pending:
                valid = (time.time() < self.record["expires"] and hmac.compare_digest(
                    self.record["token"], hashlib.sha256(value.encode()).hexdigest()))
            else:
                valid = hmac.compare_digest(self.record["digest"], derive(value, self.record["salt"]))
        if not valid:
            self.failures.append(now)
            raise Rejected
        self.failures.clear()

    def manage_key(self, action, body, session, origin):
        with self.lock:
            if session not in self.sessions:
                raise Rejected
            keys = dict(self.record.get("keys", {}))
            if action == "register":
                self.verify(body.get("current"))
                return self.ceremonies.begin(self.record, origin, session, body.get("name"))
            if action == "saveKey":
                key, uid = self.ceremonies.finish(body, origin, session)
                if uid in keys:
                    raise ValueError("Schlüssel bereits vorhanden.")
                keys[uid] = key
            elif action == "removeKey":
                self.verify(body.get("current"))
                if not keys.pop(body.get("id"), None):
                    raise ValueError("Unbekannter Schlüssel.")
            else:
                raise Rejected
            record = dict(self.record)
            if keys:
                record.update(method="scrypt-fido2", keys=keys, rp=urlsplit(origin).hostname)
            else:
                record.pop("keys")
                record.pop("rp")
                record["method"] = "scrypt-v1"
            state.atomic(self.path, record)
            self.record = record
            self.ceremonies.pending.clear()
            self.sessions = {session:self.sessions[session]}
            return {"ok": True}

    def authenticate(self, action, body, session, origin):
        with self.lock:
            if self.pending != (action == "setup"):
                raise Rejected
            if action == "password" and session not in self.sessions:
                raise Rejected
            if action == "assertKey":
                if not self.record.get("keys"):
                    raise Rejected
                self.ceremonies.finish(body, origin)
            elif action == "login":
                self.verify(body.get("password"))
                if self.record.get("keys"):
                    return self.ceremonies.begin(self.record, origin)
            else:
                self.verify(body.get({"setup":"code", "password":"current"}[action]))
                password = body.get("password")
                password_check(password)
                if password != body.get("repeat"):
                    raise ValueError("Die Passwörter stimmen nicht überein.")
                if password == body.get("current") or password == body.get("code"):
                    raise ValueError("Bitte ein neues, eigenes Passwort wählen.")
                record = password_record(password)
                if self.record.get("keys"):
                    record.update(method="scrypt-fido2", keys=self.record["keys"], rp=self.record["rp"])
                self.ceremonies.pending.clear()
                state.atomic(self.path, record)
                self.record = record
                self.sessions.clear()
            while len(self.sessions) >= 16:
                self.sessions.pop(next(iter(self.sessions)))
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (time.monotonic(),)*2
            return token
