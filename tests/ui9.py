from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input", "A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Analyse DPR"); pg.wait_for_selector("text=Result of the IRC", timeout=240000)
    pg.click(".nav >> text=Review Library")
    for i, fn in [(1, "schedA.pdf"), (3, "cost.xlsx")]:
        c = pg.locator(".grid.g3 > .card").nth(i); c.locator("input[type=file]").set_input_files("testdata/support/" + fn); c.locator(".tag").first.wait_for(timeout=300000); pg.wait_for_function("() => !document.querySelector('.pipe')", timeout=300000)
    pg.click("button:has-text('Run cross-validation')"); pg.wait_for_selector("text=Report of anomalies", timeout=300000)
    pg.click(".nav >> text=Review Report"); pg.wait_for_selector("text=Final severity classes"); pg.wait_for_timeout(800); pg.screenshot(path="shots/60_report.png", full_page=True)
    print("sections:", pg.locator(".report h3").all_inner_texts()); print("errors", errs); b.close()
