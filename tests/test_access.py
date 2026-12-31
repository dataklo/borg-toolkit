"""HTTPS and password lifecycle, using an isolated service and disposable credentials."""
import http.client
import io
import json
from pathlib import Path
import secrets
import ssl
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import security
import server
import tls
import web_client
import webctl
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def issued_certificate():
    """Independent test CA with a DNS leaf, IP SAN for the loopback test client."""
    now = tls.datetime.now(tls.UTC)
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    root = ec.generate_private_key(ec.SECP256R1())
    base = (x509.CertificateBuilder().issuer_name(issuer)
            .not_valid_before(now-tls.timedelta(minutes=1)).not_valid_after(now+tls.timedelta(days=90)))
    ca = (base.subject_name(issuer).public_key(root.public_key()).serial_number(1)
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False,
                                       key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False),
                         critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(root.public_key()), critical=False)
          .sign(root, hashes.SHA256()))
    key = ec.generate_private_key(ec.SECP256R1())
    host = "backup.example.org"
    cert = (base.subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)]))
            .public_key(key.public_key()).serial_number(2)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()), critical=False)
            .add_extension(x509.SubjectAlternativeName([
                x509.DNSName(host), x509.IPAddress(tls.ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(root, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    authority = ca.public_bytes(pem).decode()
    return authority, dict(cert=cert.public_bytes(pem).decode()+authority,
                           key=key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                                 serialization.NoEncryption()).decode(),
                           mode="custom", host=host)


class LanPolicy(unittest.TestCase):
    def test_endpoints(self):
        from unittest.mock import Mock
        request = Mock()
        for local, peer, expected in [
            ("192.168.1.4", "192.168.255.254", True),
            ("192.168.1.4", "192.168.0.1", True),
            ("192.168.1.4", "192.169.0.1", False),
            ("192.168.1.4", "10.1.2.3", False),
            ("172.16.0.1", "192.168.1.4", False),
            ("127.0.0.1", "192.168.1.4", False),
            ("127.0.0.1", "127.0.0.1", True),
        ]:
            request.getsockname.return_value = (local, 8787)
            self.assertEqual(server.Dashboard.verify_request(None, request, (peer, 5000)), expected)


class WebAccess(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.httpd, self.code, self.ctx = web_client.start(self.root)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.host = f"127.0.0.1:{self.httpd.server_port}"

    def post(self, path, cookie="", **body):
        return web_client.post(self.host, self.ctx, "/api/"+path, body, cookie)

    def get(self, cookie="", path="access"):
        conn = http.client.HTTPSConnection(self.host, timeout=5, context=self.ctx)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/"+path, headers={"Cookie":cookie})
        response = conn.getresponse()
        return response.status, json.load(response)

    def test_https_only(self):
        plain = http.client.HTTPConnection(self.host, timeout=5)
        self.addCleanup(plain.close)
        with self.assertRaises((ConnectionError, http.client.RemoteDisconnected)):
            plain.request("GET", "/")
            plain.getresponse()
        self.assertEqual(self.httpd.transport[0].minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(self.get(), (200, {"setup": True, "authenticated": False}))
        self.assertEqual(self.get(path="status")[0], 401)
        self.assertEqual(self.post("login", password=self.code)[0], 401)
        self.assertEqual(self.post("setup", code="wrong")[0], 401)
        self.assertIsNone(security.provision(self.root))
        self.assertNotIn(self.code, (self.root/"account.json").read_text())

    def test_setup_and_change(self):
        password = secrets.token_urlsafe(27)+"%Qz"
        for weak in ("123", "Passwort123456789!", "F0toSc4n!"*3, "a"*30, "kalter wintertag"):
            self.assertEqual(self.post("setup", code=self.code, password=weak, repeat=weak)[0], 400)
        self.assertEqual(self.post("setup", code=self.code, password=password, repeat="")[0], 400)
        status, _, header = self.post("setup", code=self.code, password=password, repeat=password)
        self.assertEqual(status, 200)
        for flag in ("__Host-borg=", "HttpOnly", "Secure", "Path=/", "SameSite=Strict"):
            self.assertIn(flag, header)
        cookie = header.split(";")[0]
        self.assertTrue(self.get(cookie)[1]["authenticated"])
        self.assertFalse(security.Access(self.root).pending)
        self.assertEqual(self.post("setup", code=self.code, password=password, repeat=password)[0], 401)
        raw = (self.root/"account.json").read_text()
        self.assertNotIn(password, raw)
        self.assertNotIn(self.code, raw)
        self.assertEqual(json.loads(raw)["method"], "scrypt-v1")
        for file in ("account.json","tls.json"):
            self.assertEqual((self.root/file).stat().st_mode & 0o777, 0o600)
        second = self.post("login", password=password)[2].split(";")[0]
        new = secrets.token_urlsafe(27)+"%Qz"
        self.assertEqual(self.post("password", cookie, current="bad", password=new, repeat=new)[0], 401)
        status, _, fresh = self.post("password", cookie, current=password, password=new, repeat=new)
        self.assertEqual(status, 200)
        for old in (second, cookie):
            self.assertFalse(self.get(old)[1]["authenticated"])
        self.assertEqual(self.post("login", password=password)[0], 401)
        self.assertEqual(self.post("login", password=new)[0], 200)
        fresh = fresh.split(";")[0]
        self.assertTrue(self.get(fresh)[1]["authenticated"])
        self.assertEqual(self.post("logout", fresh)[0], 200)
        self.assertFalse(self.get(fresh)[1]["authenticated"])

    def test_expiration_and_rate_limit(self):
        access = self.httpd.access
        for _ in range(5):
            self.assertEqual(self.post("setup", code="x")[0], 401)
        self.assertEqual(self.post("setup", code=self.code)[0], 429)
        access.failures.clear()
        access.record["expires"] = time.time()-1
        self.assertEqual(self.post("setup", code=self.code)[0], 401)
        now = time.monotonic()
        access.sessions.update(idle=(now, now-security.IDLE), old=(now-security.LIFETIME, now))
        access.sessions["view"] = (now-10, now-10)
        self.assertTrue(access.active("view", touch=False))
        self.assertEqual(access.sessions["view"][1], now-10)
        self.assertFalse(access.active("idle"))
        self.assertFalse(access.active("old"))
        token = security.provision(self.root, reset=True)
        self.assertNotEqual(token, self.code)
        self.assertFalse(security.Access(self.root).active("old"))

    def test_live_certificate(self):
        password, cookie = web_client.setup(self.host, self.ctx, self.code)
        path = self.root/"tls.json"
        old = path.read_bytes()
        authority, new = issued_certificate()
        new["current"] = password
        self.assertEqual(self.post("certificate", cookie, **dict(new, current="bad"))[0], 401)
        for change in (dict(host="wrong.example.org"), dict(key=tls.self_signed()["key"]),
                       dict(cert="bad"), dict(key="bad")):
            self.assertEqual(self.post("certificate", cookie, **dict(new, **change))[0], 400)
        with patch.object(tls, "datetime", wraps=tls.datetime) as clock:
            clock.now.return_value = tls.datetime.now(tls.UTC)+tls.timedelta(days=400)
            self.assertEqual(self.post("certificate", cookie, **new)[0], 400)
        self.assertEqual(path.read_bytes(), old)
        status, info, _ = self.post("certificate", cookie, **new)
        self.assertEqual(status, 200)
        self.assertNotIn("key", info)
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.get()
        self.ctx = ssl.create_default_context(cadata=authority)
        self.assertFalse(self.get(cookie)[1]["authenticated"])
        conn = http.client.HTTPSConnection(self.host, timeout=5, context=self.ctx)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/access", headers={"Host":new["host"]+":8787"})
        self.assertEqual(conn.getresponse().status, 200)
        with server.create_server(0, self.root) as restarted:
            self.assertEqual(restarted.certificate, info)
            self.assertFalse(restarted.access.pending)
        cookie = self.post("login", password=password)[2].split(";")[0]
        status, info, _ = self.post("certificate", cookie, mode="self", current=password)
        self.assertEqual(status, 200)
        self.assertEqual(info["mode"], "self")
        self.assertNotEqual(path.read_bytes(), old)
        self.assertEqual(tls.load(self.root)[1], info)

    def test_installer_and_recovery(self):
        def manage(action):
            output = io.StringIO()
            with patch.multiple(webctl.sys, argv=["webctl.py", action], stdin=io.StringIO(""),
                                stdout=output), patch.object(webctl.os, "umask"):
                webctl.main()
            return output.getvalue()

        with patch.object(security, "PRIVATE", self.root/"installer"):
            output = manage("init")
            code = output.split()[-1]
            self.assertIn("Einrichtungscode", output)
            self.assertIn("https://127.0.0.1:8787", output)
            fingerprint = tls.load(security.PRIVATE)[1]["fingerprint"]
            self.assertIn(fingerprint, output)
            self.assertNotIn(code, manage("init"))
            self.assertIn(fingerprint, manage("status"))
            self.assertNotIn(fingerprint, manage("self-signed"))
            new = manage("reset").split()[-1]
            self.assertNotEqual(code, new)
            access = security.Access(security.PRIVATE)
            with self.assertRaises(security.Rejected):
                access.verify(code)
            access.verify(new)

    def test_missing_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            with self.assertRaises(FileNotFoundError):
                server.create_server(0, path)
            self.assertIsNone(security.provision(path, legacy=self.code))
            with self.assertRaises(FileNotFoundError):
                server.create_server(0, path)
