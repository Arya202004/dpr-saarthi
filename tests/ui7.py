from playwright.sync_api import sync_playwright
def login(pg, stage_idx, role, name):
    pg.goto("http://localhost:8099"); pg.wait_for_selector(".lvl"); pg.locator(".lvl").nth(stage_idx).click(); pg.click(f".logincard button:has-text('{role}')"); pg.fill(".logincard input", name); pg.click("button:has-text('Sign in')"); pg.wait_for_selector(".whoami")
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    A = b.new_context(viewport={"width": 1440, "height": 900}).new_page(); B = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    for pg in (A, B): pg.on("pageerror", lambda e: errs.append(str(e)))
    A.goto("http://localhost:8099"); A.wait_for_selector(".lvl"); A.screenshot(path="shots/40_login.png")
    login(A, 0, "Manager", "A. Kumar"); login(B, 1, "Technical Officer", "S. Rao")
    A.set_input_files("input[type=file]", "testdata/target/nh753b_dpr.pdf"); A.click("text=Analyse DPR"); A.wait_for_selector("text=Result of the IRC", timeout=240000); A.wait_for_timeout(1500)
    A.screenshot(path="shots/41_verdict.png"); print("verdict:", A.locator(".card h2").first.inner_text(), "| toast:", A.locator(".toast").count())
    A.click("button:has-text('Supporting documents')"); c = A.locator(".grid.g3 > .card").nth(1); c.locator("input[type=file]").set_input_files("testdata/support/schedA.pdf"); c.locator(".tag").first.wait_for(timeout=120000); A.wait_for_timeout(2500)
    c2 = A.locator(".grid.g3 > .card").nth(3); c2.locator("input[type=file]").set_input_files("testdata/support/cost.xlsx"); c2.locator(".tag").first.wait_for(timeout=120000); A.wait_for_timeout(2500); A.screenshot(path="shots/42_cross.png", full_page=True)
    print("schedule card:", A.locator("text=Cross-validation against technical schedules").count())
    A.click("button:has-text('Summary & approval')"); A.wait_for_timeout(1200); A.fill("input[placeholder*='Required']", "Verified IRC checks, schedules pending query"); A.click("button:has-text('Comment')"); A.wait_for_timeout(1200); A.screenshot(path="shots/43_approval.png")
    B.click(".nav >> text=Dashboard"); B.wait_for_timeout(3500); B.screenshot(path="shots/44_dash.png", full_page=True)
    print("B sees online dots:", B.locator(".dotp.on").count(), "| manager card text:", B.locator(".card:has-text('Manager')").first.inner_text()[:300].replace("\n", " | "))
    B.click(".top .btn.ghost.sm >> nth=0"); B.wait_for_timeout(800); B.screenshot(path="shots/45_bell.png"); print("B notes:", B.locator(".note").all_inner_texts()[:2])
    A.click(".top .btn.ghost.sm >> nth=0"); A.wait_for_timeout(500); print("A notes kinds:", [t.split("\n")[0] for t in A.locator(".note").all_inner_texts()])
    A.click(".nav >> text=Review Library"); A.wait_for_timeout(500); A.locator(".finding").first.click(); A.wait_for_selector("text=Result of the IRC")
    A.click("button:has-text('IRC / MoRTH verification')"); A.wait_for_timeout(500)
    n = A.locator(".finding").count(); hit = None
    for i in range(min(n, 40)):
        A.locator(".finding").nth(i).click(); A.wait_for_timeout(500)
        if A.locator("text=IRC / MoRTH standards baseline").count() > 1: hit = i; break
    A.screenshot(path="shots/46_drawer_baseline.png"); print("baseline-evidence finding index:", hit)
    print("errors", errs); b.close()
