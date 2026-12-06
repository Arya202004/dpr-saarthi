import sys, os, time, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["GUARDIAN_STORE"] = "/home/claude/dpr_guardian/store_fl"; os.environ["GUARDIAN_MOCK_LLM"] = "1"
from server.app import app
c = app.test_client()
def wait(j):
    while True:
        r = c.get("/api/jobs/" + j).json
        if r["done"]: return r
        time.sleep(0.4)
H = lambda oid, n: {"X-Officer": oid, "X-Officer-Name": n}
offs = c.get("/api/officers").json["officers"]; print(len(offs), [o["id"] for o in offs][:4])
print(c.post("/api/login", json={"id": "piu-manager", "name": "A. Kumar"}).json["role"])
print(c.post("/api/login", json={"id": "ro-technical-officer", "name": "S. Rao"}).json["role"])
print(c.post("/api/login", json={"id": "piu-manager", "name": ""}).status_code)
pid = "baseline"
t = time.time(); j = wait(c.post("/api/verify", headers=H("piu-manager", "A. Kumar"), data={"profile": pid, "files": (open("testdata/target/nh753b_dpr.pdf", "rb"), "nh753b_dpr.pdf")}, content_type="multipart/form-data").json["job"]); rid = j["result"]["run_id"]
print("verify", round(time.time() - t, 1), j["error"]); run = c.get("/api/runs/" + rid).json; print("verdict", run["verdict"]["state"], run["verdict"]["critical"], run["verdict"]["major"], "owner", run["owner"])
print("notes", [(n["kind"]) for n in c.get("/api/notifications", headers=H("piu-manager", "A")).json["items"]], "other officer:", c.get("/api/notifications", headers=H("ro-technical-officer", "S")).json["unread"])
c.post("/api/visit", headers=H("piu-manager", "A"), json={"run": rid, "tab": "dpr"})
for cat, fn in [("schedules", "schedA.pdf"), ("boq", "cost.xlsx"), ("drawings", "pnp.pdf")]:
    j = wait(c.post(f"/api/runs/{rid}/support", headers=H("piu-manager", "A"), data={"category": cat, "files": (open("testdata/support/" + fn, "rb"), fn)}, content_type="multipart/form-data").json["job"]); print(cat, j["error"])
j = wait(c.post(f"/api/runs/{rid}/cross-validate", headers=H("piu-manager", "A")).json["job"]); print("cross", j["error"])
run = c.get("/api/runs/" + rid).json; print("schedule info", json.dumps(run["cross"]["schedule"])[:700])
print([f["title"][:110] for f in run["findings"] if "schedule-anchor" in (f.get("tags") or [])])
fid = next(f["id"] for f in run["findings"] if f["severity"] == "Major"); c.patch(f"/api/runs/{rid}/findings/{fid}", headers=H("piu-manager", "A"), json={"decision": "accept"})
c.post("/api/visit", headers=H("piu-manager", "A"), json={"run": rid, "tab": "cross"}); c.post("/api/heartbeat", headers=H("piu-manager", "A. Kumar"), json={"run": rid, "view": "cross"})
r = c.post(f"/api/runs/{rid}/approval", headers=H("piu-manager", "A. Kumar"), json={"stage": 0, "action": "recommend", "comment": "Looks fine"}); print("recommend", r.status_code)
r = c.post(f"/api/runs/{rid}/approval", headers=H("piu-manager", "A. Kumar"), json={"stage": 0, "action": "approve", "comment": ""}); print("manager approve", r.status_code, r.json.get("error"))
print("notes to RO", [n["text"][:90] for n in c.get("/api/notifications", headers=H("ro-technical-officer", "S")).json["items"]])
d = c.get("/api/dashboard").json
for o in d["officers"]:
    if o["name"] or o["runs"]: print(o["role"], o["online"], o["name"], [(r["status"], [s["state"] for s in r["steps"]]) for r in o["runs"]])
t = time.time(); j = wait(c.post(f"/api/runs/{rid}/reverify", headers=H("piu-manager", "A")).json["job"]); print("reverify", round(time.time() - t, 1), j["error"]); r2 = c.get("/api/runs/" + rid).json; print(len(r2["support"]), r2["approval"]["log"][-1]["action"], r2["stats"]["total"])
