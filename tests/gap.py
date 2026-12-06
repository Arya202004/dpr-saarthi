import sys, os, time, json, pathlib, collections
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["GUARDIAN_STORE"] = "/home/claude/dpr_guardian/store_gap"; os.environ["GUARDIAN_MOCK_LLM"] = "1"
from server.app import app
c = app.test_client()
def wait(j):
    while True:
        r = c.get("/api/jobs/" + j).json
        if r["done"]: return r
        time.sleep(0.5)
pid = "baseline"
rid = wait(c.post("/api/verify", data={"profile": pid, "files": (open("testdata/target/nh753b_dpr.pdf", "rb"), "nh753b_dpr.pdf")}, content_type="multipart/form-data").json["job"])["result"]["run_id"]
for cat, fn in [("schedules", "schedA.pdf"), ("boq", "cost.xlsx")]:
    j = wait(c.post(f"/api/runs/{rid}/support", data={"category": cat, "files": (open("testdata/support/" + fn, "rb"), fn)}, content_type="multipart/form-data").json["job"]); print(cat, j["error"])
run = c.get("/api/runs/" + rid).json
print(run["stats"])
print(collections.Counter(f["check"].split(".")[0] + "." + f["check"].split(".")[1] if "." in f["check"] else f["check"] for f in run["findings"]).most_common(30))
for f in run["findings"]:
    if f["check"].startswith(("missing", "geometry", "cross.dimensions")): print(f["id"], f["severity"], f["title"][:110])
f = run["findings"][0]; print(f["severity_reason"][:120], f.get("grounded"), [e.get("verified") for e in f["evidence"]], f["requirement"].get("clause_note"))
print("ungrounded:", [(f["id"], f["title"][:50]) for f in run["findings"] if "evidence-unverified" in f.get("tags", [])][:8])
t = time.time(); x = c.get(f"/api/runs/{rid}/extraction").json; print("extract %.1fs" % (time.time() - t), [(e["doc"], len(e["parameters"]), len(e["tables"]), len(e["structures"]), len(e["boq_totals"]), len(e["drawings"]), len(e["codes"])) for e in x])
print(len(c.get(f"/api/runs/{rid}/extraction.xlsx").data))
