from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8080"); pg.click(".nav >> text=Standards Studio"); pg.click("text=Use the bundled NH-98"); pg.wait_for_selector("text=Sections learned", timeout=120000)
    pg.click(".nav >> text=Review Desk"); pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Start verification"); pg.wait_for_selector("text=Observations by severity", timeout=120000)
    pg.click("text=Supporting documents & cross-validation"); pg.wait_for_timeout(600); pg.screenshot(path="shots/8_slots.png")
    for i, f in enumerate(["testdata/support/schedA.pdf", "testdata/support/cost.xlsx", "testdata/support/pavement.pdf"]):
        pg.locator("input[type=file]").nth(i + 1 if False else [1, 3, 0][i]).set_input_files(f)  # schedules=1, boq=3, reports=0 (index among cards)
        pg.wait_for_selector("text=Cross-validating", timeout=5000) if False else None
        pg.wait_for_selector("text=cross-document observations", timeout=240000); pg.wait_for_timeout(1500)
    pg.screenshot(path="shots/9_cross.png", full_page=True)
    pg.locator(".finding").first.click(); pg.wait_for_timeout(2500); pg.screenshot(path="shots/10_xdrawer.png")
    pg.click("button:has(svg) >> nth=-1") if False else None
    pg.keyboard.press("Escape"); pg.click(".drawer button >> nth=0"); pg.click("text=Evidence register"); pg.wait_for_timeout(800); pg.screenshot(path="shots/11_register.png")
    print(errs); b.close()
