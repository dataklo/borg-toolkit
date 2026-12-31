"""Run with python3 -m unittest discover -s tests."""
import base64
import http.client
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import server
import state
import targets


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        patched = patch.multiple(state, STATE=root, JOB=root / "job", JOURNAL=root / "journal", PREFS=root / "settings")
        patched.start()
        self.addCleanup(patched.stop)
        password = secrets.token_urlsafe(27)
        self.auth = "Basic " + base64.b64encode(("borg:" + password).encode()).decode()
        self.server = server.create_server(0, password)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.host = "127.0.0.1:" + str(self.server.server_port)

    def call(self, path="/api/status", body=None, **headers):
        conn = http.client.HTTPConnection(self.host, timeout=3)
        default = {"Authorization": self.auth, "Content-Type": "application/json",
                   "Origin": "http://" + self.host, "X-Borg-Toolkit": "1"}
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body), {**default, **headers})
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        return response.status, raw

    def test_auth_and_paths(self):
        self.assertEqual(self.call("/", Authorization="")[0], 401)
        self.assertEqual(self.call(Host="example.org")[0], 403)
        for path in ["/../env", "/server.py", "/settings.json"]:
            self.assertEqual(self.call(path)[0], 404)
        for path in server.ASSETS:
            self.assertEqual(self.call(path)[0], 200)

    def test_separate_settings_and_stale_tabs(self):
        payload = {"settings": {"compression": "zstd,3", "jobs": 2, "hours": 24}, "previous": {}}
        save = "/api/settings"
        self.assertEqual(self.call(save, payload, Origin="http://example.org")[0], 403)
        self.assertEqual(self.call(save, payload)[0], 200)
        self.assertEqual(self.call(save, payload)[0], 409)
        self.assertEqual(state.preferences(), payload["settings"])
        self.assertEqual(self.call(save, dict(previous=payload["settings"], settings={}))[0], 200)
        self.assertEqual(state.preferences(), {})

    def test_all_jobs_and_timer(self):
        state.main("sync", "active", "1800000000", "zstd,3", "all", "26", "a", "b")
        state.main("check", "doctor", "ok")
        snap = state.snapshot()
        self.assertEqual(snap["timer"]["next"], 1800000000)
        self.assertEqual(snap["defaults"]["jobs"], "all")
        self.assertEqual(snap["checks"]["doctor"]["status"], "ok")
        state.main("sync", "inactive", "0", "zstd,3", "2", "26", "a")
        self.assertNotIn("checks", state.snapshot())
        self.assertEqual(self.call("/api/settings", dict(settings={"jobs": "all"}, previous={}))[0], 200)
        self.assertEqual(state.preferences(), {"jobs": "all"})

    def test_import_export_and_binding(self):
        profile = dict(targets.DEFAULT, kind="local", address="/srv/backup")
        settings = {"sites": {"archive":profile}, "load": 90, "stagger": 5}
        doc = {"format":server.FORMAT, "settings":settings}
        body = dict(previous={}, document=doc)
        self.assertEqual(self.call("/api/import",body)[0], 200)
        self.assertFalse(state.PREFS.exists())
        self.assertEqual(self.call("/api/import",dict(body, confirm=True))[0], 200)
        self.assertEqual(json.loads(self.call("/api/export")[1]), doc)
        self.assertEqual(self.call("/api/export", Authorization="")[0], 401)
        self.assertEqual(self.call("/api/import",body)[0], 409)
        self.assertEqual(self.call("/api/action", {"action":"backup"}, Origin="http://bad.local")[0], 403)
        self.assertEqual(self.call("/api/action", {"action":"shell"})[0], 400)
        data = state.read_status()
        data["inventory"] = {"archive":dict(binding=targets.binding(profile), pending=False, since=1)}
        state.atomic(state.JOURNAL,data)
        changed = dict(sites={"archive":dict(profile,address="/other")})
        self.assertEqual(self.call("/api/sites", dict(previous=settings,settings=changed))[0],400)
        self.assertEqual(self.call("/api/sites", dict(previous=settings,settings={}))[0],400)
        self.assertEqual(self.call("/api/settings", dict(previous=settings,settings={"jobs":2}))[0],200)
        self.assertEqual(state.preferences()["sites"],settings["sites"])
        self.assertEqual(self.call("/api/import",dict(previous=state.preferences(),document={"format":"bad"}))[0],400)

    def test_validation(self):
        for bad in [{"jobs": True}, {"jobs": "2"}, {"jobs": "ALL"}, {"jobs": 9}, {"hours": 0}, {"BORG_PASSPHRASE": "x"},
                    {"compression": "zstd,23"}, {"compression": "lz4\n"}, {"hours": 3.5}]:
            self.assertEqual(self.call("/api/settings", dict(settings=bad, previous={}))[0], 400)
        self.assertFalse(state.PREFS.exists())
        state.PREFS.symlink_to(state.JOURNAL)
        self.assertTrue(state.snapshot()["invalid"])
        state.PREFS.unlink()
        state.PREFS.write_text("{")
        self.assertEqual(self.call("/api/settings", dict(settings={"jobs":2}, previous={}))[0], 409)
        self.assertEqual(state.PREFS.read_text(), "{")

    def test_journal_whitelists_stats(self):
        state.main("sync", "unknown", "0", "zstd,19", "1", "26", "nas")
        state.main("start", "full-test", "lz4", "1", "nas")
        self.assertEqual(state.snapshot()["runs"][0]["status"], "interrupted")
        stats = state.STATE / "stats"
        stats.write_text(json.dumps({"repository":{"location":"not-for-web"},
                         "archive":{"command_line":["not-for-web"],
                                    "stats":{"original_size":321,"deduplicated_size":67,"nfiles":1}}}))
        state.main("repo", "nas", "ok", "complete", "local", str(stats))
        state.main("finish", "ok", "complete")
        code, raw = self.call()
        self.assertEqual(code, 200)
        self.assertNotIn(b"not-for-web", raw)
        self.assertEqual(json.loads(raw)["runs"][0]["repos"][0]["added"], 67)


if __name__ == "__main__":
    unittest.main()
