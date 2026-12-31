"""Exercise the actual HTTP service and socket runner against the local test repositories."""
import base64
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, "web")
import jobs
import server
import state

password = secrets.token_urlsafe(27)
auth = "Basic " + base64.b64encode(("borg:" + password).encode()).decode()
httpd = server.create_server(0, password)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
host = "127.0.0.1:" + str(httpd.server_port)
jobs.SOCKET = str(state.STATE / "runner.sock")
listener = socket.socket(socket.AF_UNIX)
listener.bind(jobs.SOCKET)
listener.listen(2)
listener.settimeout(10)


def serve():
    while True:
        try:
            channel, _ = listener.accept()
        except TimeoutError:
            return
        with channel:
            subprocess.run([sys.executable, "web/runner.py"], stdin=channel, stdout=channel, check=True)


threading.Thread(target=serve, daemon=True).start()


def call(action, **args):
    conn = http.client.HTTPConnection(host, timeout=10)
    headers = {"Authorization": auth, "Content-Type": "application/json",
               "Origin": "http://" + host, "X-Borg-Toolkit": "1"}
    conn.request("POST", "/api/action", json.dumps(dict(action=action, **args)), headers)
    res = conn.getresponse()
    job = json.load(res)
    assert res.status == 202, job
    for _ in range(600):
        time.sleep(0.1)
        result = state.read_job()
        if job["id"] == result["id"] and result["status"] != "running":
            assert result["status"] == "ok", result
            return result
    raise AssertionError("Timeout " + action)


call("backup", name="daily")
rules = dict(keep=1, keepDaily=0, keepWeekly=0, keepMonthly=0, keepYearly=0)
preview = call("preview", name="daily", rules=rules)["preview"]
assert preview["kept"] == preview["removed"] == len(preview["archives"]) == 1, preview
assert "preview" not in state.snapshot()["job"]
assert len(call("archives", name="daily")["archives"]) == 2
assert call("preview", name="monthly", rules=rules)["preview"]["protected"]
call("capacity")
call("monitor")
call("safetest",name="monthly")
assert state.snapshot()["reachability"]["repo"] == {"daily":"ok","monthly":"ok"}
assert state.snapshot()["restoreTests"]["monthly"]["size"] == 7
assert state.snapshot()["storage"]["daily"]["total"] > 0
assert state.snapshot()["storage"]["monthly"]["total"] == 10**11
archive = call("archives", name="monthly")["archives"][0]
args = dict(name="monthly", archive=archive)
parent = os.environ["HOME"].lstrip("/")
entries = call("browse", path=parent, **args)["items"]
assert {x["name"] for x in entries if x["directory"]} == {"text", "photos"}, entries
file = parent + "/text/report"
assert call("search", path="RePorT", **args)["items"] == [dict(name=file, directory=False, size=7)]
call("dryrun", path=file, **args)
dest = Path(call("restore", path=file, **args)["destination"])
assert (dest / file).read_text().strip() == "report"
assert not (dest / parent / "photos").exists()
httpd.shutdown()
print("Job API OK")
