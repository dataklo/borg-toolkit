"""Send-only SMTP. Only the local runner and notification scripts read credentials."""
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import json
import re
import secrets
import signal
import smtplib
import socket
import ssl
import sys
import time

import state

FIELDS = {"enabled", "warnings", "host", "port", "mode", "username", "sender", "recipients"}
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
LOCAL = re.compile(r"[a-zA-Z0-9_+%-]+(?:\.[a-zA-Z0-9_+%-]+)*")


def hostname(value):
    return (isinstance(value, str) and 1 <= len(value) <= 253 and
            all(HOST.fullmatch(part) for part in value.split(".")))


def address(value):
    if not isinstance(value, str) or len(value) > 254:
        return False
    local, _, domain = value.partition("@")
    return len(local) <= 64 and LOCAL.fullmatch(local) and hostname(domain)


def validate(cfg):
    if type(cfg) is not dict or cfg.keys() != FIELDS | {"password"}:
        raise ValueError("Unvollständige E-Mail-Konfiguration.")
    if (not hostname(cfg["host"]) or type(cfg["port"]) is not int or not 1 <= cfg["port"] <= 65535
            or cfg["mode"] not in ("tls", "starttls")
            or any(type(cfg[field]) is not bool for field in ("enabled", "warnings"))):
        raise ValueError("SMTP-Server, Port und Verschlüsselung prüfen.")
    recipients = cfg["recipients"]
    if (not address(cfg["sender"]) or type(recipients) is not list or not 1 <= len(recipients) <= 20
            or not all(address(item) for item in recipients)
            or len(set(item.lower() for item in recipients)) != len(recipients)):
        raise ValueError("Absender und 1 bis 20 unterschiedliche Empfänger als einfache E-Mail-Adressen eingeben.")
    if (not all(isinstance(cfg[k], str) and len(cfg[k]) <= 512 and cfg[k].isprintable()
                and cfg[k].isascii() for k in ("username", "password"))
            or cfg["username"] != cfg["username"].strip() or (cfg["password"] and not cfg["username"])):
        raise ValueError("SMTP-Anmeldung prüfen. Für ein Relay ohne Anmeldung beide Felder leer lassen.")


def load():
    path = state.CONFIG/"smtp.json"
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("SMTP-Dateirechte prüfen.")
    cfg = json.loads(path.read_bytes())
    validate({k:v for k,v in cfg.items() if k != "id"})
    return cfg


def public(cfg):
    return {k:cfg[k] for k in FIELDS | {"id"}}


def prepare(request):
    old = load()
    if request["previous"] != (old["id"] if old else ""):
        raise ValueError("E-Mail-Einstellungen geändert. Bitte neu laden.")
    if request["action"] == "mailTest":
        if not old:
            raise ValueError("Zuerst E-Mail-Einstellungen speichern.")
        return old
    cfg = dict(request["config"])
    if cfg["username"] and not cfg["password"]:
        if not old or any(old[k] != cfg[k] for k in ("host", "port", "mode", "username")):
            raise ValueError("Bei geänderter Verbindung das SMTP-Passwort erneut eingeben.")
        cfg["password"] = old["password"]
    return dict(cfg, id=secrets.token_hex(16))


def save(cfg):
    state.atomic(state.CONFIG/"smtp.json", cfg)
    with state.transaction() as data:
        data["mail"] = public(cfg)
        data.pop("mailDelivery", None)


def deliver(cfg, subject, body):
    context = ssl.create_default_context()
    options = dict(host=cfg["host"], port=cfg["port"], timeout=8)
    client = (smtplib.SMTP_SSL(context=context, **options) if cfg["mode"] == "tls"
              else smtplib.SMTP(**options))
    with client:
        if cfg["mode"] == "starttls":
            client.starttls(context=context)
        if cfg["username"]:
            client.login(cfg["username"], cfg["password"])
        msg = EmailMessage()
        msg["From"] = cfg["sender"]
        msg["To"] = "undisclosed-recipients:;"
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid()
        msg["Subject"] = f"Borg Toolkit · {subject} · {socket.gethostname()}"
        msg.set_content(body)
        if client.send_message(msg, from_addr=cfg["sender"], to_addrs=cfg["recipients"]):
            raise smtplib.SMTPException("Teilweise abgelehnt")


def send(cfg, body, test=False):
    if test:
        subject = "Testmail"
    elif not cfg["enabled"]:
        return True
    elif "❌" in body:
        subject = "Fehler"
    elif "✅ Ressourcen" in body:
        subject = "Entwarnung"
    elif cfg["warnings"] and "⚠" in body:
        subject = "Warnung"
    else:
        return True
    try:
        deliver(cfg, subject, body)
        status = "ok"
    except smtplib.SMTPAuthenticationError:
        status = "auth"
    except (ssl.SSLError, smtplib.SMTPNotSupportedError):
        status = "tls"
    except smtplib.SMTPRecipientsRefused:
        status = "recipients"
    except (OSError, ValueError, smtplib.SMTPException):
        status = "error"
    with state.transaction() as data:
        if data.get("mail", {}).get("id") == cfg["id"]:
            data["mailDelivery"] = dict(time=int(time.time()), status=status, test=test)
    if status != "ok":
        print("SMTP-Versand fehlgeschlagen · "+status, file=sys.stderr)
    return status == "ok"


def timeout(*_):
    raise TimeoutError


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(25)
    try:
        config = load()
        if config and not send(config, sys.stdin.read(4000)):
            sys.exit(1)
    except Exception:
        sys.exit("E-Mail-Einstellungen und Versand prüfen.")
