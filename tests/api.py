import sys, os, time, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["GUARDIAN_STORE"] = "/home/claude/dpr_guardian/store_api"; os.environ["GUARDIAN_MOCK_LLM"] = "1"
from server.app import app
c = app.test_client()
def wait(j):
    while True:
        r = c.get("/api/jobs/" + j).json
        if r["done"]: return r
        time.sleep(0.5)
r = c.post("/api/profiles/sample").json; j = wait(r["job"]); print("profile job", j["error"], j["result"])
pid = j["result"]["profile_id"]
r = c.post("/api/verify", data={"profile": pid, "files": (open("testdata/target/nh753b_dpr.pdf", "rb"), "nh753b_dpr.pdf")}, content_type="multipart/form-data").json
j = wait(r["job"]); print("verify job", j["error"], j["result"])
run = c.get("/api/runs/" + j["result"]["run_id"]).json
print(run["stats"], run["llm"])
f = run["findings"][0]; e = f["evidence"][0]; print(f["title"], e["docid"], e["page"], e.get("loc"))
img = c.post("/api/page", json={"docid": e["docid"], "page": e["page"], "boxes": [{"box": e["loc"]["box"] if e.get("loc") and "box" in e["loc"] else [50, 50, 200, 80], "role": "target"}]})
print("page png", img.status_code, len(img.data))
for fm in ("xlsx", "docx", "json"): print(fm, len(c.get(f"/api/runs/{run['id']}/export.{fm}").data))
print(json.dumps(f, indent=1)[:900])
