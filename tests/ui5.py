from playwright.sync_api import sync_playwright
import sys
FILES = [("Reports", "pavement.pdf"), ("Technical schedules", "schedA.pdf"), ("Drawings", "pnp.pdf"), ("BOQ", "cost.xlsx"), ("Alignment", "align.kml"), ("Other", "patsc.pptx")]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_timeout(800)
    pg.click(".nav >> text=Standards Studio"); pg.click("text=Use the bundled NH-98"); pg.wait_for_selector("text=Sections learned", timeout=120000)
    pg.click(".nav >> text=Review Desk"); pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Start verification"); pg.wait_for_selector("text=Observations by severity", timeout=120000)
    pg.click("button:has-text('Supporting documents')"); pg.wait_for_timeout(500)
    cards = pg.locator(".grid.g3 > .card")
    print("slots", cards.count(), [cards.nth(i).locator("h3").inner_text() for i in range(cards.count())])
    for i, (lab, fn) in enumerate(FILES):
        cards.nth(i).locator("input[type=file]").set_input_files("testdata/support/" + fn)
        pg.wait_for_timeout(1500)
        pg.wait_for_timeout(500)
        pg.wait_for_timeout(1500)
        cards.nth(i).locator(".tag").first.wait_for(timeout=600000); pg.wait_for_function("() => !document.querySelector('.pipe')", timeout=600000); pg.wait_for_timeout(1500)
        print(lab, fn, "chips:", cards.nth(i).locator(".tag").all_inner_texts(), "| obs rows:", pg.locator(".finding").count(), flush=True)
    pg.screenshot(path="shots/20_cross_all.png", full_page=True)
    pg.click("button:has-text('Extracted data')"); pg.wait_for_timeout(2500)
    pg.click(".tabs button:has-text('pnp')"); pg.wait_for_timeout(800)
    pg.click("button:has-text('Drawing OCR')"); pg.wait_for_timeout(800); pg.screenshot(path="shots/21_ocr.png")
    print("OCR rows", pg.locator("table.t tbody tr").count())
    pg.click("button:has-text('Drawing sheets')"); pg.wait_for_timeout(500); print("sheet rows", pg.locator("table.t tbody tr").count())
    pg.click("button:has-text('Supporting documents')"); pg.wait_for_timeout(500)
    cards.nth(5).locator(".tag span").nth(1).click(); pg.wait_for_timeout(1500)
    pg.wait_for_function("() => !document.querySelector('.pipe')", timeout=300000); print("after delete", cards.nth(5).locator(".tag").count())
    cards.nth(0).locator("input[type=file]").set_input_files("README.md"); pg.wait_for_timeout(2000); print("err banner:", pg.locator(".disc").all_inner_texts()[-1:])
    print("errors", errs); b.close()
