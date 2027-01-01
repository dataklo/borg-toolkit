"""Fresh disposable Ubuntu VM only. Read installer output privately via stdin."""
import os
import hashlib
import secrets
import subprocess
import http.client
import json
from pathlib import Path
import ssl
import sys
import tempfile
import time

if __name__ != "__main__" or sys.argv[1:] not in (["--disposable-vm"], ["--disposable-vm", "--lan"]):
    raise SystemExit("Only run in a disposable VM")

def report_failure(kind, error, trace):
    import traceback
    frames = " > ".join(f"{Path(frame.filename).name}:{frame.lineno}" for frame in traceback.extract_tb(trace))
    detail = str(error) if kind is PermissionError and str(error).startswith("Unsichere Dateirechte im Toolkit") else ""
    print(f"::error::{kind.__name__} in {frames} {detail}", flush=True)
    sys.__excepthook__(kind, error, trace)


sys.excepthook = report_failure
os.umask(0o022)
log = sys.stdin.read()
code, = [line.split()[-1] for line in log.splitlines() if line.startswith("Einrichtungscode (")]
root = Path("/opt/borg-toolkit")
sys.path.insert(0, str(root/"web"))
import web_client
import targets

host = "127.0.0.1:8787"
record = json.loads(Path("/var/lib/borg-toolkit-web/private/tls.json").read_bytes())
context = ssl.create_default_context(cadata=record["cert"])
if "--lan" in sys.argv:
    lan = "192.168.241.17:8787"
    conn = http.client.HTTPSConnection(lan, context=context, timeout=5,
                                       source_address=("192.168.242.18", 0))
    conn.request("GET", "/api/access")
    response = conn.getresponse()
    assert response.status == 200 and json.load(response)["setup"]
    conn.close()
    conn = http.client.HTTPSConnection(lan, context=context, timeout=3,
                                       source_address=("192.0.2.19", 0))
    try:
        conn.connect()
    except (TimeoutError, ConnectionResetError, ssl.SSLEOFError):
        pass
    else:
        raise AssertionError("Unexpected TLS connection from outside LAN")
    finally:
        conn.close()
    print("LAN HTTPS, IP SAN and non-LAN rejection OK")
import toolkit
assert toolkit.check_access() is True
toolkit.activate(True)
password, auth = web_client.setup(lan if "--lan" in sys.argv else host, context, code)


def read(path):
    conn = http.client.HTTPSConnection(host, timeout=5, context=context)
    conn.request("GET", "/api/"+path, headers={"Cookie":auth})
    response = conn.getresponse()
    assert response.status == 200, response.status
    data = json.load(response)
    conn.close()
    return data


def run(action, **args):
    status, job, _ = web_client.post(host, context, "/api/action", dict(action=action, **args), auth)
    assert status == 202, (status, job)
    for _ in range(120):
        time.sleep(0.5)
        result = read("job")
        assert result["id"] == job["id"]
        if result["status"] != "running":
            assert result["status"] == "ok", result
            return result
    raise TimeoutError(action)


initial = read("status")
assert initial["encryptedStorage"]
assert initial["webSetup"] and not initial["sources"] and not initial["repos"]
assert initial["timer"]["status"] != "active"
# Rehearse the root-only approval flow with the deployed directory owners,
# service locks, live TLS endpoint and encrypted filesystems.
phrase = secrets.token_urlsafe(32).encode()+b"\n"
control = root/"bin/configctl.sh"
web_root = Path("/var/lib/borg-toolkit-web")
subprocess.run([control, "export-web", "--passphrase-fd", "0"], input=phrase, check=True)
package = web_root/"download.btk"
digest = hashlib.sha256(package.read_bytes()).hexdigest()
subprocess.run([control, "check", package, "--passphrase-fd", "0"], input=phrase, check=True)
package.rename(web_root/"upload.btk")
subprocess.run([control, "import-web", digest, "--restore-access", "--passphrase-fd", "0"],
               input=phrase, check=True)
assert not (web_root/"upload.btk").exists()
assert toolkit.check_access() is False
status, _, header = web_client.post(host, context, "/api/login", dict(password=password))
assert status == 200
auth = header.split(";")[0]
assert read("status")["webSetup"]
print("LUKS, encrypted export, import and web access after restart OK")
folder = Path(tempfile.mkdtemp(dir="/srv"))
source = folder/"source"
source.mkdir()
test_file = source/"check.txt"
test_file.write_text("Backup and restore on Ubuntu\n")
# Exercise the packaged SMTP form handler without sending anything.
run("mailSave", current=password, previous="", config=dict(enabled=False, warnings=True,
    host="mail.invalid", port=587, mode="starttls", username="", password="",
    sender="from@example.org", recipients=["alert@example.org"]))
assert read("status")["mail"]["enabled"] is False
assert "password" not in read("status")["mail"]
run("sourceAdd", current=password, name="docs", kind="local", address=str(source))
destination = dict(kind="local", address=str(folder/"repository"), append=False)
settings = dict(sites={"local":dict(targets.DEFAULT, **destination)})
assert web_client.post(host, context, "/api/sites", dict(previous={}, settings=settings), auth)[0] == 200
run("targetAdd", current=password, name="local", **destination)
run("backup", name="local")
archive, = run("archives", name="local")["archives"]
relative = str(test_file).lstrip("/")
restored = run("restore", name="local", archive=archive, path=relative)
assert (Path(restored["destination"])/relative).read_bytes() == test_file.read_bytes()
print("Installed systemd services, login, backup and restore OK")

# This VM is discarded after the test. Exercise real service restarts against
# a private local history without giving the runner GitHub credentials.
import shutil
import state
import supervise

with tempfile.TemporaryDirectory() as work:
    repo = Path(work)/"origin"
    shutil.copytree(root, repo)
    (repo/"REVISION").unlink()
    def git(*args):
        return supervise.git(*args, directory=repo)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Toolkit CI")
    git("config", "user.email", "test@example.invalid")
    git("add", ".")
    git("commit", "-qm", "installed")
    base = git("rev-parse", "HEAD")
    (root/"REVISION").write_text(base+"\n")
    (repo/"web/VERSION").write_text("2.0.0-rc.9999\n")
    git("commit", "-qam", "test candidate")
    candidate = git("rev-parse", "HEAD")
    supervise.UPSTREAM = str(repo)
    assert supervise.update_check({}, int(time.time()))
    toolkit.install(candidate, base)
    assert toolkit.identity(root) == candidate
    repo.rename(repo.with_name("offline"))
    toolkit.install(base, candidate)
    assert toolkit.identity(root) == base
    status, _, header = web_client.post(host, context, "/api/login", dict(password=password))
    assert status == 200
    auth = header.split(";")[0]
    assert read("status")["targets"]["local"]["ready"]
    assert run("archives", name="local")["archives"] == [archive]
    print("Toolkit update and offline rollback with live services OK")

# Reproduce a settings file restored by root before the dashboard service exists.
import pwd
settings_path = Path("/var/lib/borg-toolkit-web/settings.json")
state.atomic(settings_path, state.preferences())
assert settings_path.stat().st_uid == 0
subprocess.run(["bash", str(root/"install-web.sh")], cwd=root, check=True,
               stdout=subprocess.DEVNULL)
web_uid = pwd.getpwnam("borg-web").pw_uid
assert settings_path.stat().st_uid == web_uid and settings_path.stat().st_mode & 0o777 == 0o600
subprocess.run(["runuser", "-u", "borg-web", "--", "/usr/bin/python3", "-c",
                "import sys; sys.path.insert(0, '/opt/borg-toolkit/web'); import state; state.atomic(state.PREFS, state.preferences())"],
               cwd=root, check=True)
assert settings_path.stat().st_uid == web_uid and settings_path.stat().st_mode & 0o777 == 0o600
print("Root-owned restored settings repaired on web install and writable by dashboard OK")
