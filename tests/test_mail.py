"""A disposable loopback-only SMTP sink. No outside mail or real credentials."""
import json
import os
from pathlib import Path
import secrets
import smtplib
import socket
import ssl
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"web"))
import jobs
import mail_alerts as mail
import state
import tls


def receive(listener, context, starttls):
    conn, _ = listener.accept()
    conn.settimeout(8)
    if not starttls:
        conn = context.wrap_socket(conn, server_side=True)
    stream = conn.makefile("rb")
    conn.sendall(b"220 localhost test\r\n")
    assert stream.readline().startswith(b"ehlo ")
    if starttls:
        conn.sendall(b"250-localhost\r\n250 STARTTLS\r\n")
        assert stream.readline() == b"STARTTLS\r\n"
        stream.close()
        conn.sendall(b"220 ready\r\n")
        conn = context.wrap_socket(conn, server_side=True)
        stream = conn.makefile("rb")
        assert stream.readline().startswith(b"ehlo ")
    with conn, stream:
        conn.sendall(b"250-localhost\r\n250 AUTH PLAIN\r\n")
        assert stream.readline().startswith(b"AUTH PLAIN ")
        conn.sendall(b"235 OK\r\n")
        assert stream.readline().lower().startswith(b"mail from:")
        conn.sendall(b"250 OK\r\n")
        recipients = []
        for _ in range(2):
            recipients.append(stream.readline().strip())
            conn.sendall(b"250 OK\r\n")
        assert stream.readline().lower() == b"data\r\n"
        conn.sendall(b"354 go\r\n")
        body = bytearray()
        for line in stream:
            if line == b".\r\n":
                break
            body.extend(line)
        conn.sendall(b"250 OK\r\n")
        assert stream.readline().lower() == b"quit\r\n"
        conn.sendall(b"221 bye\r\n")
        return recipients, body


class MailTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        mock = patch.multiple(state, CONFIG=self.root, STATE=self.root, JOURNAL=self.root/"dashboard.json")
        mock.start()
        self.addCleanup(mock.stop)
        self.config = dict(enabled=True, warnings=False, host="127.0.0.1", port=465, mode="tls",
                           username="mail-user", password=secrets.token_urlsafe(24),
                           sender="sender@example.org", recipients=["first@example.org","other@example.org"])

    def save(self):
        req = dict(action="mailSave", config=self.config, previous="")
        jobs.validate(req)
        mail.save(mail.prepare(req))
        return mail.load()

    def test_secret_and_validation(self):
        cfg = self.save()
        self.assertNotIn(cfg["password"], json.dumps(state.read_status()))
        self.assertEqual((self.root/"smtp.json").stat().st_mode & 0o777, 0o600)
        req = dict(action="mailSave", config=dict(self.config, password=""), previous=cfg["id"])
        self.assertEqual(mail.prepare(req)["password"], cfg["password"])
        for field in (dict(host="elsewhere.invalid"), dict(port=587), dict(username="new"), dict(mode="starttls")):
            with self.assertRaises(ValueError):
                mail.prepare(dict(req, config=dict(req["config"], **field)))
        for change in (dict(mode="plain"),dict(port=True),dict(host="smtp://bad"),dict(recipients=[]),
                       dict(sender="a@b\nBcc: other@c"),dict(recipients=["a@b\r\nX: injected"]),
                       dict(recipients=["a@b","A@b"])):
            with self.assertRaises(ValueError):
                mail.validate(dict(self.config, **change))
        with self.assertRaises(ValueError):
            jobs.validate(dict(action="mailTest", previous=cfg["id"], body="arbitrary"))

    def test_filter_and_failure(self):
        cfg = self.save()
        with patch.object(mail, "deliver") as deliver:
            mail.send(cfg, "✅ OK")
            mail.send(cfg, "📈 Wachstum ⚠️")
            mail.send(dict(cfg,enabled=False), "❌ Fehler")
            deliver.assert_not_called()
            mail.send(dict(cfg,warnings=True), "📈 Wachstum ⚠️")
            self.assertEqual(deliver.call_count, 1)
            deliver.side_effect = smtplib.SMTPAuthenticationError(535, b"private details")
            self.assertFalse(mail.send(cfg,"Test",test=True))
            self.assertEqual(state.read_status()["mailDelivery"]["status"],"auth")
            self.assertNotIn("private details", state.JOURNAL.read_text())

    def test_shell_to_encrypted_smtp(self):
        record = tls.self_signed()
        cert, key = self.root/"cert", self.root/"key"
        cert.write_text(record["cert"])
        key.write_text(record["key"])
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert,key)
        env = dict(os.environ, CONFIG_DIR=str(self.root), STATE_DIR=str(self.root), SSL_CERT_FILE=str(cert),
                   TG_BOT_TOKEN="", NTFY_TOPIC="")
        for mode in ("tls","starttls"):
            with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
                listener.bind(("127.0.0.1",0))
                listener.listen(1)
                listener.settimeout(8)
                self.config.update(port=listener.getsockname()[1], mode=mode)
                mail.save(dict(self.config,id="test"))
                received = pool.submit(receive,listener,ctx,mode=="starttls")
                subprocess.run(["bash","-ec",'source lib/common.sh; source lib/notify.sh; notify_send "✅ OK\n❌ Backup fehlgeschlagen"'],cwd=ROOT,env=env,check=True,timeout=12)
                recipients, body = received.result()
                self.assertEqual(state.read_status()["mailDelivery"]["status"],"ok")
                for i, address in enumerate(self.config["recipients"]):
                    self.assertIn(address.encode(), recipients[i])
                    self.assertNotIn(address.encode(),body)
                self.assertNotIn(self.config["password"].encode(),body)
