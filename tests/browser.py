"""Optional Playwright test with temporary state. No contact with a live runner."""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import server
import state
import targets


def main(work, playwright):
    password = secrets.token_urlsafe(27)
    state.STATE = work
    state.JOURNAL = work / "journal"
    state.JOB = work / "job"
    state.PREFS = work / "settings"
    jobs.SOCKET = str(work / "unused.sock")
    http = server.create_server(0, password)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
    page = browser.new_page(locale="de-DE", http_credentials={"username": "borg", "password": password})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    page.goto(f"http://127.0.0.1:{http.server_port}")
    page.click('nav a[href="#sites"]')
    page.click("#addSite")
    page.fill("#siteName", "vault")
    page.select_option("#kind", "smb")
    page.fill("#address", "//nas/Team Daten")
    page.click("[data-pane=sources]")
    page.fill("#excludes", "*.tmp\nCache")
    page.click("[data-pane=plan]")
    page.select_option("#cadence", "weekdays")
    for day in (6, 7):
        page.check(f'#weekdays input[value="{day}"]')
    page.click("[data-pane=guard]")
    page.select_option("#restoreTest", "full")
    page.fill("#maxDrop", "25")
    page.click("[data-pane=retention]")
    page.check("#protect")
    assert page.is_disabled("#keepWeekly")
    page.uncheck("#protect")
    page.click("#saveSite")
    page.wait_for_selector(".sitebox")
    with page.expect_download() as download:
        page.click("#export")
    document = json.loads(download.value.path().read_bytes())
    profile = document["settings"]["sites"]["vault"]
    assert profile["days"] == [6, 7] and profile["excludes"] == ["*.tmp", "Cache"]
    assert profile["maxDrop"] == 25 and profile["restoreTest"] == "full"

    # Supply a registration and a synthetic dry-run result for the browser.
    # tests/actions.py exercises the actual socket and Borg implementation.
    record = dict(binding=targets.binding(profile), since=int(time.time()), pending=False)
    state.atomic(state.JOURNAL, dict(state.read_status(), repos=["vault"], inventory={"vault": record}))
    page.reload()

    def preview(route):
        req = route.request.post_data_json
        assert jobs.validate(req)[:2] == ("preview", "vault")
        assert req["rules"]["keepWeekly"] == 8
        response = dict(id="test", status="ok", action="preview", name="vault", end=int(time.time()),
                        preview=dict(kept=8, removed=1, archives=["full-test"]))
        state.atomic(state.JOB, response)
        route.fulfill(status=202, json=response)

    page.route("**/api/action", preview)
    page.click("[data-edit=vault]")
    for width in (320, 390, 700, 1024, 1360):
        page.set_viewport_size(dict(width=width, height=920))
        for pane in ("target", "sources", "plan", "storage", "guard", "retention"):
            page.click(f"[data-pane={pane}]")
            assert page.locator("#editor").evaluate("el=>el.scrollWidth<=el.clientWidth"), (width, pane)
    page.fill("#keepWeekly", "8")
    page.click("#previewRules")
    page.wait_for_selector('#retentionPreview:has-text("8 bleiben")')
    page.fill("#keepWeekly", "0")
    assert page.is_hidden("#retentionPreview")
    page.keyboard.press("Escape")
    assert state.preferences() == document["settings"]
    page.unroute("**/api/action", preview)
    now = int(time.time())
    changes = [dict(name="borgbackup", old="1.2.4", new="1.4.0")]
    plan = dict(changes=changes, blocked=False, deferred=0)
    catalog = dict(status="ready", time=now, expires=now+3600, id="a"*32,
                   installed=dict(borgbackup="1.2.4"), candidate="1.4.0", held=[],
                   plans=dict(tools=plan, system=plan), reboot=True)
    state.atomic(state.JOURNAL, dict(state.read_status(), packages=catalog))
    received = []

    def installation(route):
        req = route.request.post_data_json
        received.append(jobs.validate(req))
        job = dict(action="applyPackages", id="accepted", status="ok", end=now)
        state.atomic(state.JOB, job)
        route.fulfill(status=202, json=job)

    page.route("**/api/action", installation)
    page.click('nav a[href="#checks"]')
    page.wait_for_selector(".packages:has-text('1.4.0')")
    for width in (320, 1360):
        page.set_viewport_size(dict(width=width, height=920))
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.click("[data-package-scope=system]")
        assert page.is_disabled("#installPackages")
        assert "1.2.4" in page.inner_text(".package-list")
        page.keyboard.press("Escape")
    assert not received
    page.click("[data-package-scope=tools]")
    page.check("#approvePackages")
    page.click("#installPackages")
    page.wait_for_selector('#jobStatus:has-text("Paketinstallation")')
    assert received == [("applyPackages", "", "tools", "a"*32)]
    assert not errors, errors
    browser.close()
    http.shutdown()
    print("Browser OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        main(Path(folder), pw)
