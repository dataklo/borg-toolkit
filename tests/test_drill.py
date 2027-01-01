import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import shutil
import sys
import secrets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"web"))
import drill
import sourcecheck
import jobs


class DrillTests(unittest.TestCase):
    def test_refuse_local_directory(self):
        with tempfile.TemporaryDirectory() as work, patch.object(drill, "MOUNT", work), patch.dict(os.environ, RESTORE_TEST_SOURCE="//nas/usb"):
            with self.assertRaises(ValueError):
                drill.volume()
            root = Path(work)
            (root/"link").symlink_to("/etc/hosts")
            self.assertFalse(sourcecheck.probe(root))
            (root/"entry").write_bytes(b"data")
            self.assertTrue(sourcecheck.probe(root))

    def test_rotation(self):
        rows = [dict(name="a.checkpoint", id="0"),dict(name="one",id="1"),dict(name="two",id="2")]
        tested = [dict(status="ok", archiveId="1", time=1)]
        self.assertEqual(drill.choose(rows, "", tested)["id"], "2")
        self.assertEqual(drill.choose(rows, "one", tested)["id"], "1")
        with self.assertRaises(ValueError):
            jobs.validate(dict(action="external", name="repo", archive="a.checkpoint"))

    @unittest.skipUnless(shutil.which("borg"), "Borg required")
    def test_real_borg_readback(self):
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, HOME=work, BORG_PASSPHRASE=secrets.token_hex(24)):
            root = Path(work)
            folder = root/"files"
            folder.mkdir()
            (folder/"text").write_bytes(b"123")
            (folder/"data").write_bytes(os.urandom(1100000))
            target = root/"target"
            target.mkdir()
            (target/"keep").touch()
            repo = str(root/"repo")
            subprocess.run(["borg","init","--encryption=repokey", repo], check=True)
            subprocess.run(["borg","create",repo+"::archive",folder], check=True)
            with patch.object(drill, "volume", side_effect=lambda: os.open(target, os.O_DIRECTORY)), patch.object(drill,"capacity"), patch.object(drill.state,"read_status",return_value={}):
                drill.main(repo, "test", "archive")
                self.assertEqual(list(target.iterdir()), [target/"keep"])
                with patch.object(drill,"digest",side_effect=[b"original",b"changed"]), self.assertRaises(ValueError):
                    drill.main(repo, "test", "archive")
                self.assertEqual(list(target.iterdir()), [target/"keep"])
