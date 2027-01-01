"""Real SSH handshakes and SFTP append against an isolated in-process server."""
from pathlib import Path
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"web"))
import jobs
import rsyncnet
import provision
import state

try:
    import paramiko
except ImportError:
    paramiko = None

URL = "ssh://12345@ch-s011.rsync.net:22/./backup-server01"


class Enrollment(unittest.TestCase):
    def test_scoped(self):
        req = dict(action="targetAdd", name="first", kind="ssh", append=False, address=URL,
                   rsync=dict(password="test", fingerprint="SHA256:"+"a"*43, inspect=True))
        jobs.validate(req)
        for change in (dict(address=URL.replace(".net", ".net.example.org")), dict(action="sshKey"),
                       dict(rsync=dict(req["rsync"], inspect=1)), dict(rsync=dict(req["rsync"], password=""))):
            with self.assertRaises(ValueError):
                jobs.validate(dict(req, **change))
        with patch.object(provision, "invoke") as invoke, patch.object(rsyncnet, "enroll", return_value={"inspect":True}), tempfile.TemporaryDirectory() as tmp, patch.object(state, "CONFIG", Path(tmp)):
            self.assertTrue(provision.run(req)["sshKeys"]["inspect"])
            invoke.assert_not_called()

    @unittest.skipUnless(paramiko, "requires python3-paramiko")
    def test_handshake(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        key = root/"test"
        subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",key],check=True)
        host = paramiko.RSAKey.generate(2048)
        pin = rsyncnet.fingerprint(host.asbytes())
        entries = root/"authorized_keys"
        original = b"ssh-rsa "+host.get_base64().encode()+b" old"
        entries.write_bytes(original)
        attempts = []

        class Auth(paramiko.ServerInterface):
            def check_auth_password(self, user, password):
                attempts.append("password")
                if user=="12345" and password=="temporary":
                    return paramiko.AUTH_SUCCESSFUL
                return paramiko.AUTH_FAILED

            def check_auth_publickey(self, user, public):
                attempts.append("key")
                if public.get_base64().encode() in entries.read_bytes():
                    return paramiko.AUTH_SUCCESSFUL
                return paramiko.AUTH_FAILED

            def check_channel_request(self, kind, chanid):
                return paramiko.OPEN_SUCCEEDED

        class Files(paramiko.SFTPServerInterface):
            def open(self, path, flags, attr):
                if path != ".ssh/authorized_keys" or flags & os.O_TRUNC:
                    return paramiko.SFTP_PERMISSION_DENIED
                handle = paramiko.SFTPHandle(flags)
                if flags & os.O_APPEND:
                    handle.writefile = entries.open("ab")
                else:
                    handle.readfile = entries.open("rb")
                return handle

        def connect(address, timeout):
            left, right = socket.socketpair()
            server = paramiko.Transport(right)
            self.addCleanup(server.close)
            server.add_server_key(host)
            server.set_subsystem_handler("sftp",paramiko.SFTPServer,Files)
            server.start_server(event=threading.Event(),server=Auth())
            return left

        with patch.object(socket,"create_connection",connect):
            def enroll(inspect=False, fingerprint=pin):
                return rsyncnet.enroll(URL,key,dict(password="temporary",fingerprint=fingerprint,inspect=inspect))
            with self.assertRaises(rsyncnet.EnrollmentError):
                enroll(fingerprint="invalid")
            self.assertEqual(attempts, [])
            self.assertEqual(enroll(True)["others"], [pin])
            self.assertEqual(entries.read_bytes(),original)
            self.assertFalse(enroll()["reused"])
            self.assertTrue(enroll()["reused"])
            self.assertEqual(attempts, ["password","password","key","password","key"])
            self.assertTrue(entries.read_bytes().startswith(original+b"\n"))
            self.assertEqual(entries.read_bytes().count(b"ssh-ed25519 "),1)
            self.assertIn(host.get_base64(),(root/"test.known_hosts").read_text())
