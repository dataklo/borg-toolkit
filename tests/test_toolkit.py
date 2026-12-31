"""Use an isolated main branch and real directory exchanges, never live units."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"web"))
import jobs
import state
import supervise
import toolkit


class ToolkitTest(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.root = home/"toolkit"
        self.repo = home/"upstream"
        for path in (self.repo, self.root):
            (path/"web").mkdir(parents=True)
        for setting in (patch.object(toolkit, "check_access", return_value=False),
                        patch.multiple(supervise, ROOT=self.root, UPSTREAM=str(self.repo)),
                        patch.object(toolkit, "ROOT", self.root),
                        patch.multiple(state, STATE=home, JOURNAL=home/"dashboard"),
                        patch.dict(os.environ, TOOLKIT_GIT_SSH="0")):
            setting.start()
            self.addCleanup(setting.stop)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.commit(4)
        for folder in (self.repo, self.root):
            (folder/"web/toolkit.py").touch()
            (folder/"web/UPDATE_V1").touch()
        self.base = self.commit(5)
        (self.root/"REVISION").write_text(self.base)
        (self.root/"web/VERSION").write_text("2.0.0-rc.5")
        self.other = self.commit(6)
        self.latest = self.commit(7)
        self.preview = dict(supervise.version_check(), time=int(time.time()))
        state.atomic(state.JOURNAL, dict(update=self.preview))

    def git(self, *args):
        return supervise.git(*args, directory=self.repo)

    def commit(self, number):
        (self.repo/"web/VERSION").write_text(f"2.0.0-rc.{number}")
        self.git("add", "web")
        self.git("commit", "-qm", str(number))
        return self.git("rev-parse", "HEAD")

    def test_select_and_offline_rollback(self):
        self.assertEqual([r["revision"] for r in self.preview["choices"]], [self.latest,self.other,self.base])
        with patch.object(toolkit, "activate"):
            toolkit.install(self.other, self.base)
            self.assertEqual(toolkit.identity(self.root), self.other)
            self.repo.rename(self.repo.with_name("offline"))
            toolkit.install(self.base, self.other)
            self.assertEqual(toolkit.identity(self.root), self.base)

    def test_failed_service(self):
        with patch.object(toolkit, "activate", side_effect=[RuntimeError(), None]) as start:
            with self.assertRaises(RuntimeError):
                toolkit.install(self.latest, self.base)
            self.assertEqual(start.call_count, 2)
        self.assertEqual(toolkit.identity(self.root), self.base)

    def test_stale_and_forged(self):
        for revision in ["0"*40, self.base, "../main"]:
            with self.assertRaises(ValueError):
                toolkit.install(revision, self.base)
        self.commit(8)
        with self.assertRaises(ValueError):
            toolkit.install(self.latest, self.base)
        state.atomic(state.JOURNAL, dict(update=dict(self.preview, time=0)))
        with self.assertRaises(ValueError):
            toolkit.install(self.other, self.base)
        request = dict(action="installToolkit", revision=self.latest, base=self.base, confirm=True)
        self.assertEqual(jobs.validate(request)[2:], (self.latest, self.base))
        for bad in (dict(confirm=False), dict(url="bad"), dict(revision="main"), dict(base=self.latest)):
            with self.assertRaises(ValueError):
                jobs.validate(dict(request, **bad))
