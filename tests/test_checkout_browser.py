import os
import subprocess
import sys
import time
from urllib.request import urlopen
import pytest
from playwright.sync_api import sync_playwright, expect

TOKEN="browser-test-only-"+"x"*32
SWARM_TOKEN="development-browser-"+"s"*32
BASE="http://127.0.0.1:8000"

@pytest.fixture
def live_server(tmp_path):
    env={**os.environ,"CARTPULSE_DB":str(tmp_path/"browser.sqlite3"),"CARTPULSE_OPERATOR_TOKEN":TOKEN,"CARTPULSE_ENABLE_STRIPE_TEST":"0","CARTPULSE_SWARM_TOKEN":SWARM_TOKEN}
    env.pop("CARTPULSE_CATALOG_FILE",None)
    proc=subprocess.Popen([sys.executable,"-m","uvicorn","cartpulse.api:app","--host","127.0.0.1","--port","8000"],env=env)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                pytest.fail("Pilot server exited")
            try:
                with urlopen(BASE+"/api/health",timeout=.5) as response:
                    if response.status==200: break
            except OSError:
                time.sleep(.1)
        else:
            pytest.fail("Pilot server not ready")
        yield BASE
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

@pytest.mark.parametrize("viewport",[{"width":390,"height":844},{"width":1280,"height":900}])
def test_checkout_flow(live_server,viewport):
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport=viewport)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(live_server)
        expect(page.locator("#health-status")).to_contain_text("Backend erreichbar")
        expect(page.locator("#open-transaction")).to_be_disabled()
        page.locator("#operator-token").fill(TOKEN)
        page.locator('[data-s="normal"]').click()
        expect(page.locator("#checkout-total")).to_contain_text("4,48")
        expect(page.locator("#open-transaction")).to_be_enabled()
        page.locator("#open-transaction").click()
        expect(page.locator("#checkout-notice")).to_contain_text("Zahlung nicht verfügbar")
        page.locator("#load-receipt").click()
        expect(page.locator("#pilot-receipt")).to_contain_text("KEIN ZAHLUNGSNACHWEIS")
        expect(page.locator("#pilot-receipt")).to_contain_text("4,48 EUR")
        expect(page.locator("#print-receipt")).to_be_enabled()
        page.on("dialog",lambda dialog:dialog.accept())
        page.locator("#cancel-transaction").click()
        expect(page.locator("#checkout-notice")).to_contain_text("storniert")
        expect(page.locator("#print-receipt")).to_be_disabled()
        page.locator("#load-receipt").click()
        expect(page.locator("#pilot-receipt")).to_contain_text("CANCELLED")
        page.locator('[data-s="weight"]').click()
        expect(page.locator("#checkout-notice")).to_contain_text("Mitarbeiterprüfung erforderlich")
        expect(page.locator("#open-transaction")).to_be_disabled()
        expect(page.locator("#pilot-receipt")).to_be_hidden()
        page.locator("#load-queue").click()
        expect(page.locator("#review-pass option")).to_have_count(1)
        page.locator("#review-note").fill("Testprüfung abgeschlossen")
        page.locator("#save-review").click()
        expect(page.locator("#operator-result")).to_contain_text("Protokolliert")
        expect(page.locator("#review-pass option")).to_have_count(0)
        page.locator("#roi-form button").click()
        expect(page.locator("#roi-result")).to_contain_text("Nettonutzen")
        page.locator('#plan-form textarea[name="history"]').fill(",".join(["10"]*14))
        page.locator("#plan-form button").click()
        expect(page.locator("#plan-result")).to_contain_text("Empfohlene Nachbestellung: 36 Stück")
        expect(page.locator("#plan-result")).to_contain_text("Keine Bestellung ausgelöst")
        page.locator("#plan-history").click()
        expect(page.locator("#plan-history-result")).to_contain_text("SKU-MILK-01")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not errors,errors
        browser.close()


def test_mobile_swarm_controls(live_server):
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport={"width":390,"height":844})
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(live_server)
        page.locator("#swarm-token").fill(SWARM_TOKEN)
        page.locator("#swarm-start").click()
        expect(page.locator("#swarm-status")).to_contain_text("RUNNING")
        expect(page.locator("#swarm-status")).to_contain_text("0/100")
        expect(page.locator("#swarm-roles p")).to_have_count(10)
        expect(page.locator("#swarm-memory")).to_contain_text("Noch keine Nachweise")
        expect(page.locator("#swarm-runtime")).to_contain_text("Kein Worker gemeldet")
        page.locator("#swarm-pause").click()
        expect(page.locator("#swarm-status")).to_contain_text("PAUSED")
        page.locator("#swarm-resume").click()
        expect(page.locator("#swarm-status")).to_contain_text("RUNNING")
        page.locator("#swarm-stop").click()
        expect(page.locator("#swarm-status")).to_contain_text("STOPPED")
        page.reload()
        page.locator("#swarm-token").fill(SWARM_TOKEN)
        page.locator("#swarm-refresh").click()
        expect(page.locator("#swarm-status")).to_contain_text("STOPPED")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not errors,errors
        browser.close()
