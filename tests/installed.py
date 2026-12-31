"""Fresh disposable Ubuntu VM only. Read installer output privately via stdin."""
import http.client
import json
from pathlib import Path
import ssl
import sys
import tempfile
import time

if __name__ != "__main__" or sys.argv[1:] != ["--disposable-vm"]:
    raise SystemExit("Only run in a disposable VM")

log = sys.stdin.read()
code, = [line.split()[-1] for line in log.splitlines() if line.startswith("Einrichtungscode (")]
root = Path("/opt/borg-toolkit")
sys.path.insert(0, str(root/"web"))
import web_client
import targets

host = "127.0.0.1:8787"
record = json.loads(Path("/var/lib/borg-toolkit-web/private/tls.json").read_bytes())
context = ssl.create_default_context(cadata=record["cert"])
password, auth = web_client.setup(host, context, code)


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
assert initial["webSetup"] and not initial["sources"] and not initial["repos"]
assert initial["timer"]["status"] != "active"
folder = Path(tempfile.mkdtemp(dir="/srv"))
source = folder/"source"
source.mkdir()
test_file = source/"check.txt"
test_file.write_text("Backup and restore on Ubuntu\n")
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
