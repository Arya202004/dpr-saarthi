import sys, os, time, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["GUARDIAN_STORE"] = "/home/claude/dpr_guardian/store_xv2"; os.environ["GUARDIAN_MOCK_LLM"] = "1"
from server.app import app
c = app.test_client()
def wait(j):
    while True:
        r = c.get("/api/jobs/" + j).json
        if r["done"]: return r
        time.sleep(0.5)
pid = "baseline"
j = wait(c.post("/api/verify", data={"profile": pid, "files": (open("testdata/target/nh753b_dpr.pdf", "rb"), "nh753b_dpr.pdf")}, content_type="multipart/form-data").json["job"]); rid = j["result"]["run_id"]
for cat, fn in [("schedules", "schedA.pdf"), ("boq", "cost.xlsx"), ("reports", "pavement.pdf"), ("drawings", "pnp.pdf"), ("drawings", "furn.pdf"), ("alignment", "align.kml"), ("other", "patsc.pptx")]:
    t = time.time(); j = wait(c.post(f"/api/runs/{rid}/support", data={"category": cat, "files": (open("testdata/support/" + fn, "rb"), fn)}, content_type="multipart/form-data").json["job"])
    print(cat, fn, "%.1fs" % (time.time() - t), j["error"])
j = wait(c.post(f"/api/runs/{rid}/cross-validate").json["job"]); print("cross", j["error"])
run = c.get("/api/runs/" + rid).json
print(run["stats"], run["cross"]["n_cross"], run["cross"]["n_supporting"])
for f in run["findings"]:
    if f.get("scope") in ("cross", "supporting"): print(f["id"], f["severity"], f["scope"], "|", f["title"][:120])
print([ (m["label"], m["dpr"]["value"], {k: v["value"] for k, v in m["support"].items()}) for m in run["cross"]["matrix"]])

j = wait(c.post(f"/api/runs/{rid}/drawing-ocr", json={}).json["job"]); print("ocr job", j["error"], j["result"])
ex = c.get(f"/api/runs/{rid}/extraction").json
print({k: (len(v) if hasattr(v, "__len__") else v) for k, v in ex.items()} if isinstance(ex, dict) else type(ex))
print("health", c.get("/api/cv/status").json)
f0 = run["findings"][0]; print("explain", c.post(f"/api/runs/{rid}/findings/{f0['id']}/explain").status_code)
bad = c.post(f"/api/runs/{rid}/support", data={"category": "other", "files": (open("README.md", "rb"), "x.exe")}, content_type="multipart/form-data"); print("bad", bad.status_code, bad.json)
