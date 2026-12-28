"""Real browser smoke/visual capture when Playwright Chromium is installed."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
base=os.environ.get("AURALIS_BROWSER_URL","http://127.0.0.1:8000")
out=Path("dist/browser");out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    b=p.chromium.launch(headless=True)
    page=b.new_page(viewport={"width":1440,"height":1000})
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(base+"/technical.html")
    page.wait_for_function("document.querySelector('#proof-title').textContent.includes('Resolve and verify')")
    page.screenshot(path=out/"concept.png",full_page=True)
    page.get_by_role("button",name="Recover lost acknowledgement",exact=True).click()
    page.wait_for_function("document.querySelector('#proof-events').textContent.includes('ACK MISSING')")
    page.get_by_role("button",name="Handle verification conflict",exact=True).click()
    page.wait_for_function("document.querySelector('#proof-metrics').textContent.includes('handoff')")
    if "127.0.0.1" in base:
        page.wait_for_function("document.querySelector('#status').textContent.includes('connected')")
        page.get_by_role("button",name="Report sync issue").click()
        page.wait_for_function("document.querySelector('#case').textContent==='verified'")
        page.get_by_role("button",name="Confirm fixed").click()
        page.wait_for_function("document.querySelector('#case').textContent==='confirmed'")
        page.get_by_role("button",name="Not fixed").click()
        page.wait_for_function("document.querySelector('#case').textContent==='handoff'")
        page.locator("#chat").scroll_into_view_if_needed()
        page.screenshot(path=out/"chat.png")
    page.set_viewport_size({"width":390,"height":844});page.goto(base+"/technical.html")
    page.wait_for_function("document.querySelector('#proof-title').textContent.includes('Resolve')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=out/"mobile.png",full_page=True)
    assert not errors,errors
    b.close()
print("Browser smoke passed")
