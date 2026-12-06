from playwright.sync_api import sync_playwright
FILES = [("pavement.pdf"), ("schedA.pdf"), ("pnp.pdf"), ("cost.xlsx"), ("align.kml"), ("patsc.pptx")]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input", "A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    pg.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); pg.click("text=Analyse DPR"); pg.wait_for_selector("text=Result of the IRC", timeout=240000)
    print("nav:", pg.locator(".nav button").all_inner_texts())
    pg.click(".nav >> text=Review Library"); pg.wait_for_selector("text=Upload supporting documents"); pg.wait_for_timeout(800); pg.screenshot(path="shots/50_library_empty.png", full_page=True)
    print("history rows on Review Library:", pg.locator(".finding").count(), "| slots:", pg.locator(".grid.g3 > .card").count(), "| run button disabled:", pg.locator("button:has-text('Run cross-validation')").is_disabled())
    for i, fn in enumerate(FILES):
        c = pg.locator(".grid.g3 > .card").nth(i); c.locator("input[type=file]").set_input_files("testdata/support/" + fn); c.locator(".tag").first.wait_for(timeout=400000); pg.wait_for_function("() => !document.querySelector('.pipe')", timeout=400000)
        print(fn, "->", c.locator(".tag .tiny").first.inner_text())
    pg.screenshot(path="shots/51_library_uploaded.png", full_page=True)
    pg.click("button:has-text('Run cross-validation')"); pg.wait_for_selector("text=Report of anomalies", timeout=400000); pg.wait_for_timeout(1000); pg.screenshot(path="shots/52_report.png", full_page=True)
    print("filters:", pg.locator("button.btn.sm:has-text('(')").all_inner_texts()); print("schedule card:", pg.locator("text=Cross-validation against technical schedules").count(), "| export links:", pg.locator("a[href*='scope=cross']").count())
    pg.locator(".finding").first.click(); pg.wait_for_selector(".drawer"); pg.wait_for_timeout(1500); pg.screenshot(path="shots/53_drawer.png")
    pg.click(".drawer .btn.ghost.sm >> nth=0"); pg.click("button:has-text('Against technical schedules')"); print("sched-filter rows:", pg.locator(".finding").count())
    print("errors", errs); b.close()
