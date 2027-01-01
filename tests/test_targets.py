from datetime import datetime
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import state
import targets


def when(text):
    return int(datetime.fromisoformat(text).timestamp())


class TargetTests(unittest.TestCase):
    def test_calendar(self):
        now = when("2028-02-28T15:00")
        monthly = dict(targets.DEFAULT, cadence="monthly", day=31, at="12:00")
        self.assertEqual(targets.slots(monthly, now),
                         (when("2028-01-31T12:00"), when("2028-02-29T12:00")))
        self.assertEqual(targets.slots(monthly, when("2027-02-28T13:00"))[0], when("2027-02-28T12:00"))
        sunday = dict(monthly, cadence="weekly", day=7)
        self.assertEqual(targets.slots(sunday, now)[1], when("2028-03-05T12:00"))
        self.assertEqual(targets.slots(dict(sunday, enabled=False), now), (None, None))
        self.assertEqual(targets.slots(dict(sunday, cadence="manual"), now), (None, None))

    def test_retry_limit_and_next_slot(self):
        slot = when("2027-08-03T02:30")
        data = dict(repos=["one"], inventory={"one": dict(binding="", since=slot-1, pending=False)},
                    failedByRepo={"one": slot+30}, attempts={"one": 1})
        site = dict(targets.DEFAULT, retries=2, delay=15, keep=1)
        with tempfile.TemporaryDirectory() as work:
            def plan(at):
                with patch("targets.time.time", return_value=at):
                    targets.plan(data, dict(sites={"one": site}), Path(work), "scheduled", "", "lz4", 26)
                    return (Path(work) / "selected").read_text().strip()
            self.assertEqual(plan(slot+900), "")
            self.assertEqual(plan(slot+930), "one")
            policy = (Path(work) / "one.policy").read_text()
            self.assertIn("attempt=2", policy)
            self.assertIn("keep=0", policy)
            data["attempts"]["one"] = 3
            self.assertEqual(plan(slot+3600), "")
            self.assertEqual(plan(slot+86400), "one")
            self.assertIn("attempt=1", (Path(work) / "one.policy").read_text())
            site["enabled"] = False
            self.assertEqual(plan(slot+86401), "")

    def test_capacity_growth_and_unknown(self):
        data = {}
        state.measure(data, "nas", 120000, 10**9, "")
        state.measure(data, "nas", 120003, 10**9, "")
        self.assertIsNone(state.usage(data["storage"]["nas"], 0)["growth"])
        state.measure(data, "nas", 206403, 2*10**9, "")
        entry = data["storage"]["nas"]
        self.assertEqual(state.usage(entry, 0)["source"], "unknown")
        info = state.usage(entry, 10)
        self.assertEqual((info["growth"], info["free"], info["days"]), (10**9, 8*10**9, 8))

    def test_reject_unsafe_input(self):
        for change in (dict(address="/srv/../etc"), dict(upload=99), dict(keep=1, append=True),
                       dict(capacity=-1), dict(delay=0), dict(retries=100), dict(chunks="unsafe"),
                       dict(sources=[".."]), dict(at="15:12"), dict(unknown=1),
                       dict(kind="ssh", address="ssh://user:password@host/backup"),
                       dict(kind="ssh", address="ssh://user@host:65536/./backup")):
            with self.assertRaises(ValueError):
                targets.validate({"a": {**targets.DEFAULT, "kind": "local", "address": "/test", **change}})
        for request in [dict(action="exec"), dict(action="backup", name="../x"),
                        dict(action="restore", name="a", archive="x", path="/etc"),
                        dict(action="restore", name="a", archive="x", path="test/../etc"),
                        dict(action="restore", name="a", archive="x", destination="/etc"),
                        dict(action="restore", name="a", archive="::x")]:
            with self.assertRaises(ValueError):
                jobs.validate(request)
        for settings in [dict(load=301), dict(stagger=-1), dict(load=True)]:
            with self.assertRaises(ValueError):
                state.validate(settings)

    def test_weekend_and_hourly(self):
        weekend = dict(targets.DEFAULT, cadence="weekdays", days=[6, 7], at="04:15")
        self.assertEqual(targets.slots(weekend, when("2028-02-28T15:00")),
                         (when("2028-02-27T04:15"), when("2028-03-04T04:15")))
        hourly = dict(weekend, cadence="hourly")
        self.assertEqual(targets.slots(hourly, when("2028-02-28T00:05")),
                         (when("2028-02-27T23:15"), when("2028-02-28T00:15")))

    def test_guardrails_and_input(self):
        import retention
        site = dict(targets.DEFAULT, keep=10, keepDaily=7, keepYearly=5, maxSizeDrop=90)
        self.assertEqual(retention.policy_args(site), ["--keep-last=10", "--keep-daily=7", "--keep-yearly=5"])
        self.assertFalse(retention.policy_args(dict(site, protect=True)))
        self.assertFalse(retention.policy_args(targets.DEFAULT))
        old = dict(files=10, size=1000)
        self.assertEqual(retention.compare(site, dict(nfiles=5, original_size=900), old), "drop")
        self.assertEqual(retention.compare(site, dict(nfiles=6, original_size=100), old), "shrink")
        self.assertEqual(retention.compare(site, dict(nfiles=6, original_size=101), old), "ok")
        for change in (dict(days=[1, 1]), dict(cadence="weekdays"), dict(days=[True]),
                       dict(maxDrop=101), dict(minFiles=-1), dict(keepDaily=1, protect=True),
                       dict(excludes=["*.log\n*"]), dict(excludes=["re:.*"]), dict(excludes=["../x"])):
            with self.assertRaises(ValueError):
                targets.validate({"a": dict(targets.DEFAULT, **change)})
        for bad in (dict(keep=1), {k: True for k in targets.RETENTION}, {k: -1 for k in targets.RETENTION}):
            with self.assertRaises(ValueError):
                jobs.validate(dict(name="a", action="preview", rules=bad))
        with self.assertRaises(ValueError):
            jobs.validate(dict(name="a", action="search", archive="x", path=" "))

    def test_bad_binding_does_not_block_others(self):
        data = dict(repos=["one", "two"], inventory={
            "one": dict(binding="changed", pending=False, since=0),
            "two": dict(binding="", pending=False, since=0)})
        with tempfile.TemporaryDirectory() as work:
            targets.plan(data, {}, Path(work), "manual", "", "lz4", 26)
            self.assertEqual((Path(work)/"blocked").read_text().strip(), "one")
            self.assertEqual((Path(work)/"selected").read_text().strip(), "two")
            with self.assertRaises(ValueError):
                targets.plan(data, {}, Path(work), "manual", "one", "lz4", 26)
