"""Optional Playwright test with temporary state. No contact with a live runner."""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
import jobs
import web_client
import state
import targets
import tls


def main(work, playwright):
    password = secrets.token_urlsafe(27)+"%Qz"
    state.STATE = work
    state.JOURNAL = work / "journal"
    state.JOB = work / "job"
    state.PREFS = work / "settings"
    state.atomic(state.JOURNAL, dict(state.read_status(), webSetup=True))
    jobs.SOCKET = str(work / "unused.sock")
    http, code, _ = web_client.start(work/"private")
    browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
    page = browser.new_page(locale="de-DE", ignore_https_errors=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    page.goto(f"https://127.0.0.1:{http.server_port}")
    page.wait_for_selector("#code")
    for width in (320, 390, 750, 1360):
        page.set_viewport_size(dict(width=width, height=920))
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    if os.getenv("BORG_TEST_SHOTS"):
        page.screenshot(path=os.environ["BORG_TEST_SHOTS"]+"/einrichtung.png")
    page.fill("#code", code)
    page.fill("#password", "Passwort123456789!")
    page.fill("#repeat", "Passwort123456789!")
    assert page.is_disabled("#submit")
    page.fill("#password", password)
    page.fill("#repeat", password)
    page.click("#submit")
    page.wait_for_selector(".choice")
    if os.getenv("BORG_TEST_SHOTS"):
        page.screenshot(path=os.environ["BORG_TEST_SHOTS"]+"/zertifikat.png")
    page.click("#submit")
    page.click("#firstSource")
    page.wait_for_selector("#sourceForm")
    page.select_option("#sourceKind", "smb")
    page.wait_for_selector("#smbPassword")
    assert page.get_attribute("#sourceGuide a", "href").endswith("HILFE.md#smb")
    assert page.is_visible("#approvePassword")
    page.fill("#sourceName", "nas-source")
    page.fill("#sourcePath", "//nas/Daten")
    page.fill("#smbUser", "readonly")
    page.fill("#smbPassword", "source-test-secret")
    page.fill("#approvePassword", password)
    page.route("**/api/action", lambda route: route.fulfill(status=409,json={"error":"Test"}), times=1)
    with page.expect_request("**/api/action") as sent:
        page.click("#sourceForm button.primary")
    req = sent.value.post_data_json
    assert req.pop("current")==password and req["smb"]==dict(user="readonly", domain="", password="source-test-secret")
    assert jobs.validate(req)[:2]==("sourceAdd","nas-source")
    page.wait_for_selector("#siteError:visible")
    page.select_option("#sourceKind", "local")
    assert not page.locator("#smbPassword").count()
    page.keyboard.press("Escape")
    page.click("#logout")
    page.wait_for_selector("#password")
    assert not page.locator("#code").count()
    page.fill("#password", password)
    page.click("#submit")
    page.click('nav a[href="#sites"]')
    page.click("#addSite")
    page.fill("#siteName", "hetzner")
    assert page.is_hidden("#sshProvider")
    page.select_option("#kind", "ssh")
    assert page.input_value("#sshProvider") == "custom"
    assert page.is_hidden("#sshFields") and page.is_editable("#address")
    page.fill("#address", "ssh://u123@u123.your-storagebox.de:23/./")
    page.select_option("#sshProvider", "hetzner")
    assert page.input_value("#address") == "ssh://u769126@u769126.your-storagebox.de:23/./borg/borg-toolkit/repo"
    assert not page.is_editable("#address")
    page.fill("#sshUser", "u123")
    assert page.input_value("#sshHost") == "u123.your-storagebox.de"
    page.fill("#sshPath", "./borg/helsinki")
    page.fill("#sshPort", "65536")
    assert not page.locator("#siteForm").evaluate("form=>form.checkValidity()")
    page.fill("#sshPort", "23")
    page.select_option("#sshProvider", "rsync")
    help_link = page.locator("#targetHelp a")
    assert help_link.get_attribute("href") == "https://github.com/dataklo/borg-toolkit/blob/main/docs/HILFE.md#rsyncnet"
    assert help_link.get_attribute("target") == "_blank" and "noreferrer" in help_link.get_attribute("rel")
    page.fill("#sshUser", "12345")
    assert not page.input_value("#sshHost")
    assert "borg14" in page.inner_text("#addressHelp")
    page.locator("#sshUser").evaluate("""el=>{
        const clipboardData=new DataTransfer();
        clipboardData.setData("text/plain","12345@ch-s011.rsync.net:backup-server01");
        el.dispatchEvent(new ClipboardEvent("paste",{clipboardData,cancelable:true}));
    }""")
    assert page.input_value("#sshUser") == "12345"
    assert page.input_value("#address") == "ssh://12345@ch-s011.rsync.net:22/./backup-server01"
    assert page.locator("#sshFields").evaluate("el=>Array.from(el.elements).every(x=>x.checkValidity())")
    page.fill("#sshHost", "ch-s011.rsync.net.example.org")
    assert not page.locator("#sshHost").evaluate("el=>el.checkValidity()")
    page.fill("#sshHost", "de01.rsync.net")
    page.fill("#sshUser", "12346")
    page.fill("#sshPath", "borg/test")
    assert page.input_value("#address") == "ssh://12346@de01.rsync.net:22/./borg/test"
    page.select_option("#sshProvider", "hetzner")
    assert page.input_value("#sshPath") == "./borg/helsinki"
    assert help_link.get_attribute("href").endswith("#hetzner")
    for width in (320, 1360):
        page.set_viewport_size(dict(width=width, height=920))
        assert page.locator("#editor").evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.fill("#location", "Nürnberg")
    def ssh_key(route):
        request=route.request.post_data_json
        assert request["action"]=="sshKey" and request["name"]=="hetzner" and request["kind"]=="ssh"
        assert request["current"]==password
        status=dict(id="ssh-key-test",status="ok",action="sshKey",name="hetzner",
                    publicKey="ssh-ed25519 AAAATEST borg-toolkit:hetzner")
        state.atomic(state.JOB,status)
        route.fulfill(status=202,json={"id":"ssh-key-test","status":"running","action":"sshKey","name":"hetzner"})
    page.route("**/api/action",ssh_key)
    page.click("#getSshKey")
    page.fill("#approvePassword",password)
    page.click("#sshKeyForm button.primary")
    page.wait_for_selector("#backSite")
    page.click("#backSite")
    assert page.locator("#editor").is_visible()
    assert page.input_value("#siteName")=="hetzner"
    assert page.input_value("#sshProvider")=="hetzner"
    assert page.input_value("#address")=="ssh://u123@u123.your-storagebox.de:23/./borg/helsinki"
    assert page.input_value("#location")=="Nürnberg"
    page.unroute("**/api/action",ssh_key)
    page.select_option("#sshProvider", "custom")
    assert page.input_value("#address")=="ssh://u123@u123.your-storagebox.de:23/./"
    assert page.is_editable("#address")
    page.select_option("#sshProvider", "borgbase")
    assert help_link.get_attribute("href").endswith("#borgbase")
    page.fill("#siteName", "borgbase")
    assert page.is_hidden("#sshFields") and page.is_editable("#address")
    url = "ssh://myrepo@myrepo.repo.borgbase.com/./repo"
    page.fill("#address", url)
    page.click("[data-pane=plan]")
    page.select_option("#level","zstd,19")
    page.check("#levelAuto")
    assert "--compression auto,zstd,19" in page.inner_text("#levelCommand")
    page.select_option("#network","vpn")
    page.select_option("#uploadUnit","Mbit/s")
    page.fill("#upload","50")
    assert "--upload-ratelimit 6103" in page.inner_text("#uploadHint")
    page.click("[data-pane=target]")
    page.check("#borgbaseAppend")
    page.click("[data-pane=retention]")
    assert page.is_checked("#append") and page.is_disabled("#keepWeekly")
    page.click("#saveSite")
    page.wait_for_selector("[data-edit=borgbase]")
    saved = state.preferences()["sites"]["borgbase"]
    assert saved["address"] == url and saved["append"]
    assert saved["compression"]=="auto,zstd,19" and saved["network"]=="vpn" and saved["upload"]==6103
    page.click("[data-edit=borgbase]")
    assert page.input_value("#address")==url and page.is_hidden("#sshFields")
    assert page.input_value("#sshProvider")=="borgbase" and page.is_checked("#borgbaseAppend")
    page.keyboard.press("Escape")
    page.click("#addSite")
    page.fill("#siteName", "swiss")
    page.select_option("#kind","ssh")
    page.select_option("#sshProvider","rsync")
    assert page.is_hidden("#getSshKey")
    page.fill("#sshUser","12345")
    page.fill("#sshHost","ch-s011.rsync.net")
    page.fill("#sshPath","backup-server01")
    page.click("#saveSite")
    page.wait_for_selector("#rsyncPassword")
    page.fill("#rsyncPassword","enrollment test")
    page.fill("#rsyncFingerprint","SHA256:"+"a"*43)
    page.fill("#approvePassword",password)
    def inspect_keys(route):
        req=route.request.post_data_json
        assert req.pop("current")==password and req["rsync"]["inspect"]
        assert jobs.validate(req)[:2]==("targetAdd","swiss")
        result=dict(id="inspect",action="targetAdd",name="swiss",status="ok",
                    sshKeys=dict(inspect=True,reused=False,otherCount=1,others=["SHA256:other"]))
        state.atomic(state.JOB,result)
        route.fulfill(status=202,json=result)
    page.route("**/api/action",inspect_keys,times=1)
    page.click("#inspectKeys")
    page.wait_for_selector("#keyReport:has-text('SHA256:other')")
    page.route("**/api/action",lambda route: route.fulfill(status=409,json={"error":"Test"}),times=1)
    with page.expect_request("**/api/action") as sent:
        page.click("#approveSite button.primary")
    req=sent.value.post_data_json
    assert req["rsync"]["password"]=="enrollment test" and not req["rsync"]["inspect"]
    assert "enrollment test" not in state.PREFS.read_text()
    page.wait_for_selector("#siteError:visible")
    page.keyboard.press("Escape")
    page.click("#addSite")
    page.fill("#siteName", "vault")
    page.select_option("#kind", "smb")
    assert page.is_visible("#smbUser") and page.is_visible("#smbPassword")
    assert help_link.get_attribute("href").endswith("#smb")
    page.fill("#smbUser", "temporary")
    assert page.locator("#smbPassword").evaluate("el=>el.required")
    page.select_option("#kind", "nfs")
    assert not page.locator("#smbUser").count()
    assert help_link.get_attribute("href").endswith("#nfs")
    page.select_option("#kind", "smb")
    assert page.input_value("#smbUser") == ""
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
    page.fill("#externalDays", "30")
    page.fill("#integrityDays", "90")
    page.click("[data-pane=retention]")
    page.check("#protect")
    assert page.is_disabled("#keepWeekly")
    page.uncheck("#protect")
    page.click("#saveSite")
    page.wait_for_selector(".sitebox")
    page.click("[data-activate=vault]")
    assert page.is_visible("#smbUser") and page.is_visible("#approvePassword")
    page.keyboard.press("Escape")
    page.click("[data-edit=vault]")
    auth = dict(user="nas-test-account", domain="TESTGROUP", password=" spaces, $& <secret> ")
    page.fill("#smbUser", auth["user"])
    page.fill("#smbDomain", auth["domain"])
    page.fill("#smbPassword", auth["password"])
    with page.expect_request("**/api/sites") as draft:
        page.click("#saveSite")
    page.wait_for_selector("#approveSite")
    assert all(v not in draft.value.post_data and v not in state.PREFS.read_text() for v in auth.values())
    assert page.input_value("#smbPassword") == auth["password"]
    assert not page.input_value("#approvePassword")
    page.fill("#approvePassword", password)
    page.route("**/api/action", lambda route: route.fulfill(status=409,json={"error":"Test"}), times=1)
    with page.expect_request("**/api/action") as sent:
        page.click("#approveSite button.primary")
    req = sent.value.post_data_json
    assert req.pop("current")==password and req["smb"]==auth
    assert jobs.validate(req)[:2]==("targetAdd","vault")
    page.wait_for_selector("#siteError:visible")
    page.keyboard.press("Escape")
    expect(page.locator("#smbPassword")).to_have_value("")
    with page.expect_download() as download:
        page.click("#export")
    document = json.loads(download.value.path().read_bytes())
    assert all(v not in json.dumps(document) for v in auth.values())
    profile = document["settings"]["sites"]["vault"]
    assert profile["externalDays"] == 30 and profile["integrityDays"] == 90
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
            assert page.is_visible(f"[data-section={pane}] .context-help")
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
    update=dict(status="available", time=now, base="a"*40,head="b"*40,choices=[
        dict(version="2.0.0-rc.7",revision="b"*40,date="2026-03-10"),
        dict(version="2.0.0-rc.6",revision="c"*40,date="2026-03-08")])
    state.atomic(state.JOURNAL, dict(state.read_status(), packages=catalog, update=update,
                 previousToolkit=dict(version="2.0.0-rc.5", current="a"*40, revision="d"*40)))
    received = []

    def installation(route):
        req = route.request.post_data_json
        received.append(jobs.validate(req))
        job = dict(action="applyPackages", id="accepted", status="ok", end=now)
        state.atomic(state.JOB, job)
        route.fulfill(status=202, json=job)

    page.route("**/api/action", installation)
    page.click('nav a[href="#checks"]')
    page.click("[data-toolkit-latest]")
    assert page.locator("#toolkitRevision option").count() == 1
    assert "bbbbbbbbbb" in page.locator("#toolkitRevision option:checked").inner_text()
    assert page.is_disabled("#toolkitApply")
    page.fill("#approvePassword",password)
    page.check("#toolkitConfirm")
    with page.expect_request("**/api/action") as sent:
        page.route("**/api/action", lambda route: route.fulfill(status=409,json={"error":"Test"}), times=1)
        page.click("#toolkitApply")
    req = sent.value.post_data_json
    assert req["action"]=="installToolkit" and req["revision"]=="b"*40 and req["base"]=="a"*40
    page.wait_for_selector("#siteError:visible")
    page.keyboard.press("Escape")
    page.click("[data-toolkit]")
    assert page.locator("#toolkitRevision option").count() == 4
    assert page.input_value("#toolkitRevision") == "1"
    assert page.is_disabled("#toolkitApply")
    page.check("#toolkitConfirm")
    assert page.is_enabled("#toolkitApply")
    page.select_option("#toolkitRevision", "2")
    assert page.is_disabled("#toolkitApply")
    page.keyboard.press("Escape")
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
    page.click('nav a[href="#settings"]')
    page.select_option("#compression","zstd,3")
    page.check("#compressionAuto")
    page.fill("#res-cpu","86")
    page.fill("#res-available","1.5")
    page.select_option("#res-io","idle")
    page.check("[data-event=ram]")
    page.fill("#res-rate","70")
    page.click("#addWindow")
    for width in (320,1360):
        page.set_viewport_size(dict(width=width,height=920))
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    with page.expect_response("**/api/settings") as saved_settings:
        page.click("#save")
    assert saved_settings.value.ok
    assert state.preferences()["compression"]=="auto,zstd,3"
    assert state.preferences()["resources"]["windows"][0]["rate"]==50
    page.select_option("#theme", "dark")
    page.reload()
    page.wait_for_selector("#theme")
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.input_value("#theme") == "dark"
    assert page.is_checked("#compressionAuto") and page.input_value("#res-cpu")=="86"
    assert page.is_checked("[data-event=ram]") and page.input_value("#res-io")=="idle"
    page.click("#fullExport")
    page.fill("#approvePassword", password)
    page.click("#recoveryForm button")
    page.wait_for_selector("#siteError:visible")
    import bundle
    ciphertext = bundle.seal({"config/env": (b"BORG_PASSPHRASE=example", False)}, [], secrets.token_bytes(32))
    (work/"download.btk").write_bytes(ciphertext)
    page.fill("#approvePassword", password)
    with page.expect_download() as waiting:
        page.click("#recoveryForm button")
    assert waiting.value.path().read_bytes() == ciphertext
    assert not (work/"download.btk").exists()
    page.click("#fullImport")
    page.set_input_files("#recoveryFile", dict(name="test.btk", mimeType="application/octet-stream", buffer=ciphertext))
    page.fill("#approvePassword", password)
    page.click("#recoveryForm button")
    page.wait_for_selector('#editor code:has-text("import-web")')
    assert (work/"upload.btk").read_bytes() == ciphertext
    page.keyboard.press("Escape")
    page.click("#danger")
    assert page.locator("[data-remove-site]").count() == 0
    page.fill("#approvePassword", password)
    page.click("#unlock button")
    page.click("[data-remove-site=vault]")
    assert page.is_visible("#removeSiteForm")
    page.keyboard.press("Escape")
    page.click("#configureMail")
    assert not page.is_checked("#mailEnabled")
    page.select_option("#mailMode", "tls")
    assert page.input_value("#mailPort") == "465"
    page.fill("#mailRecipients", "first@example.org; other@example.org")
    for width in (320, 1360):
        page.set_viewport_size(dict(width=width, height=920))
        assert page.locator("#editor").evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.keyboard.press("Escape")
    state.atomic(state.JOURNAL, dict(state.read_status(), webSetup=False))
    page.click('nav a[href="#sites"]')
    page.click("#addSite")
    page.select_option("#kind","smb")
    assert not page.locator("#smbPassword").count()
    assert "smb-credentials.sh" in page.inner_text("#targetAuth")
    page.keyboard.press("Escape")
    page.click("#sourceHelp")
    page.select_option("#sourceKind", "smb")
    assert not page.locator("#smbPassword").count()
    assert "smb-credentials.sh" in page.inner_text("#sourceAuth")
    page.keyboard.press("Escape")
    page.click('a[href="/access"]')
    page.check('input[value="custom"]')
    assert page.get_attribute("html", "data-theme") == "dark"
    certificate = tls.self_signed()
    for field in ("cert", "key"):
        page.set_input_files("#"+field, dict(name=field+".pem", mimeType="text/plain",
                                             buffer=certificate[field].encode()))
    page.fill("#current", password)
    page.click("#submit")
    page.wait_for_selector('h1:has-text("Zertifikat gewechselt")')
    assert http.certificate["mode"] == "custom"
    page.click("#panel a.primary")
    page.wait_for_selector("#password")
    assert not errors, errors
    browser.close()
    http.shutdown()
    print("Browser OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        main(Path(folder), pw)
