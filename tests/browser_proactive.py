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
            for name,outcome,attempts in [("recovery","Verified repair","1"),("uncertain","Specialist review","1"),("duplicate","Verified repair","1"),("healthy","Monitoring only","0")]:
                page.locator(f'[data-scenario="{name}"]').click()
                page.locator("#run").click()
                expect(page.locator("#outcome")).to_have_text(outcome)
                expect(page.locator("#attempts")).to_have_text(attempts)
                expect(page.locator("#commercial")).to_contain_text("Suppressed")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile horizontal overflow"
            assert not errors, errors
            page.close()
        browser.close()
finally:
    server.shutdown()
