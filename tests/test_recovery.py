"""Offline disaster recovery, including refusal and rollback cases."""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"web"))
import bundle
import protection
import recovery
import security
import state
import tls


@contextmanager
def host(root):
    web = root/"dashboard"
    roots = {"web": web, "config": root/"config", "keys": root/"state/keys", "history": root/"state"}
    with ExitStack() as stack:
        stack.enter_context(patch.multiple(recovery, ROOTS=roots, WEB=web, SYSTEM=False))
        stack.enter_context(patch.multiple(state, CONFIG=roots["config"], STATE=root/"state",
                                          JOURNAL=root/"state/dashboard.json", PREFS=web/"settings.json"))
        for directory in roots.values():
            directory.mkdir(parents=True, exist_ok=True)
        yield roots


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.password = secrets.token_bytes(32)
        self.secret = secrets.token_hex(32).encode()
        self.files = {"config/env": (b"BORG_PASSPHRASE="+self.secret, False)}

    def test_roundtrip(self):
        with host(self.work/"old") as roots:
            private = roots["web"]/"private"
            private.mkdir()
            account = security.password_record(secrets.token_hex(32))
            state.atomic(private/"account.json", account)
            tls.replace(private, tls.self_signed())
            state.atomic(state.JOURNAL, {"lastGood": {"nas": {"files": 100}}, "runs": [{"test": True}]})
            state.atomic(state.PREFS, {"compression": "zstd,4"})
            for name in ("config/creds/nas.cred", "config/hooks/pre.d/run.sh", "config/ssh-keys/id",
                         "config/smtp.json", "config/web-setup.enabled", "config/sources.d/nas.conf",
                         "config/rclone.conf", "keys/nas.key"):
                self.files[name] = self.secret, "/hooks/" in name
            for name, (payload, executable) in self.files.items():
                group, leaf = name.split("/", 1)
                path = roots[group]/leaf
                path.parent.mkdir(parents=True, exist_ok=True)
                recovery.write_new(path, payload, executable=executable)
            files, timers = recovery.gather(None)
            blob = bundle.seal(files, timers, self.password)
            self.assertNotIn(self.secret, blob)
            self.assertNotIn(b"account.json", blob)
        with host(self.work/"new") as roots:
            recovered, timers = bundle.unseal(blob, self.password)
            recovery.restore(recovered, timers, True)
            self.assertEqual(security.Access(roots["web"]/"private").record, account)
            tls.load(roots["web"]/"private")
            self.assertEqual(state.preferences(), {"compression": "zstd,4"})
            self.assertEqual(state.read_status()["lastGood"]["nas"]["files"], 100)
            self.assertFalse(state.read_status()["runs"])
            for name, (raw, executable) in self.files.items():
                group, leaf = name.split("/", 1)
                path = roots[group]/leaf
                self.assertEqual(path.read_bytes(), raw)
                self.assertEqual(path.stat().st_mode & 0o777, 0o700 if executable else 0o600)
            with self.assertRaises(ValueError):
                recovery.restore(recovered, timers, True)

    def test_tamper_and_wrong_password(self):
        blob = bundle.seal(self.files, [], self.password)
        with self.assertRaises(ValueError):
            bundle.unseal(blob, b"wrong")
        with self.assertRaises(ValueError):
            bundle.unseal(blob[:-1] + bytes([blob[-1] ^ 1]), self.password)
        with self.assertRaises(ValueError):
            bundle.unseal(b"not an archive", self.password)

    def test_invalid_entries(self):
        for name in ("config/../env", "/etc/shadow", "keys/..", "config/hooks/pre.d/../bad",
                     "web/private/token", "web/../../tmp", "keys/.previous"):
            with self.assertRaises(ValueError):
                bundle.validate({**self.files, name: (b"", False)}, [])
        with self.assertRaises(ValueError):
            bundle.validate({**self.files, "web/settings.json": (b'{"jobs":-1}', False)}, [])
        with host(self.work) as roots:
            (roots["web"]/"private").symlink_to(self.work)
            with self.assertRaises(OSError):
                bundle.read_file(roots["web"], "private/account.json")
            (roots["keys"]/"link").symlink_to("/etc/hosts")
            with self.assertRaises(OSError):
                bundle.read_file(roots["keys"], "link")

    def test_restore_keeps_fresh_access_and_rolls_back(self):
        with host(self.work) as roots:
            env = state.CONFIG/"env"
            env.write_text("fresh")
            private = roots["web"]/"private"
            private.mkdir()
            code = security.provision(private)
            current = (private/"account.json").read_bytes()
            files = {**self.files, "web/settings.json": (b'{"jobs":2}', False),
                     "web/private/account.json": (json.dumps(security.password_record(code)).encode(), False)}
            rename = Path.rename

            def fail(path, dest):
                if dest == state.PREFS:
                    raise OSError("disk full")
                return rename(path, dest)

            with patch.object(Path, "rename", fail), self.assertRaises(OSError):
                recovery.restore(files, [], False)
            self.assertEqual(env.read_text(), "fresh")
            self.assertEqual(list(state.CONFIG.iterdir()), [env])
            recovery.restore(files, [], False)
            self.assertEqual(current, (private/"account.json").read_bytes())
            self.assertEqual(state.preferences(), {"jobs": 2})

    def test_all_storage_legs_must_be_protected(self):
        disk = self.work/"slaves"
        (disk/"dm-1/dm").mkdir(parents=True)
        (disk/"dm-1/dm/uuid").write_text("CRYPT-LUKS2-abc")
        self.assertTrue(protection.protected_stack(self.work))
        (disk/"unprotected").mkdir()
        self.assertFalse(protection.protected_stack(self.work))
        with patch.object(protection, "encrypted", return_value=False), self.assertRaises(ValueError):
            protection.require([self.work])

    def test_changed_bootstrap_env_is_never_overwritten(self):
        with host(self.work), patch.object(recovery, "SYSTEM", True):
            env = state.CONFIG/"env"
            env.write_text("custom")
            (state.STATE/"fresh-env.sha256").write_text("0"*64+"  env")
            with self.assertRaisesRegex(ValueError, "Neuinstallation"):
                recovery.fresh()
            self.assertEqual(env.read_text(), "custom")

    def test_external_credentials_cannot_be_silently_omitted(self):
        for field in (b"CREDENTIALS=/root/share", b"SSH_KEY_PATH=/root/id", b"RCLONE_REMOTE=remote:repo"):
            with self.assertRaises(ValueError):
                recovery.validate_links({"config/repos.d/test.conf": (field, False)}, state.CONFIG)
