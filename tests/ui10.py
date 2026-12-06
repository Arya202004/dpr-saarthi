from playwright.sync_api import sync_playwright
def login(pg, i, role, name):
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(i).click(); pg.click(f".logincard button:has-text('{role}')"); pg.fill(".logincard input", name); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    A = b.new_context(viewport={"width": 1440, "height": 900}).new_page(); B = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    for pg in (A, B): pg.on("pageerror", lambda e: errs.append(str(e)))
    login(A, 0, "Manager", "A. Kumar"); login(B, 1, "Technical Officer", "S. Rao")
    A.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); A.click("text=Analyse DPR"); A.wait_for_selector("text=Result of the IRC", timeout=240000)
    A.click("button:has-text('Summary & approval')"); A.wait_for_timeout(1000); A.fill("input[placeholder*='Required']", "Field check done"); A.click("button:has-text('Comment')"); A.wait_for_timeout(1200)
    print("nav:", B.locator(".nav button").all_inner_texts())
    B.click(".nav button >> nth=-1"); B.wait_for_timeout(3500); B.screenshot(path="shots/50_dash.png", full_page=True)
    print(B.locator(".wrap .card").first.inner_text()[:500].replace("\n"," | "))
    print("errors", errs); b.close()
