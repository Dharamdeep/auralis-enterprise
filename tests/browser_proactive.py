"""Exercise both public evidence replay and local execution using Chromium."""
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1] / "docs"
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler,directory=str(root)))
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as p:
        options = {"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}
        browser = p.chromium.launch(**options)
        for url in (f"http://127.0.0.1:{server.server_port}/proactive.html", "http://127.0.0.1:8000/proactive.html"):
            page = browser.new_page(viewport={"width":1280,"height":900},reduced_motion="reduce")
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(url)
            expect(page.locator("#run")).to_have_text("Sync files →")
            page.locator("#run").click()
            expect(page.locator("#outcome")).to_have_text("Resolved — prepare a message.")
            expect(page.locator("#history li")).to_have_count(3)
            expect(page.locator("#telemetry-source")).to_contain_text("4 events received")
            expect(page.locator("#proof-sync")).to_have_text("File sync restored · verified")
            expect(page.locator("#proof-document")).to_have_text("Report generated · verified")
            expect(page.locator("#proof-notification")).to_have_text("Draft generated · verified")
            expect(page.locator(".telemetry-result[data-verified=true]")).to_have_count(3)
            assert page.locator(".telemetry-map").bounding_box()["y"] < page.locator(".telemetry-products").bounding_box()["y"]
            expect(page.locator("#check-result")).to_have_text("Sync worked")
            expect(page.locator("#notification")).to_be_visible()
            expect(page.locator("#app-status")).to_have_text("File synced")
            page.locator('input[value="persists"]').check()
            page.locator("#run").click()
            expect(page.locator("#outcome")).to_have_text("Not resolved — specialist review.")
            expect(page.locator("#check-result")).to_have_text("Sync still failed")
            expect(page.locator("#notification")).to_be_hidden()
            expect(page.locator("#handoff")).to_be_visible()
            expect(page.locator("#app-status")).to_have_text("Sync still failing")
            expect(page.locator("#failure-branch")).to_have_class("branch fallback active")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile horizontal overflow"
            for node in page.locator(".telemetry-node, .telemetry-products article").all():
                assert node.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), "Telemetry card overflow"
            assert not errors, errors
            page.close()
        browser.close()
finally:
    server.shutdown()
