"""Exercise the actual HTTPS service and socket runner against the local test repositories."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, "web")
import jobs
import web_client
import state
import targets
import secrets

httpd, code, context = web_client.start(state.PREFS.parent/"private")
host = "127.0.0.1:" + str(httpd.server_port)
password, auth = web_client.setup(host, context, code)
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


def call(action, expect="ok", **args):
    conn = http.client.HTTPSConnection(host, timeout=10, context=context)
    headers = {"Cookie": auth, "Content-Type": "application/json",
               "Origin": "https://" + host, "X-Borg-Toolkit": "1"}
    conn.request("POST", "/api/action", json.dumps(dict(action=action, **args)), headers)
    res = conn.getresponse()
    job = json.load(res)
    assert res.status == 202, job
    for _ in range(600):
        time.sleep(0.1)
        result = state.read_job()
        if job["id"] == result["id"] and result["status"] != "running":
            assert result["status"] == expect, result
            return result
    raise AssertionError("Timeout " + action)


def first_backup():
    home = Path(os.environ["HOME"])
    source = dict(action="sourceAdd", kind="local", name="first", address=str(home/"text"))
    endpoint = "/api/action"
    assert web_client.post(host, context, endpoint, source, auth)[0] == 401
    assert web_client.post(host, context, endpoint, dict(source, current=password), auth)[0] == 409
    flag = state.CONFIG/"web-setup.enabled"
    flag.write_text(str(home))
    flag.chmod(0o666)
    assert web_client.post(host, context, endpoint, dict(source, current=password), auth)[0] == 409
    flag.chmod(0o600)
    import fcntl
    with (state.STATE/"backup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        call(**source, current=password)
    assert state.snapshot()["webSetup"] and "first" in state.snapshot()["sources"]
    dest = dict(kind="local", address=str(home/"new-repository"), append=False)
    remote = dict(kind="ssh", address="ssh://user@host.invalid/./test", append=True)
    prefs = state.preferences()
    updated = dict(prefs, sites=dict(prefs.get("sites", {}),
                   fresh=dict(targets.DEFAULT, **dest, sources=["first"], cadence="manual"),
                   **{"remote.one":dict(targets.DEFAULT, **remote, cadence="manual")}))
    assert web_client.post(host, context, "/api/sites", dict(previous=prefs, settings=updated), auth)[0] == 200
    mismatch = dict(dest, action="targetAdd", name="fresh", current=password, append=True)
    assert web_client.post(host, context, endpoint, mismatch, auth)[0] == 409
    with (state.STATE/"backup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        call("targetAdd", name="fresh", current=password, **dest)
    assert state.snapshot()["targets"]["fresh"]["ready"]
    assert (state.STATE/"keys/fresh.key").is_file()
    call("backup", name="fresh")
    archive, = call("archives", name="fresh")["archives"]
    call("integrity", name="fresh")
    assert state.read_status()["integrity"]["fresh"][-1]["status"] == "ok"
    call("external", name="fresh", archive=archive, expect="error")
    assert state.read_status()["external"]["fresh"][-1]["status"] == "error"
    report = str(home/"text/report").lstrip("/")
    restored = call("restore", name="fresh", archive=archive, path=report)
    assert (Path(restored["destination"])/report).read_text().strip() == "report"
    public = call("sshKey", name="remote.one", current=password, **remote)["publicKey"]
    assert public.startswith("ssh-ed25519 ") and "publicKey" not in state.snapshot()["job"]
    empty = home/"empty"
    empty.mkdir()
    failed = call("sourceAdd", kind="local", name="empty", address=str(empty), current=password, expect="error")
    assert "leer" in failed["message"] and not (state.CONFIG/"sources.d/empty.conf").exists()
    # Invalid remote must never be published.
    secret = secrets.token_urlsafe(27)
    call("sourceAdd", kind="smb", name="nas", address="//host.invalid/Test Daten", expect="error",
         current=password, smb=dict(user="backup", domain="", password=secret))
    cred = state.CONFIG/"creds/nas.cred"
    assert not cred.exists() and not (state.CONFIG/"sources.d/nas.conf").exists()
    smtp = dict(enabled=False, warnings=True, host="smtp.invalid", port=587, mode="starttls",
                sender="sender@example.org", recipients=["first@example.org", "other@example.org"],
                username="user", password=secret)
    config = dict(action="mailSave", previous="", config=smtp)
    assert web_client.post(host, context, endpoint, config, auth)[0] == 401
    call(**config, current=password)
    assert state.snapshot()["mail"]["recipients"] == smtp["recipients"]
    assert secret in (state.CONFIG/"smtp.json").read_text()
    for path in (state.JOB, state.JOURNAL, state.PREFS):
        assert secret not in path.read_text() and password not in path.read_text()


if "--setup" in sys.argv:
    first_backup()
    fresh_repo=state.CONFIG/"repos.d/fresh.conf"
    assert fresh_repo.is_file()
    call("targetRemove", name="fresh", current=password)
    assert not fresh_repo.exists()
    assert (Path(os.environ["HOME"])/"new-repository"/"config").is_file()
    httpd.shutdown()
    print("Web setup OK")
    sys.exit(0)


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
