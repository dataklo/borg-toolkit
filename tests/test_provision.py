"""The root worker validates connection requests independently of the web server."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import provision
import state


class ProvisionTests(unittest.TestCase):
    def test_request_shape(self):
        request = dict(action="sourceAdd", kind="smb", address="//nas/My Files", name="first",
                       smb=dict(user="name", domain="", password="abc"))
        self.assertEqual(jobs.validate(request), ("sourceAdd", "first", "", ""))
        self.assertEqual(jobs.validate(dict(action="sshKey",kind="ssh",name="hetzner")),
                         ("sshKey", "hetzner", "", ""))
        self.assertEqual(jobs.validate(dict(action="targetRemove",name="hetzner")),
                         ("targetRemove", "hetzner", "", ""))
        for malformed in (dict(action="targetRemove",name="../etc"),
                          dict(action="targetRemove",name="ok",kind="local")):
            with self.assertRaises(ValueError):
                jobs.validate(malformed)
        for change in (dict(name="../env"), dict(address="//nas/.."), dict(smb={"user":"a"}),
                       dict(smb=dict(request["smb"], password="p\nusername=root")),
                       dict(kind="local"), dict(action="targetAdd"), dict(current="abc"),
                       dict(options="rw"), dict(action="sshKey"), dict(append=0)):
            with self.assertRaises(ValueError):
                jobs.validate(dict(request, **change))
        for kind in ("native", "s3", "ssh"):
            with self.assertRaises(ValueError):
                jobs.validate(dict(action="sourceAdd", kind=kind, address="", name="files"))

    def test_disabled_on_existing_installations(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(state, "CONFIG", Path(temp)):
            with self.assertRaises(provision.Invalid):
                provision.check(dict(action="sourceAdd", kind="local", address="/srv/data", name="local"))

    def test_local_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"link").symlink_to(root)
            for path in (root, root/"link", root/"link/file", root.parent/"outside",
                         Path("/mnt/repo/files"), Path("/etc"), Path("/")):
                with self.assertRaises(provision.Invalid):
                    provision.check_path(str(path), [root], True)
