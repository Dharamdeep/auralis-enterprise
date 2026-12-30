"""Verify diagram cards occupy usable tracks at desktop, tablet and mobile sizes."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1] / "docs"
with sync_playwright() as p:
    options = {"executable_path": os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}
    browser = p.chromium.launch(**options)
    for width in (1920, 1440, 1024, 900, 768, 390):
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto((root / "architecture.html").as_uri())
        page.locator(".architecture-stack").first.wait_for()
        dimensions = page.evaluate("""() => ({
          pageWidth: document.documentElement.scrollWidth,
          viewport: innerWidth,
          rows: [...document.querySelectorAll('.architecture-stack .stack-row')].map(row => ({
            rowWidth: row.getBoundingClientRect().width,
            cards: [...row.querySelectorAll('.stack-item')].map(card => ({
              width: card.getBoundingClientRect().width,
              left: card.getBoundingClientRect().left,
              top: card.getBoundingClientRect().top,
              scroll: card.scrollWidth, client: card.clientWidth
            }))
          }))
        })""")
        assert dimensions["pageWidth"] <= dimensions["viewport"], dimensions
        assert len(dimensions["rows"]) == 4, dimensions
        assert page.locator(".architecture-stack").count() == 1
        assert page.locator("h1").inner_text() == "From a customer problem to a resolved outcome."
        assert page.get_by_text("Two ways to start a support journey", exact=True).count() == 0
        assert page.locator("#proactive-architecture a").get_attribute("href") == "proactive.html"
        for row in dimensions["rows"]:
            cards = row["cards"]
            for card in cards:
                assert card["width"] >= 180, (width, row)
                assert card["scroll"] <= card["client"] + 1, (width, row)
            if width > 900:
                if len(cards) == 2:
                    assert abs(cards[0]["width"] - cards[1]["width"]) <= 1, (width, row)
                    assert abs(cards[0]["top"] - cards[1]["top"]) <= 1, (width, row)
                else:
                    assert cards[0]["width"] > row["rowWidth"] * .72, (width, row)
            elif len(cards) == 2:
                assert abs(cards[0]["left"] - cards[1]["left"]) <= 1, (width, row)
                assert cards[1]["top"] > cards[0]["top"], (width, row)
        page.close()
    browser.close()
