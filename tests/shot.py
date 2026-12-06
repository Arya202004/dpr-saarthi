from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1440,"height":900})
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(0).click(); pg.click(".logincard button:has-text('Manager')"); pg.fill(".logincard input","A. Kumar"); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
    pg.click(".nav >> text=Approval Dashboard"); pg.wait_for_timeout(3500); pg.screenshot(path="shots/70_dash.png", full_page=True)
    pg.click(".nav >> text=Review Report"); pg.wait_for_timeout(3000); pg.screenshot(path="shots/71_report.png", full_page=True)
    pg.click(".nav >> text=Review Library"); pg.wait_for_timeout(3000); pg.screenshot(path="shots/72_lib.png", full_page=True)
    pg.click(".nav >> text=DPR Result"); pg.wait_for_timeout(3000); pg.screenshot(path="shots/73_res.png", full_page=True)
    b.close()
