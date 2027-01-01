from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

WEB = Path(__file__).resolve().parents[1]/"web"
sys.path.insert(0,str(WEB))
import resources
import state
import targets


class ResourceTests(unittest.TestCase):
    def test_compression(self):
        for codec in ["none","lz4"]+[f"{prefix}zstd,{n}" for prefix in ("","auto,") for n in range(1,23)]:
            state.validate(dict(compression=codec,sites={"one":dict(targets.DEFAULT,compression=codec)}))
        for bad in ["auto","auto,lz4","auto,zstd,0","auto,zstd,23","auto,zstd,4\n","zstd,01"]:
            with self.assertRaises(ValueError):
                state.validate(dict(compression=bad))
        with tempfile.TemporaryDirectory() as work:
            prior = dict(targets.DEFAULT)
            prior.pop("network")
            prefs = state.validate(dict(sites={"one":prior}))
            targets.plan(dict(repos=["one"],inventory={"one":dict(binding="",pending=False,since=0)}),
                         prefs,Path(work),"manual","","auto,zstd,19",24)
            policy = (Path(work)/"one.policy").read_text()
            self.assertIn("compression=auto,zstd,19",policy)
            self.assertIn("params="+targets.CHUNKS["standard"],policy)

    def test_reject_invalid_settings(self):
        for invalid in [None,dict(cpu=True),dict(memory=101),dict(io="high"),dict(nice=20),
                        dict(available=float("nan")),dict(reserve=-1),dict(interval=0),dict(events=["bad"]),
                        dict(rate=-10),dict(unit="kilobytes"),dict(windows=[{}]),dict(arbitrary=True)]:
            with self.assertRaises(ValueError):
                state.validate(dict(resources=invalid))

    def test_windows(self):
        night=dict(days=[5],start="18:00",end="08:00",rate=70,unit="Mbit/s",pause=False)
        r=resources.validate(dict(rate=50,windows=[night]))
        def when(day,hour):
            return resources.bandwidth(r,datetime(2026,1,day,hour))
        self.assertEqual(when(2,17),(6250000,False))
        self.assertEqual(when(2,18),(8750000,False))
        self.assertEqual(when(3,7),(8750000,False))
        self.assertEqual(when(3,8),(6250000,False))
        self.assertEqual(when(3,21),(6250000,False))
        night.update(rate=1.5,unit="MiB/s",pause=True)
        self.assertEqual(when(2,19),(1572864,True))
        for invalid in (dict(days=[]),dict(start="24:00"),dict(days=[True]),dict(end="18:00")):
            with self.assertRaises(ValueError):
                resources.validate(dict(windows=[dict(night,**invalid)]))

    def test_cgroup_and_pressure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"self").mkdir()
            (root/"self/cgroup").write_text("0::/slice/worker")
            (root/"meminfo").write_text("MemTotal: 16000000 kB\nMemAvailable: 10000000 kB\n")
            folder=root/"groups/slice"
            folder.mkdir(parents=True)
            (folder/"memory.max").write_text("4000000000")
            (folder/"memory.current").write_text("3000000000")
            ram=resources.memory(root,root/"groups")
            self.assertEqual((ram["available"],ram["percent"]),(10**9,75))
            sample=dict(cpu=91,ram=ram)
            r=resources.validate(dict(cpu=90,available=.75,reserve=.5))
            self.assertEqual(resources.pressure(r,sample,0),"")
            self.assertEqual(resources.pressure(r,sample,1),"ram")
            self.assertEqual(resources.pressure(dict(r,reserve=0),sample,1),"cpu")
            self.assertEqual(resources.pressure(dict(r,memory=75),sample,0),"ram")

    def test_alert_transitions(self):
        history={}
        config=resources.validate(dict(cpu=80,warnRam=90,cooldown=300,sustained=60,
                                       events=["cpu","ram","recovery","timeout"]))
        def alert(now,cpu=95,ram=40,event=""):
            return list(resources.events(config,history,dict(cpu=cpu,ram=dict(percent=ram,available=1)),now,event))
        self.assertFalse(alert(0))
        self.assertEqual(len(alert(60)),1)
        self.assertFalse(alert(61))
        self.assertEqual(len(alert(62,ram=95)),1)
        self.assertEqual(len(alert(64,cpu=10)),2)
        self.assertFalse(alert(65,cpu=10))
        self.assertEqual(len(alert(80,event="timeout")),1)
        self.assertFalse(alert(81,event="timeout"))
        self.assertFalse(alert(82,event="control"))

    def test_parallel_transport_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            resources.freeze(Path(tmp),dict(rate=1,unit="MiB/s"))
            payload=b"x"*524288
            def transfer(_):
                return subprocess.run([sys.executable,WEB/"ssh_pacing.py",tmp,"cat"],input=payload,
                                      capture_output=True,timeout=10,check=True).stdout
            start=time.monotonic()
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(list(pool.map(transfer,range(2))),[payload,payload])
            # Independent per-worker limits would complete in ~0.5 s.
            self.assertGreaterEqual(time.monotonic()-start,.99)
            self.assertEqual((Path(tmp)/"upload.clock").stat().st_size,8)
