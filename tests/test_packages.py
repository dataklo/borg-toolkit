"""Package tests never install software or access configured package sources."""
import fcntl
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import packages
import state
import supervise

SUMMARY = "1 upgraded, 0 newly installed, 0 to remove and 1 not upgraded."
PLAN = "Inst borgbackup [1.2.4] (1.4.0-1 Debian:stable [amd64])\n" + SUMMARY
EMPTY = "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded."


class PackageTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        patched = patch.multiple(state, STATE=self.root, JOURNAL=self.root/"journal", PREFS=self.root/"prefs")
        patched.start()
        self.addCleanup(patched.stop)
        self.calls = []
        self.after = False
        self.plan = PLAN
        commands = patch.object(packages, "command", side_effect=self.fake_apt)
        commands.start()
        self.addCleanup(commands.stop)

    def fake_apt(self, *args, install=False):
        self.calls.append(args)
        if args[0].endswith("dpkg-query"):
            version = "1.4.0-1" if self.after else "1.2.4"
            return "ii  borgbackup amd64 " + version + "\nhi  git amd64 2.4\nii  unrelated amd64 1.0\n"
        if args[0].endswith("apt-cache"):
            return "borgbackup:\n  Candidate: 1.4.0-1\n"
        if "--simulate" in args:
            return EMPTY if self.after else self.plan
        if install:
            self.after = True
            return ""
        self.assertEqual(args[-1], "update")
        return ""

    def test_api_accepts_only_confirmed_scopes(self):
        req = dict(action="applyPackages", confirm=True, scope="tools", plan="a"*32)
        self.assertEqual(jobs.validate(req), ("applyPackages", "", "tools", "a"*32))
        for change in (dict(confirm=False), dict(confirm=1), dict(scope="full-upgrade"),
                       dict(plan="-o..."), dict(name="nas"), dict(packages=["anything"])):
            with self.assertRaises(ValueError):
                jobs.validate(dict(req, **change))
        with self.assertRaises(ValueError):
            jobs.validate({"action": "packages", "path": "x"})
        for value in (True, -1, 31):
            with self.assertRaises(ValueError):
                state.validate(dict(packageDays=value))

    def test_removal_missing_output_and_borg_major(self):
        for text in ("", "Remv git\n"+PLAN, SUMMARY, PLAN.replace("0 to remove", "1 to remove")):
            with self.assertRaises(ValueError):
                packages.parse_plan(text)
        self.plan = PLAN.replace("1.4.0-1", "1:2.0.0-1")
        record = packages.check()
        for scope in packages.SCOPES:
            self.assertTrue(record["plans"][scope]["blocked"])
            with self.assertRaises(ValueError):
                packages.apply(scope, record["id"])
        self.assertFalse(self.after)

    def test_freshness_change_and_wrong_id(self):
        record = packages.check()
        with patch("time.time", return_value=record["expires"]), self.assertRaises(ValueError):
            packages.apply("tools", record["id"])
        with self.assertRaises(ValueError):
            packages.apply("tools", "b"*32)
        self.plan = PLAN.replace("1.4.0-1", "1.4.1-1")
        with self.assertRaises(ValueError):
            packages.apply("tools", record["id"])
        self.assertEqual(state.read_status()["packages"]["reason"], "changed")
        self.assertFalse(self.after)

    def test_apply_tools_keeps_holds_and_consumes_plan(self):
        record = packages.check()
        self.assertEqual(record["held"], ["git"])
        self.assertEqual(record["candidate"], "1.4.0-1")
        self.assertFalse(self.after)
        result = packages.apply("tools", record["id"])
        installs = [args for args in self.calls if "-y" in args]
        self.assertEqual(len(installs), 1)
        self.assertEqual(installs[0][-5:], ("--no-remove", "--only-upgrade", "install", "--", "borgbackup"))
        self.assertEqual(result["lastInstall"]["count"], 1)
        self.assertEqual(result["plans"]["tools"]["changes"], [])
        self.assertEqual(result["installed"]["borgbackup"], "1.4.0-1")
        with self.assertRaises(ValueError):
            packages.apply("tools", record["id"])

    def test_system_upgrade_and_failed_install(self):
        record = packages.check()
        packages.apply("system", record["id"])
        action, = [args for args in self.calls if "-y" in args]
        self.assertEqual(action[-2:], ("--no-remove", "upgrade"))
        self.after = False
        record = packages.check()

        def broken(*args, install=False):
            if install:
                raise subprocess.CalledProcessError(100, args)
            return self.fake_apt(*args)
        with patch.object(packages, "command", side_effect=broken), self.assertRaises(subprocess.CalledProcessError):
            packages.apply("tools", record["id"])
        self.assertEqual(state.read_status()["packages"]["reason"], "install")
        self.assertNotIn("id", state.read_status()["packages"])

    def test_no_false_success_if_installed_versions_differ(self):
        record = packages.check()
        with patch.object(packages, "installed_versions", return_value=({"borgbackup":"1.2.4", "git":"2.4"}, {"git"})), self.assertRaises(ValueError):
            packages.apply("tools", record["id"])
        self.assertTrue(self.after)
        self.assertEqual(state.read_status()["packages"]["reason"], "verify")

    def test_backup_lock_and_automatic_check_only(self):
        self.assertTrue(supervise.scheduled_packages())
        self.assertEqual(self.calls, [])
        state.atomic(state.PREFS, dict(packageDays=1))
        with (self.root/"backup.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertTrue(supervise.scheduled_packages())
            with patch("os.geteuid", return_value=0), self.assertRaises(BlockingIOError):
                packages.main("packages")
        self.assertEqual(self.calls, [])
        self.assertTrue(supervise.scheduled_packages())
        self.assertTrue(supervise.scheduled_packages())
        self.assertEqual(sum(call[-1] == "update" for call in self.calls), 1)
        self.assertFalse(self.after)
        self.assertGreater(state.read_status()["packages"]["expires"], time.time())

    def test_version_order_and_pinned_lookup(self):
        self.assertLess(supervise.version_key("2.0.0-rc.3"), supervise.version_key("2.0.0-rc.10"))
        self.assertLess(supervise.version_key("2.0.0-rc.10"), supervise.version_key("2.0.0"))
        with self.assertRaises(ValueError):
            supervise.version_key("2.0.0;command")
        (self.root/"web").mkdir()
        (self.root/"web"/"VERSION").write_text("2.0.0-rc.2")
        # Fetch via local Git only. This exercises the bare repo, version
        # comparison and checkout history without using host credentials.
        git = lambda *args: supervise.git(*args, directory=self.root)
        git("init", "-q", "-b", "main")
        git("config", "user.name", "Toolkit Test")
        git("config", "user.email", "test@example.invalid")
        git("add", "web/VERSION")
        git("commit", "-qm", "rc2")
        base = git("rev-parse", "HEAD")
        upstream = self.root/"upstream.git"
        git("clone", "-q", "--bare", str(self.root), str(upstream))
        git("remote", "add", "origin", str(upstream))
        (self.root/"web"/"VERSION").write_text("2.0.0-rc.3")
        git("commit", "-qam", "rc3")
        git("push", "-q", "origin", "main")
        archive = self.root/"archive"
        (archive/"web").mkdir(parents=True)
        (archive/"web"/"VERSION").write_text("2.0.0-rc.2")
        (archive/"REVISION").write_text(base)
        with patch.object(supervise, "UPSTREAM", str(upstream)), patch.dict("os.environ", TOOLKIT_GIT_SSH="0"):
            with patch.object(supervise, "ROOT", archive):
                result = supervise.version_check()
            self.assertEqual(result["versionStatus"], "available")
            self.assertEqual(result["status"], "available")
            self.assertEqual(result["latest"], "2.0.0-rc.3")
            with patch.object(supervise, "ROOT", self.root):
                result = supervise.version_check()
            self.assertEqual(result["status"], "current")
            self.assertEqual(result["versionStatus"], "current")
