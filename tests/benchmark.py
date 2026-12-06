"""Seeded-error benchmark: files with a known number of injected errors, plus identical clean files, run through the real pipeline.
Reports recall (seeded errors found) and false positives (findings of the same checks on the clean files).   python3 tests/benchmark.py"""
import sys, os, time, json, random, pathlib, collections, shutil
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
os.environ["GUARDIAN_STORE"] = str(ROOT / "store_bench"); os.environ["GUARDIAN_MOCK_LLM"] = "1"
shutil.rmtree(ROOT / "store_bench", ignore_errors=True)
from openpyxl import Workbook
from server.app import app
c = app.test_client(); H = {"X-Officer": "piu-manager", "X-Officer-Name": "Bench"}
OUT = ROOT / "testdata" / "bench"; OUT.mkdir(parents=True, exist_ok=True)
def wait(j):
    while True:
        r = c.get("/api/jobs/" + j).json
        if r["done"]: return r
        time.sleep(0.3)
DESC = ["Providing and laying granular sub-base with coarse graded material", "Construction of embankment with approved material from borrow area", "Providing and laying dense bituminous macadam binder course",
        "Providing reinforced cement concrete pipe NP3 for culverts with collar", "Excavation for structures in all types of soil including backfilling", "Providing and fixing of road signs retro reflective sheeting type",
        "Providing and laying wet mix macadam in layers of compacted thickness", "Plain cement concrete M15 in foundation of minor structures complete"]
UN = ["Cum", "Cum", "Cum", "Rmt", "Cum", "Sqm", "Cum", "Cum"]

def boq(path, seeded):
    random.seed(7); wb = Workbook(); wb.remove(wb.active); seeds = []
    for si in range(1, 13):
        ws = wb.create_sheet(f"Abs-{si}"); ws.append(["Name of Work: Bench DPR"]); ws.append(["ABSTRACT OF COST"]); ws.append([]); ws.append(["Sr. No.", "Quantity", "Unit.", "Description of Item", "Rate", "Per", "Amount"])
        rows = []
        for i in range(1, 21):
            k = (i + si) % len(DESC); q = round(random.uniform(50, 5000), 2); r = round(random.uniform(80, 900), 2) + k * 5
            rows.append([str(i), q, UN[k], f"{DESC[k]} item {si}-{i}", r, UN[k], round(q * r, 2)])
        if seeded:
            if si == 1: rows[2][6] = round(rows[2][6] * 1.2, 2); seeds.append(("line_amount", "Abs-1"))
            if si == 2: rows[9][6] = round(rows[9][6] + 50000, 2); seeds.append(("line_amount", "Abs-2"))
            if si == 3: rows[4][6] = round(rows[4][6] * 0.5, 2); seeds.append(("line_amount", "Abs-3"))
            if si in (6, 7): rows[3][5] = "Sqm" if rows[3][2] != "Sqm" else "Cum"; seeds.append(("unit_mismatch", f"Abs-{si}"))
            if si == 8: rows[12][1:] = rows[11][1:]; rows[12][3] = rows[11][3]; seeds.append(("duplicate_line", "Abs-8"))
            if si == 9: rows[15][3] = rows[14][3]; rows[15][1] = rows[14][1]; rows[15][4] = rows[14][4]; rows[15][5] = rows[14][5]; rows[15][6] = rows[14][6]; rows[15][2] = rows[14][2]; seeds.append(("duplicate_line", "Abs-9"))
        for r in rows: ws.append(r)
        tot = round(sum(r[6] for r in rows), 2)
        if seeded and si in (4, 5): tot = round(tot * 1.05, 2); seeds.append(("column_total", f"Abs-{si}"))
        ws.append(["", "", "", "Total", "", "", tot])
    ws = wb.create_sheet("Rates"); ws.append(["x"]); ws.append(["RATE ANALYSIS"]); ws.append([]); ws.append(["Sr. No.", "Quantity", "Unit.", "Description of Item", "Rate", "Per", "Amount"])
    for i in range(7):
        rt = 100 + (i % 3) * 2 + (380 if (seeded and i == 5) else 0); ws.append([str(i + 1), 10 + i, "Cum", "Providing and laying granular sub-base with coarse graded material GSB", rt, "Cum", round((10 + i) * rt, 2)])
    if seeded: seeds.append(("rate_outlier", "Rates"))
    wb.save(path); return seeds

def sched(path, with_reg):
    wb = Workbook(); wb.remove(wb.active); ws = wb.create_sheet("Structures"); ws.append(["SCHEDULE OF STRUCTURES"]); ws.append(["S.No", "Chainage", "Type of structure", "Span (m)"])
    items = [(f"{203 + (i * 150) // 1000}+{(i * 150) % 1000:03d}", "Box culvert") for i in range(12)] + [(f"{203 + (75 + i * 150) // 1000}+{(75 + i * 150) % 1000:03d}", "Pipe culvert") for i in range(12)]
    if not with_reg:
        for n, (ch, t) in enumerate(items, 1): ws.append([n, ch, t, 2.0])
    else:
        keep = [x for j, x in enumerate(items) if j not in (2, 9, 15)]                # 3 structures dropped
        keep += [("203+520", "Box culvert"), ("204+990", "Pipe culvert")]               # 2 structures that are not in the schedule
        for n, (ch, t) in enumerate(keep, 1): ws.append([n, ch, t, 2.0])
    wb.save(path); return items

def dxf(path, seeded):
    L = []
    def a(k, v): L.extend([str(k), str(v)])
    a(0, "SECTION"); a(2, "ENTITIES")
    def tx(y, t): a(0, "TEXT"); a(8, "ANNOT"); a(10, 0); a(20, y); a(1, t)
    tx(100, "PLAN AND PROFILE CH. 203+000 TO 203+400" if seeded else "PLAN AND PROFILE CH. 203+000 TO 203+800"); tx(90, "PLAN AND PROFILE CH. 203+700 TO 204+815" if seeded else "PLAN AND PROFILE CH. 203+800 TO 204+815")
    tx(80, "BOX CULVERT AT CH. 203+520" if seeded else "BOX CULVERT AT CH. 203+450")
    a(0, "ENDSEC"); a(0, "EOF"); open(path, "w").write("\n".join(L))

def make_dpr(path):
    """Small synthetic DPR (no confidential material) so the benchmark runs from a clean checkout."""
    import fitz
    d = fitz.open()
    pages = ["DETAILED PROJECT REPORT\nUpgradation of NH-999 (Design Chainage km 203+000 to km 204+815)\nBench project, State of Gujarat",
             "1 INTRODUCTION\n1.1 Project Road\nThe project road runs from km 203+000 to km 204+815. Designed project road length is 1.815 km.\n1.2 Objectives\nStrengthening and widening to four lanes.",
             "2 ENGINEERING SURVEYS AND INVESTIGATIONS\nDesign speed of 100 km/h is adopted. Pavement design life is 20 years."]
    for t in pages:
        pg = d.new_page(); pg.insert_text((72, 90), t, fontsize=11)
    d.save(str(path))
DPR = OUT / "bench_dpr.pdf"; make_dpr(DPR)
res = collections.OrderedDict()
def run_case(tag, seeded):
    boq(OUT / f"boq_{tag}.xlsx", seeded) ; items = sched(OUT / "schedule.xlsx", False); sched(OUT / f"register_{tag}.xlsx", seeded) if False else None
    wb_path = OUT / f"register_{tag}.xlsx"
    # register: seeded variant drops / adds structures; the clean variant equals the schedule
    import openpyxl
    wb = Workbook(); wb.remove(wb.active); ws = wb.create_sheet("Structure register"); ws.append(["STRUCTURE REGISTER"]); ws.append(["S.No", "Chainage", "Type of structure", "Span (m)"])
    keep = [x for j, x in enumerate(items) if (j not in (2, 9, 15) or not seeded)]
    if seeded: keep += [("203+520", "Box culvert"), ("204+990", "Pipe culvert")]
    for n, (ch, t) in enumerate(keep, 1): ws.append([n, ch, t, 2.0])
    wb.save(wb_path); dxf(OUT / f"sheet_{tag}.dxf", seeded)
    j = wait(c.post("/api/verify", headers=H, data={"profile": "baseline", "files": (open(DPR, "rb"), "bench_dpr.pdf")}, content_type="multipart/form-data").json["job"]); r = j["result"]; rid = r["run_id"] if isinstance(r, dict) else r
    for cat, fp in [("schedules", OUT / "schedule.xlsx"), ("boq", OUT / f"boq_{tag}.xlsx"), ("other", wb_path), ("drawings", OUT / f"sheet_{tag}.dxf")]:
        e = wait(c.post(f"/api/runs/{rid}/support", headers=H, data={"category": cat, "files": (open(fp, "rb"), fp.name)}, content_type="multipart/form-data").json["job"])["error"]
        if e: print("support error", cat, e)
    wait(c.post(f"/api/runs/{rid}/cross-validate", headers=H).json["job"])
    return c.get("/api/runs/" + rid).json["findings"]

seeds = boq(OUT / "boq_seed.xlsx", True)
FS = run_case("seed", True); FC = run_case("clean", False)
def plabel(f): return " ".join(str(e.get("plabel") or "") for e in f["evidence"])
rows = []
for kind, chk in [("line_amount", "estimate.line_amount"), ("unit_mismatch", "estimate.unit_mismatch"), ("duplicate_line", "estimate.duplicate_line"), ("rate_outlier", "estimate.rate_outlier"), ("column_total", "arith.column_total")]:
    want = [s for s in seeds if s[0] == kind]; hit = 0
    for k, sheet in want:
        if any(f["check"] == chk and sheet in plabel(f) for f in FS): hit += 1
    fp = sum(1 for f in FC if f["check"] == chk)
    rows.append((f"BOQ: {kind.replace('_', ' ')}", len(want), hit, fp))
def has(F, chk, text): return any(f["check"] == chk and text in f["title"] for f in F)
rows.append(("Schedule: structures missing from a register (3 dropped)", 1, int(has(FS, "schedule.missing", "3 structure(s)")), sum(1 for f in FC if f["check"] == "schedule.missing")))
rows.append(("Schedule: structures not in the schedule (2 added)", 1, int(has(FS, "schedule.extra", "2 structure(s)")), sum(1 for f in FC if f["check"] == "schedule.extra")))
rows.append(("Drawings: chainage gap between sheets (300 m)", 1, int(any(f["check"] == "drawing.sheet_gap" for f in FS)), sum(1 for f in FC if f["check"] == "drawing.sheet_gap")))
rows.append(("Drawings: structure drawn but not scheduled", 1, int(any(f["check"] == "drawing.not_in_schedule" for f in FS)), sum(1 for f in FC if f["check"] == "drawing.not_in_schedule")))
S = sum(r[1] for r in rows); Hh = sum(r[2] for r in rows); FPn = sum(r[3] for r in rows)
lines = ["| Seeded error type | Seeded | Detected | Recall | False positives on clean copy |", "|---|---|---|---|---|"] + [f"| {a} | {b} | {c_} | {c_ / b * 100:.0f} % | {d} |" for a, b, c_, d in rows]
lines.append(f"| **Total** | **{S}** | **{Hh}** | **{Hh / S * 100:.0f} %** | **{FPn}** |")
print("\n".join(lines)); (ROOT / "docs" / "BENCHMARK.md").write_text("# Seeded-error benchmark\n\nSynthetic files with known injected errors (and identical clean copies) are put through the real pipeline: DPR upload, supporting-document ingest and cross-validation.\n"
    "Generated by `python3 tests/benchmark.py`. Error types and counts are fixed in the script, so the figures are reproducible.\n\n" + "\n".join(lines) + "\n\nScope note: the benchmark measures the deterministic checks added for estimates, schedules and drawings on synthetic data; it is not a claim about accuracy on arbitrary real DPRs.\n")
