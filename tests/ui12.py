from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; pg = b.new_page(viewport={"width":1440,"height":900}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input","A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    pg.set_input_files("input[type=file]","testdata/target/nh753b_dpr.pdf"); pg.click("text=Analyse DPR"); pg.wait_for_selector("text=Result of the IRC", timeout=240000)
    pg.click(".nav >> text=Review Library"); pg.wait_for_selector("text=Upload supporting documents")
    for i, f in [(1, "testdata/bench/schedule.xlsx"), (3, "testdata/bench/boq_seed.xlsx"), (2, "testdata/bench/sheet_seed.dxf")]:
        c = pg.locator(".grid.g3 > .card").nth(i); c.locator("input[type=file]").set_input_files(f); c.locator(".tag").first.wait_for(timeout=120000); pg.wait_for_timeout(1500)
    print("drawings card:", pg.locator(".grid.g3 > .card").nth(2).inner_text()[:200].replace("\n"," | "))
    pg.click("button:has-text('Run cross-validation')"); pg.wait_for_selector("text=Report of anomalies", timeout=240000); pg.wait_for_timeout(2000)
    txt = pg.locator("body").inner_text()
    for k in ["differ from quantity", "Quantity unit differs", "Possible duplicated", "chainage gap", "not in the Technical Schedule"]: print(k, "->", txt.count(k))
    pg.click(".nav >> text=DPR Result"); pg.wait_for_timeout(2500); print("package verdict:", pg.locator("text=/Package (not valid|valid)/").first.inner_text()[:120])
    pg.click(".nav >> text=Review Report"); pg.wait_for_timeout(2500); print("limitations section:", pg.locator("text=Scope and limitations").count(), "| integrity:", pg.locator("text=Approval record integrity").count())
    pg.screenshot(path="shots/80_report.png", full_page=True); print("errors", errs); b.close()
