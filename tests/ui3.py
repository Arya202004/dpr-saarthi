from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 1000}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8080"); pg.click(".nav >> text=Standards Studio"); pg.click("text=Use the bundled NH-98"); pg.wait_for_selector("text=Sections learned", timeout=120000)
    pg.click(".nav >> text=Review Desk"); pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Start verification"); pg.wait_for_selector("text=Observations by severity", timeout=120000)
    pg.click("button:has-text('Summary & approval')"); pg.wait_for_timeout(800)
    pg.select_option("select >> nth=0", "Manager"); pg.fill("input[placeholder^='Name']", "A. Kumar"); pg.click("text=Approve & forward"); pg.wait_for_timeout(600); pg.screenshot(path="shots/12_err.png")
    pg.select_option("select >> nth=0", "Project Director (PD)"); pg.click("text=Approve & forward"); pg.wait_for_timeout(1200); pg.screenshot(path="shots/13_approval.png", full_page=True)
    print(errs); b.close()
