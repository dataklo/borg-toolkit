"""Exercise the same HTTPS listener and session login used in production."""
import http.client
import json
import secrets
import ssl
import threading

import server
import security
import tls


def start(root):
    root.mkdir(exist_ok=True, mode=0o700)
    code = security.provision(root)
    record = tls.self_signed()
    tls.replace(root, record)
    httpd = server.create_server(0, root)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, code, ssl.create_default_context(cadata=record["cert"])


def post(host, context, path, values, cookie=""):
    conn = http.client.HTTPSConnection(host, timeout=5, context=context)
    conn.request("POST", path, json.dumps(values), {"Origin": "https://"+host,
                 "Content-Type": "application/json", "X-Borg-Toolkit": "1", "Cookie": cookie})
    response = conn.getresponse()
    result = response.status, json.load(response), response.getheader("Set-Cookie", "")
    conn.close()
    return result


def setup(host, context, code):
    password = secrets.token_urlsafe(27)+"%Qz"
    status, data, header = post(host, context, "/api/setup", dict(code=code, password=password, repeat=password))
    assert status == 200, data
    return password, header.split(";")[0]
