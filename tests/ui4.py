from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8080"); pg.wait_for_timeout(800); pg.screenshot(path="shots/14_home.png", full_page=True)
    pg.click(".nav >> text=Standards Studio"); pg.click("text=Use the bundled NH-98"); pg.wait_for_selector("text=Sections learned", timeout=120000)
    pg.click(".nav >> text=Review Desk"); pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Start verification"); pg.wait_for_selector("text=Observations by severity", timeout=120000)
    pg.click("button:has-text('Extracted data')"); pg.wait_for_timeout(3000); pg.click("button:has-text('Structure register')"); pg.wait_for_timeout(500); pg.screenshot(path="shots/15_extract.png")
    pg.click("button:has-text('DPR analysis')"); pg.locator(".finding").nth(5).click(); pg.wait_for_timeout(2500); pg.screenshot(path="shots/16_drawer.png"); print(errs); b.close()
