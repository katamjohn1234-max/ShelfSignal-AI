"""Optional browser smoke test. Uses installed Chrome and a running local dashboard."""

from playwright.sync_api import sync_playwright
from build import A, ROOT

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1550, "height": 1050})
    page.goto("http://localhost:8501")
    page.get_by_text("Download official CSV", exact=True).first.wait_for(timeout=60000)
    page.wait_for_timeout(1500)
    page.screenshot(path=A / "morning.png")
    with page.expect_download() as result:
        page.get_by_text("Download official CSV", exact=True).first.click()
    assert (
        result.value.path().read_bytes()
        == (ROOT / "submission/R1_predictions.csv").read_bytes()
    )
    page.locator('[data-testid="stDataFrame"]').first.click(position={"x": 17, "y": 54})
    page.get_by_text("Shelf Twin", exact=True).first.wait_for(timeout=15000)
    page.locator(".js-plotly-plot").first.wait_for()
    page.wait_for_timeout(1000)
    page.screenshot(path=A / "investigation.png")
    browser.close()
    print("Verified row selection, chart and byte-identical official CSV download.")
