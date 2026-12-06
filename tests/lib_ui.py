from playwright.sync_api import sync_playwright
import urllib.request
open('/tmp/tpl.xlsx','wb').write(urllib.request.urlopen('http://localhost:8080/api/library/template.xlsx').read())
from openpyxl import load_workbook
wb=load_workbook('/tmp/tpl.xlsx');ws=wb['Rules'];ws.append(['U1','IRC:SP:84','2019','Cl. 2.1','design_speed','>=',100,'km/h','Critical','4-lane NH','Design speed shall be at least 100 km/h']);wb.save('/tmp/pack.xlsx')
with sync_playwright() as p:
    b=p.chromium.launch();pg=b.new_page(viewport={"width":1440,"height":900});errs=[];pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:8080");pg.click(".nav >> text=Standards Library");pg.set_input_files("input[type=file]","/tmp/pack.xlsx");pg.wait_for_selector("text=1 rules",timeout=20000);pg.click("text=Rules >> nth=-1");pg.wait_for_timeout(600);pg.screenshot(path="shots/6_library.png")
    pg.click(".nav >> text=Standards Studio");pg.click("text=Use the bundled NH-98");pg.wait_for_selector("text=Sections learned",timeout=120000)
    pg.click(".nav >> text=Review Desk");pg.set_input_files("input[type=file]","testdata/target/nh753b_dpr.pdf");pg.click("text=Start verification");pg.wait_for_selector("text=Observations by severity",timeout=120000)
    pg.click("text=violates");pg.wait_for_timeout(2000);pg.screenshot(path="shots/7_libfinding.png");print(errs);b.close()
