"""Scheduling decisions and negative cases that must never appear as successes."""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import state
import supervise
import targets
import verify


class ResilienceTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        patched = patch.multiple(state, STATE=self.root, JOURNAL=self.root/"journal", PREFS=self.root/"prefs")
        patched.start()
        self.addCleanup(patched.stop)
        self.slot = int(datetime(2028, 1, 25, 2, 30).timestamp())
        self.inventory = {n: dict(pending=False, binding="", since=self.slot-1000000)
                          for n in ("nas", "cloud")}
        self.data = dict(runs=[], repos=list(self.inventory), inventory=self.inventory)

    def test_calendar_overlap_and_consumption(self):
        sites = dict(nas=dict(targets.DEFAULT, overlap="queue"), cloud=dict(targets.DEFAULT, overlap="skip"))
        state.atomic(state.PREFS, dict(sites=sites))
        with patch("time.time", return_value=self.slot-100):
            state.apply_event(self.data, "start", ("archive", "lz4", "2", "nas", "cloud"))
        with patch("time.time", return_value=self.slot+10):
            for name in sites:
                state.apply_event(self.data, "repo", (name,"ok","retained","local",""))
            state.apply_event(self.data, "finish", ("ok","complete"))
            checks = targets.status(self.data, sites, 26, self.slot+10)
            self.assertTrue(checks["nas"]["queued"])
            self.assertTrue(checks["cloud"]["skipped"])
            targets.plan(self.data, dict(sites=sites), self.root, "scheduled", "", "lz4", 26)
            self.assertEqual((self.root/"selected").read_text(), "nas\n")
            state.apply_event(self.data, "begin", (str(self.root),"scheduled","second","lz4","1","nas"))
            state.apply_event(self.data, "repo", ("nas","ok","retained","local",""))
            state.apply_event(self.data, "finish", ("scheduled","backup"))
            targets.plan(self.data, dict(sites=sites), self.root, "scheduled", "", "lz4", 26)
            self.assertEqual((self.root/"selected").read_text(), "")
        with patch("time.time", return_value=self.slot+86400):
            targets.plan(self.data, dict(sites=sites), self.root, "scheduled", "", "lz4", 26)
            self.assertEqual((self.root/"selected").read_text(), "nas\ncloud\n")

    def test_abandoned_run_preserves_completed_sibling(self):
        state.apply_event(self.data, "start", ("archive","lz4","2","nas","cloud"))
        state.apply_event(self.data, "repo", ("nas","ok","complete","local",""))
        state.apply_event(self.data, "recover", ())
        state.apply_event(self.data, "recover", ())
        self.assertIn("nas", self.data["lastByRepo"])
        self.assertEqual(self.data["attempts"], {"cloud":1})
        self.assertEqual(self.data["runs"][0]["status"], "interrupted")

    def test_restore_cadence(self):
        s = dict(targets.DEFAULT, restoreTest="sample", testDays=0)
        record = dict(mode="sample", status="ok", backup=100, time=101)
        self.assertFalse(supervise.due_test(record, s, 100, 200))
        self.assertTrue(supervise.due_test(record, s, 110, 200))
        self.assertFalse(supervise.due_test(record, dict(s, testDays=7), 110, 200))
        self.assertTrue(supervise.due_test(record, dict(s, testDays=7), 110, 101+7*86400))
        self.assertFalse(supervise.due_test(record, dict(s, restoreTest="off"), 110, 200))
        self.assertFalse(supervise.due_test(dict(record,status="error"), s, 110, 200))

    def test_failed_or_empty_restore_not_green(self):
        with patch.object(verify, "records", return_value=iter([])), self.assertRaises(ValueError):
            verify.choose("repo::archive", 1024)
        bad = dict(path="report", size=1, type="-", sha256="0"*64)
        def extract(*args, stdout, **kwargs):
            stdout.write(b"x")
        with patch("subprocess.check_output", return_value=b'{"archives":[{"name":"archive"}]}'), \
             patch.object(verify, "records", return_value=[bad]), patch("subprocess.run", side_effect=extract), \
             self.assertRaisesRegex(ValueError, "Prüfsumme"):
            verify.verify("repo", "sample", 1)

    def test_update_check_direction_and_offline(self):
        with patch.object(supervise,"ROOT",self.root):
            (self.root/"REVISION").write_text("a"*40)
            with patch.object(supervise,"git",return_value="a"*40):
                self.assertEqual(supervise.version_check()["status"],"current")
            for relation, expected in (("ahead","available"),("behind","local"),("diverged","diverged")):
                with patch.object(supervise,"git",return_value="b"*40), \
                     patch("urllib.request.urlopen",return_value=io.StringIO('{"status":"'+relation+'"}')):
                    self.assertEqual(supervise.version_check()["status"], expected)
            with patch.object(supervise,"git",side_effect=TimeoutError), redirect_stdout(io.StringIO()):
                self.assertFalse(supervise.update_check({},100))
                self.assertEqual(state.read_status()["update"]["status"],"error")

    def test_validation(self):
        for change in (dict(restoreTest="shell"),dict(overlap="parallel"),dict(checkpoint=0),
                       dict(sampleMiB=3000),dict(protect=True,keep=2),dict(monitor=0),dict(testDays=-1)):
            with self.assertRaises(ValueError):
                targets.validate({"nas":dict(targets.DEFAULT,**change)})
        for bad in [dict(monitorMinutes=-1),dict(updateDays=-1),dict(alerts=2)]:
            with self.assertRaises(ValueError):
                state.validate(bad)
        targets.validate({"nas":dict(targets.DEFAULT,kind="smb",address="//nas/Team Daten")})
        with self.assertRaises(ValueError):
            jobs.validate(dict(action="safetest",name="../root"))
        with self.assertRaises(ValueError):
            jobs.validate(dict(action="updates",url="http://example.org"))
