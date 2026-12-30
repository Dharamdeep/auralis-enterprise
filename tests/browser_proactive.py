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
            page.locator("#run").click()
            expect(page.locator("#outcome")).to_have_text("The sample repair is verified.")
            expect(page.locator("#history li")).to_have_count(3)
            expect(page.locator("#notification")).to_be_visible()
            page.locator(".alternatives summary").click()
            for name,outcome in [("uncertain","A specialist needs to check."),("duplicate","The sample repair is verified."),("healthy","No action needed.")]:
                page.locator(f'[data-scenario="{name}"]').click()
                expect(page.locator("#outcome")).to_have_text(outcome)
                if name == "duplicate":
                    expect(page.locator("#repeat-note")).to_be_visible()
                else:
                    expect(page.locator("#notification")).to_be_hidden()
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile horizontal overflow"
            assert not errors, errors
            page.close()
        browser.close()
finally:
    server.shutdown()
