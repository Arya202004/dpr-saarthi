from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; pg = b.new_page(viewport={"width":1440,"height":900}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input","A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    pg.locator("input[type=file]").nth(0).set_input_files("testdata/target/nh753b_dpr.pdf"); pg.locator("input[type=file]").nth(1).set_input_files("testdata/support/schedA.pdf"); pg.click("text=Analyse DPR"); pg.wait_for_selector("text=Result of the IRC", timeout=300000); pg.wait_for_timeout(2500)
    pg.click(".tabs button:has-text('IRC / MoRTH verification')"); pg.wait_for_timeout(500)
    pg.screenshot(path="shots/100_filters.png", full_page=False)
    cell = pg.locator(".heat i.c1.clk").first; cell.scroll_into_view_if_needed(); cell.click(); pg.wait_for_timeout(600); pg.screenshot(path="shots/101_heatpanel.png")
    print("panel:", pg.locator(".heatpanel").inner_text()[:160].replace("\n"," | "))
    pg.locator(".heatpanel .finding").first.click(); pg.wait_for_selector(".drawer img", timeout=30000); pg.wait_for_timeout(800); pg.screenshot(path="shots/102_drawer.png")
    print("drawer evidence on:", pg.locator(".drawer .ev.on").first.inner_text()[:140].replace("\n"," | "), "| footer:", pg.locator(".drawer .r .fsmall").first.inner_text())
    print("errors", errs); b.close()
