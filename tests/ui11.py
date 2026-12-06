from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; pg = b.new_page(viewport={"width":1440,"height":900}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input","A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    print("nav:", pg.locator(".nav button").all_inner_texts())
    pg.set_input_files("input[type=file]","testdata/target/nh753b_dpr.pdf"); pg.click("text=Analyse DPR"); pg.wait_for_selector("text=Result of the IRC", timeout=240000)
    pg.click("button:has-text('Yes, add rule template')"); pg.wait_for_timeout(1200); print("panel:", pg.locator("text=Verify against other IRC").count(), "| download btn:", pg.locator("text=Download the template").count()); pg.screenshot(path="shots/60_tpl.png")
    pg.click("button:has-text('Re-verify DPR now')"); pg.wait_for_selector("text=Result of the IRC", timeout=240000); pg.wait_for_timeout(1500); print("after reverify panel:", pg.locator("text=Verify against other IRC").count())
    # notification path
    pg.click(".top .btn.ghost.sm >> nth=0"); pg.wait_for_timeout(500); n=pg.locator(".note:has-text('template')"); print("tpl notes:", n.count())
    if n.count(): n.first.click(); pg.wait_for_timeout(1500); print("opened via notif:", pg.locator("text=Verify against other IRC").count())
    print("errors", errs); b.close()
