"""Officer directory, demo sign-in, live presence, per-run progress and notifications for the DPR-Cell workflow.
Sign-in is a demo (role + name, no password); a production deployment would sit behind NHAI SSO."""
import json, time, threading, uuid, re, os
from . import config, approval

LOCK = threading.RLock()
ONLINE_SECS = 20

def _slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
def directory():
    out = []
    for i, s in enumerate(approval.STAGES):
        for r in s["roles"]:
            out.append({"id": f"{s['id']}-{_slug(r)}", "role": r, "stage_id": s["id"], "stage_idx": i, "stage_name": s["name"], "office": s["office"], "final": r == s["final_role"]})
    return out
def get(oid): return next((o for o in directory() if o["id"] == oid), None)

def _file(): return config.STORE / "activity.json"
def _load():
    try: return json.loads(_file().read_text())
    except Exception: return {"presence": {}, "visits": {}, "notes": [], "read": {}}
def _save(d):
    tmp = _file().with_suffix(".tmp"); tmp.write_text(json.dumps(d)); os.replace(tmp, _file())

def login(oid, name):
    o = get(oid)
    if not o: raise ValueError("Unknown role")
    if not name.strip(): raise ValueError("Enter your name")
    with LOCK:
        d = _load(); d["presence"][oid] = {"name": name.strip(), "last_seen": time.time(), "online": True, "run": None, "view": None, "login_at": time.strftime("%H:%M")}
        _save(d)
    return {**o, "name": name.strip()}

def logout(oid):
    with LOCK:
        d = _load()
        if oid in d["presence"]: d["presence"][oid]["online"] = False
        _save(d)

def heartbeat(oid, name, run, view):
    if not get(oid): return
    with LOCK:
        d = _load(); p = d["presence"].setdefault(oid, {"login_at": time.strftime("%H:%M")})
        p.update({"name": name or p.get("name", ""), "last_seen": time.time(), "online": True, "run": run, "view": view}); _save(d)

def visit(oid, run, tab):
    if not get(oid) or not run: return
    with LOCK:
        d = _load(); v = d["visits"].setdefault(run, {}).setdefault(oid, {"tabs": {}, "first": time.strftime("%Y-%m-%d %H:%M")})
        v["tabs"][tab] = time.strftime("%H:%M:%S"); v["last"] = time.strftime("%Y-%m-%d %H:%M"); _save(d)

def notify(kind, run, text, to="all", by=None):
    with LOCK:
        d = _load(); d["notes"].append({"id": uuid.uuid4().hex[:8], "ts": time.time(), "at": time.strftime("%d %b %H:%M"), "kind": kind, "run": run, "text": text, "to": to, "by": by}); d["notes"] = d["notes"][-300:]; _save(d)

def notes_for(oid):
    d = _load(); last = d["read"].get(oid, 0)
    mine = [n for n in d["notes"] if n["to"] == "all" or (isinstance(n["to"], list) and oid in n["to"])]
    mine = sorted(mine, key=lambda n: -n["ts"])[:40]
    return {"items": [dict(n, unread=n["ts"] > last) for n in mine], "unread": sum(1 for n in mine if n["ts"] > last)}

def mark_read(oid):
    with LOCK:
        d = _load(); d["read"][oid] = time.time(); _save(d)

def _step_states(run, oid, visits):
    """Progress of one officer on one run, derived from what that officer has actually opened / decided."""
    tabs = (visits.get(run["id"], {}).get(oid) or {}).get("tabs", {})
    fs = run["findings"]; dpr = [f for f in fs if f.get("scope", "dpr") == "dpr"]; xs = [f for f in fs if f.get("scope") in ("cross", "supporting")]
    und = lambda L: sum(1 for f in L if f["severity"] in ("Critical", "Major") and not f.get("decision"))
    has_sched = any(s.get("category") == "schedules" for s in run.get("support", []))
    mine = lambda L: sum(1 for f in L if f.get("decided_by") == oid)
    if "dpr" not in tabs: a = {"state": "todo", "text": "IRC / MoRTH verification not reviewed yet"}
    elif und(dpr): a = {"state": "doing", "text": f"IRC / MoRTH verification: {und(dpr)} Critical/Major still undecided ({mine(dpr)} decided by this officer)"}
    else: a = {"state": "done", "text": "IRC / MoRTH verification reviewed"}
    if not has_sched: b = {"state": "blocked", "text": "Technical schedules not uploaded – cross-validation cannot run"}
    elif "cross" not in tabs: b = {"state": "todo", "text": "Schedules and supporting documents not cross-validated yet"}
    elif und(xs): b = {"state": "doing", "text": f"Cross-validation: {und(xs)} Critical/Major still undecided ({mine(xs)} decided by this officer)"}
    else: b = {"state": "done", "text": "Schedules cross-validated against supporting documents"}
    c = {"state": "done", "text": "Final summary reviewed"} if "approval" in tabs else {"state": "todo", "text": "Final summary not opened yet"}
    return [a, b, c]

def _status(run, o):
    A = run.get("approval") or {}
    mine = [e for e in A.get("log", []) if e.get("role") == o["role"]]
    if mine:
        e = mine[-1]; return {"status": {"approve": "Approved", "recommend": "Commented", "return": "Returned", "reject": "Rejected"}[e["action"]], "comment": e["comment"], "at": e["at"]}
    cur = A.get("current", 0)
    if A.get("state") in ("approved", "rejected"): return {"status": "Closed (" + A["state"] + ")", "comment": "", "at": ""}
    if o["stage_idx"] > cur: return {"status": "Awaiting earlier stage", "comment": "", "at": ""}
    return {"status": "Pending", "comment": "", "at": ""}

def dashboard(load_run_fn, list_runs_fn):
    d = _load(); now = time.time(); runs = {r["id"]: r for r in (load_run_fn(i) for i in list_runs_fn)}
    for r in runs.values(): approval.init(r)
    rows = []
    for o in directory():
        p = d["presence"].get(o["id"])
        online = bool(p and p.get("online") and now - p.get("last_seen", 0) < ONLINE_SECS)
        touched = [rid for rid in runs if o["id"] in d["visits"].get(rid, {})]
        assigned = [rid for rid, r in runs.items() if r["approval"]["state"] == "in_progress" and r["approval"]["current"] == o["stage_idx"] and rid not in touched]
        items = []
        for rid in (touched + assigned)[:6]:
            r = runs[rid]; st = _status(r, o)
            items.append({"run_id": rid, "name": ", ".join(x["name"] for x in r["docs"] if x.get("category", "dpr") == "dpr")[:80], "created": r["created"], "steps": _step_states(r, o["id"], d["visits"]),
                          "assigned": rid in assigned, **st, "stage_now": approval.STAGES[r["approval"]["current"]]["name"] if r["approval"]["state"] == "in_progress" else r["approval"]["state"]})
        rows.append({**o, "name": (p or {}).get("name", ""), "online": online, "last_seen": (p or {}).get("last_seen", 0), "seen_ago": int(now - p["last_seen"]) if p else None,
                     "viewing_run": (p or {}).get("run"), "viewing": (p or {}).get("view"), "login_at": (p or {}).get("login_at"), "runs": items})
    rl = [{"id": rid, "name": ", ".join(x["name"] for x in r["docs"] if x.get("category", "dpr") == "dpr")[:80], "created": r["created"], "state": r["approval"]["state"], "stage": r["approval"]["current"],
           "stage_name": approval.STAGES[r["approval"]["current"]]["name"], "total": r["stats"]["total"], "accepted": sum(1 for f in r["findings"] if f.get("decision") == "accept"), "dismissed": sum(1 for f in r["findings"] if f.get("decision") == "dismiss"), "critical": r["stats"]["by_severity"].get("Critical", 0), "major": r["stats"]["by_severity"].get("Major", 0),
           "steps": [{"id": a["id"], "status": a["status"], "actor": a["actor"], "role": a["role"], "comment": a["comment"], "at": a["at"]} for a in r["approval"]["stages"]],
           "recs": [{"at": l["at"], "stage": l["stage_name"], "actor": l["actor"], "role": l["role"], "action": l["action"], "comment": l["comment"]} for l in r["approval"]["log"]][-6:]} for rid, r in runs.items()]
    return {"officers": rows, "runs": rl, "stages": approval.STAGES, "now": now}
