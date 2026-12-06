from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("http://localhost:8080"); pg.wait_for_timeout(1200); pg.screenshot(path="shots/1_home.png")
    pg.click("text=Standards Studio"); pg.click("text=Use the bundled NH-98"); pg.wait_for_timeout(2500); pg.screenshot(path="shots/2_pipeline.png")
    pg.wait_for_selector("text=Sections learned", timeout=120000); pg.wait_for_timeout(1500); pg.screenshot(path="shots/3_profile.png")
    pg.click("text=Rules"); pg.wait_for_timeout(400); pg.screenshot(path="shots/3b_rules.png")
    pg.click("nav >> text=Review Desk") if False else pg.click(".nav >> text=Review Desk")
    pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Start verification")
    pg.wait_for_selector("text=Observations by severity", timeout=120000); pg.wait_for_timeout(2000); pg.screenshot(path="shots/4_review.png")
    pg.click(".finding >> nth=3"); pg.wait_for_timeout(2500); pg.screenshot(path="shots/5_drawer.png")
    print("errors:", errs); b.close()
