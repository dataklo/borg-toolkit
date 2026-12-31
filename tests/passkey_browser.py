"""Exercise the actual WebAuthn browser flow with a disposable virtual USB key."""
import os
import secrets
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import web_client
import security


def run(folder, pw):
    http, code, ctx = web_client.start(folder)
    host = f"localhost:{http.server_port}"
    password, _ = web_client.setup(host, ctx, code)
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"),
                                 args=["--ignore-certificate-errors"])
    page = browser.new_page()
    page.set_default_timeout(6000)
    dev = page.context.new_cdp_session(page)
    dev.send("WebAuthn.enable")
    dev.send("WebAuthn.addVirtualAuthenticator", {"options":dict(
        protocol="ctap2", transport="usb", hasResidentKey=False, hasUserVerification=False,
        automaticPresenceSimulation=True)})
    page.goto("https://"+host+"/access")

    def login():
        page.fill("#password", password)
        page.click("#submit")
        page.click('a[href="/access"]')
        page.wait_for_selector("#passkeys")

    login()
    page.click("#passkeys")
    page.fill("#current", password)
    page.fill("#keyName", "Test USB")
    page.click("#submit")
    page.wait_for_selector("button[data-index]")
    assert security.Access(folder).record["rp"] == "localhost"
    page.click("#back")
    page.click("#changePassword")
    page.fill("#current", password)
    password = secrets.token_urlsafe(27)+"%Qz"
    page.fill("#password", password)
    page.fill("#repeat", password)
    page.click("#submit")
    page.click("#logout")
    page.wait_for_selector("#password")
    status, data, cookie = web_client.post(host, ctx, "/api/login", dict(password=password))
    assert status == 200 and not cookie and "ticket" in data
    assert web_client.post(host, ctx, "/api/assertKey", dict(ticket=data["ticket"],credential={}))[0] == 400
    assert not http.access.sessions
    assert web_client.post("127.0.0.1:"+str(http.server_port), ctx, "/api/login",
                           dict(password=password))[0] == 400
    assert web_client.post(host, ctx, "/api/assertKey", dict(ticket=data["ticket"],credential={}))[0] == 400
    http.access = security.Access(folder)
    assert web_client.post(host, ctx, "/api/login", dict(password="wrong"))[0] == 401
    assert web_client.post(host, ctx, "/api/register", dict(current=password,name="x"))[0] == 401
    with page.expect_request("**/api/assertKey") as assertion:
        login()
    assert web_client.post(host, ctx, "/api/assertKey", assertion.value.post_data_json)[0] == 400
    page.click("#passkeys")
    page.fill("#current", password)
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("button[data-index]")
    page.wait_for_selector("button[data-index]", state="detached")
    assert security.Access(folder).record["method"] == "scrypt-v1"
    assert web_client.post(host, ctx, "/api/login", dict(password=password))[2]
    browser.close()
    http.shutdown()
    print("WebAuthn USB registration, password gate, assertion, replay rejection and removal OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        run(Path(work), pw)
