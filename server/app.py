import os, json, io, pathlib, shutil, threading, glob
from flask import Flask, request, jsonify, send_file, send_from_directory, abort
from . import config, jobs
from .ingest import file_id, ingest_file
from .profile import build_profile, load_profile, list_profiles, save_profile, ensure_baseline
from .verify.engine import verify
from .llm.gemini import Gemini
from .report import export, render
from . import library, approval, officers, extract as extractor
from .cv import engines as cv_engines

UI = pathlib.Path(__file__).resolve().parent.parent / "ui" / "dist"
app = Flask(__name__, static_folder=None)
ensure_baseline()

@app.after_request
def _nocache(r):
    if not request.path.startswith("/api/"): r.headers["Cache-Control"] = "no-store"
    return r
app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "3072")) * 1024 * 1024   # one request can carry several large drawing PDFs (two P&P sets were ~640 MB together and hit the old 600 MB cap -> HTTP 413)
_docs = {}

def llm_from_req():
    return Gemini(api_key=config.GEMINI_KEY or None, model=None, budget=None)      # key is configured on the server, never in the browser

def save_upload(f):
    tmp = config.STORE / "uploads" / "_tmp"; tmp.mkdir(parents=True, exist_ok=True)
    p = tmp / f"{os.getpid()}_{pathlib.Path(f.filename).name}"; f.save(p)
    fid = file_id(p); d = config.STORE / "uploads" / fid; d.mkdir(parents=True, exist_ok=True)
    dest = d / pathlib.Path(f.filename).name; shutil.move(p, dest); return fid, dest

@app.get("/api/health")
def health(): return {"ok": True, "ai": bool(config.GEMINI_KEY) or config.MOCK_LLM, "api": 12}

@app.post("/api/llm/ping")
def ping():
    g = llm_from_req()
    if config.MOCK_LLM: return {"ok": True, "mock": True, "model": "offline-demo"}
    if not g.key: return {"ok": False, "error": "No key"}, 400
    try: return {"ok": bool(g.ping()), "model": g.model}
    except Exception as e: return {"ok": False, "error": str(e)[:200]}, 400

@app.get("/api/profiles")
def profiles(): return jsonify(list_profiles())

@app.get("/api/profiles/<pid>")
def profile_get(pid):
    p = load_profile(pid); p.pop("_doc", None); return jsonify(p)

@app.patch("/api/profiles/<pid>")
def profile_patch(pid):
    p = load_profile(pid); b = request.get_json(force=True)
    for rid, st in (b.get("rules") or {}).items():
        for r in p["rules"]:
            if r["id"] == rid: r["status"] = st
    for k, c in (b.get("param_class") or {}).items(): p["param_class"][k] = c
    for k, s in (b.get("severity_overrides") or {}).items(): p["severity_overrides"][k] = s
    for cap, dis in (b.get("tables") or {}).items():
        for t in p["tables"]:
            if t["caption"] == cap: t["disabled"] = bool(dis)
    save_profile(p); return {"ok": True}


from urllib.parse import unquote
def me():
    o = officers.get(request.headers.get("X-Officer", "")); return o, unquote(request.headers.get("X-Officer-Name", "")).strip()

@app.get("/api/officers")
def officers_list(): return jsonify({"officers": officers.directory(), "stages": approval.STAGES})

@app.post("/api/login")
def login():
    b = request.get_json(force=True)
    try: return jsonify(officers.login(b.get("id", ""), b.get("name", "")))
    except ValueError as e: return {"error": str(e)}, 400

@app.post("/api/logout")
def logout():
    o, _ = me()
    if o: officers.logout(o["id"])
    return {"ok": True}

@app.post("/api/heartbeat")
def heartbeat():
    o, n = me(); b = request.get_json(silent=True) or {}
    if o: officers.heartbeat(o["id"], n, b.get("run"), b.get("view"))
    return {"ok": True}

@app.post("/api/visit")
def visit():
    o, _ = me(); b = request.get_json(silent=True) or {}
    if o: officers.visit(o["id"], b.get("run"), b.get("tab", ""))
    return {"ok": True}

@app.get("/api/notifications")
def notifications():
    o, _ = me(); return jsonify(officers.notes_for(o["id"]) if o else {"items": [], "unread": 0})

@app.post("/api/notifications/read")
def notifications_read():
    o, _ = me()
    if o: officers.mark_read(o["id"])
    return {"ok": True}

@app.get("/api/dashboard")
def dashboard():
    ids = [f.stem for f in sorted((config.STORE / "runs").glob("*.json"), key=lambda p: -p.stat().st_mtime)[:12]]
    return jsonify(officers.dashboard(load_run, ids))

def _after_verify(rid, oid):
    """Verdict + (optional) prompt to add own IRC/MoRTH requirements."""
    with _RUN_LOCKS[rid]:
        r = load_run(rid); r["owner"] = oid; approval.init(r); config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(r))
    v = approval.verdict(r); nm = ", ".join(d["name"] for d in r["docs"])[:70]
    if oid:
        officers.notify("verdict", rid, f"{nm}: {v['label']} — {v['critical']} Critical, {v['major']} Major.", to=[oid])
        officers.notify("template", rid, "Want to verify this DPR against other IRC / MoRTH documents too? Fill the rule template, upload it, then re-verify.", to=[oid])

@app.post("/api/verify")
def verify_create():
    pid = request.form.get("profile") or ensure_baseline()
    ensure_baseline()
    prof = load_profile(pid); paths, names = [], {}
    for f in request.files.getlist("files"):
        fid, dest = save_upload(f); paths.append(dest); names[str(dest)] = f.filename
    if not paths: abort(400)
    sched = []
    for f in request.files.getlist("schedules"):
        ext = pathlib.Path(f.filename).suffix.lower()
        if ext not in (".pdf", ".docx", ".xlsx", ".xlsm", ".csv"): return {"error": f"{f.filename}: technical schedules should be XLSX, PDF, DOCX or CSV"}, 400
        fid, dest = save_upload(f); sched.append((f.filename, dest))
    llm = llm_from_req(); oid = (me()[0] or {}).get("id")
    def work(prog):
        sc = 0.6 if sched else 1.0
        rid = verify(prof, paths, llm=llm, progress=lambda st, p, m="": prog(st, p * sc, m), names=names)["id"]
        if sched:
            try:
                added = _ingest_support(sched, "schedules", lambda st, p, m="": prog("sched", 0.6 + 0.1 * p, m), 0.0, 1.0)
                with _RUN_LOCKS[rid]:
                    run = load_run(rid); run["support"] = added; config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
                    from .verify.cross import cross_validate
                    run = cross_validate(run, prof, lambda st, p, m="": prog("sched", 0.7 + 0.3 * p, m)); run["cross_stale"] = False
                    config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run, default=float))
            except Exception as e:
                prog("sched", 1.0, "Technical schedules could not be processed: " + str(e)[:120])
        _after_verify(rid, oid); return {"run_id": rid}
    j = jobs.start("verify", work)
    return {"job": j["id"]}

@app.post("/api/demo")
def demo_create():
    """One-click sample: a fictional DPR + schedule + alignment KMZ, run through the normal pipeline (additive; uses no user data)."""
    D = pathlib.Path(__file__).resolve().parent / "demo"
    if not (D / "demo_dpr.pdf").exists(): return {"error": "Demo files are not installed on this server."}, 404
    def stage(name):
        tmp = config.STORE / "uploads" / "_tmp"; tmp.mkdir(parents=True, exist_ok=True)
        t = tmp / f"{os.getpid()}_{name}"; shutil.copy(D / name, t); fid = file_id(t)
        d = config.STORE / "uploads" / fid; d.mkdir(parents=True, exist_ok=True); dest = d / name; shutil.move(t, dest); return dest
    ensure_baseline(); prof = load_profile(ensure_baseline()); llm = llm_from_req(); oid = (me()[0] or {}).get("id")
    dpr, sch, kmz = stage("demo_dpr.pdf"), stage("demo_schedule.xlsx"), stage("demo_alignment.kmz")
    def work(prog):
        rid = verify(prof, [dpr], llm=llm, progress=lambda st, p, m="": prog(st, p * 0.6, m), names={str(dpr): "Demo DPR - Four-laning of Demo Corridor (sample).pdf"})["id"]
        try:
            added = _ingest_support([("Demo technical schedule.xlsx", sch)], "schedules", lambda st, p, m="": prog("sched", 0.6 + 0.1 * p, m), 0.0, 1.0)
            added += _ingest_support([("Demo alignment.kmz", kmz)], "alignment", lambda st, p, m="": prog("sched", 0.7 + 0.05 * p, m), 0.0, 1.0)
            with _RUN_LOCKS[rid]:
                run = load_run(rid); run["support"] = added; config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
                from .verify.cross import cross_validate
                run = cross_validate(run, prof, lambda st, p, m="": prog("sched", 0.75 + 0.25 * p, m)); run["cross_stale"] = False
                config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run, default=float))
        except Exception as e:
            prog("sched", 1.0, "Demo supporting files could not be processed: " + str(e)[:120])
        _after_verify(rid, oid); return {"run_id": rid}
    return {"job": jobs.start("verify", work)["id"]}

@app.get("/api/jobs/<jid>")
def job(jid):
    J = jobs.JOBS.get(jid) or abort(404)
    return {k: J[k] for k in ("id", "kind", "stage", "pct", "msg", "log", "result", "error", "done")}

@app.get("/api/runs")
def runs():
    out = []
    for f in sorted((config.STORE / "runs").glob("*.json"), key=lambda p: -p.stat().st_mtime)[:30]:
        r = json.loads(f.read_text()); out.append({"id": r["id"], "created": r["created"], "profile": r["profile_name"], "docs": [d["name"] for d in r["docs"]], "stats": r["stats"], "verdict": approval.verdict(r)["state"], "state": (r.get("approval") or {}).get("state", "in_progress")})
    return jsonify(out)

def load_run(rid): return json.loads((config.STORE / "runs" / f"{rid}.json").read_text())

@app.get("/api/runs/<rid>")
def run_get(rid):
    r = load_run(rid); r["verdict"] = approval.verdict(r); return jsonify(r)

@app.post("/api/runs/<rid>/findings/bulk")
def decision_bulk(rid):
    """One-click decision on many observations (e.g. confirm every pending Critical)."""
    o, nm = me(); b = request.get_json(force=True); ids = set(b.get("ids") or []); d = b.get("decision", "")
    if d not in ("accept", "dismiss", ""): return {"error": "bad decision"}, 400
    n = 0
    with _RUN_LOCKS[rid]:
      r = load_run(rid)
      for f in r["findings"]:
        if f["id"] in ids:
            f["decided_by"] = (o or {}).get("id", ""); f["decided_name"] = nm; f["decision"] = d; f["note"] = b.get("note", "bulk decision")
            f["status"] = {"accept": "Accepted by officer", "dismiss": "Dismissed by officer", "": "For officer review"}[d]; n += 1
      config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(r))
    return {"ok": True, "updated": n}

@app.patch("/api/runs/<rid>/findings/<fid>")
def decision(rid, fid):
    o, nm = me(); b = request.get_json(force=True)
    with _RUN_LOCKS[rid]:
      r = load_run(rid)
      for f in r["findings"]:
        if f["id"] == fid:
            f["decided_by"] = (o or {}).get("id", ""); f["decided_name"] = nm
            f["decision"] = b.get("decision", ""); f["note"] = b.get("note", ""); f["status"] = {"accept": "Accepted by officer", "dismiss": "Dismissed by officer", "": "For officer review"}.get(b.get("decision", ""), f["status"])
      config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(r))
    return {"ok": True}

def _doc_for(run, docid):
    if docid in _docs: return _docs[docid]
    import glob
    for c in glob.glob(str(config.STORE / "uploads" / "*" / "*")):
        if file_id(c) == docid or pathlib.Path(c).parent.name == docid:
            d = ingest_file(c, pathlib.Path(c).name); _docs[docid] = d; return d
    abort(404)

@app.post("/api/page")
def page_img():
    b = request.get_json(force=True)
    docid = b["docid"]; n = int(b["page"]); w = int(b.get("width", 900))
    d = _doc_for(None, docid)
    return send_file(io.BytesIO(render.render_page(d, n, w, boxes=b.get("boxes"))), mimetype="image/png")

import threading, collections
_RUN_LOCKS = collections.defaultdict(threading.RLock)      # one writer per run: uploads in quick succession must not overwrite each other

def _cross_job(rid, prof):
    def work(prog):
        with _RUN_LOCKS[rid]:                               # waits for any earlier job; then reads the run as it is now
            from .verify.cross import cross_validate
            cross_validate(load_run(rid), prof, prog); return {"run_id": rid}
    return jobs.start("cross", work)["id"]

def _ingest_support(saved, cat, prog, lo=0.05, hi=0.85):
    """Read and summarise supporting documents (extraction + per-document counts)."""
    added = []
    for i, (fn, dest) in enumerate(saved):
        prog("ingest", lo + (hi - lo) * i / len(saved), f"Reading {fn}")
        try: d = ingest_file(dest, fn)
        except Exception as e: raise RuntimeError(f"{fn}: {str(e)[:200]}")
        prog("extract", lo + (hi - lo) * (i + 0.6) / len(saved), f"Extracting values from {fn}")
        from .intel.analyze import analyze_cached
        from .verify.cross import _reg_counts
        try: an = analyze_cached(d); facts = len([x for x in an["facts"] if not x["key"].startswith("kv:")])
        except Exception: facts = 0
        try: structs = sum(_reg_counts(d).values())
        except Exception: structs = 0
        added.append({"id": d["id"], "name": fn, "category": cat, "path": str(dest), "npages": d["npages"], "kind": d["kind"], "facts": facts, "structures": structs, "tables": sum(len(p.get("tables", [])) for p in d["pages"])})
    return added

@app.post("/api/runs/<rid>/support")
def support_add(rid):
    """Step 1: register and read the supporting documents (extraction + per-document summary). Cross-validation is a separate, explicit step."""
    cat = request.form.get("category", "other"); saved = []
    for f in request.files.getlist("files"):
        ext = pathlib.Path(f.filename).suffix.lower()
        if ext not in (".pdf", ".docx", ".xlsx", ".xlsm", ".pptx", ".kml", ".kmz", ".dxf", ".csv"):
            return {"error": f"{f.filename}: unsupported file type {ext or '(none)'} — use PDF, DOCX, XLSX, PPTX, KML/KMZ or CSV"}, 400
        fid, dest = save_upload(f); saved.append((f.filename, dest))
    if not saved: return {"error": "No file received"}, 400
    def work(prog):
        added = _ingest_support(saved, cat, prog)
        with _RUN_LOCKS[rid]:
            run = load_run(rid); run.setdefault("support", [])
            for s_ in added:
                if not any(s["id"] == s_["id"] and s["category"] == cat for s in run["support"]): run["support"].append(s_)
            if run.get("cross"): run["cross_stale"] = True
            config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
        return {"run_id": rid, "added": [x["name"] for x in added], "category": cat}
    return {"job": jobs.start("ingest", work)["id"]}

@app.delete("/api/runs/<rid>/support/<docid>")
def support_del(rid, docid):
    with _RUN_LOCKS[rid]:
        run = load_run(rid); run["support"] = [s for s in run.get("support", []) if s["id"] != docid]
        if run.get("cross"): run["cross_stale"] = True
        config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
    return {"ok": True}

@app.post("/api/runs/<rid>/cross-validate")
def cross_run(rid):
    """Step 2: compare every supporting document with the technical schedules (and the DPR) and produce the anomaly report."""
    prof = load_profile(load_run(rid)["profile_id"]); oid = (me()[0] or {}).get("id")
    def work(prog):
        with _RUN_LOCKS[rid]:
            from .verify.cross import cross_validate
            run = cross_validate(load_run(rid), prof, prog); run["cross_stale"] = False
            config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run, default=float))
        n = len([f for f in run["findings"] if f.get("scope") in ("cross", "supporting")])
        officers.notify("cross", rid, f"Cross-validation against the technical schedules is complete: {n} anomalies / discrepancies reported.", to="all", by=oid)
        return {"run_id": rid}
    return {"job": jobs.start("cross", work)["id"]}

@app.post("/api/runs/<rid>/reverify")
def reverify(rid):
    """Re-run the DPR verification in place (e.g. after enabling the officer's own IRC / MoRTH requirement packs); keeps supporting documents, approval and owner."""
    old = load_run(rid); prof = load_profile(old["profile_id"]); llm = llm_from_req(); oid = (me()[0] or {}).get("id")
    dpr = [d for d in old["docs"] if d.get("category", "dpr") == "dpr"]
    paths = [glob.glob(str(config.STORE / "uploads" / d["id"] / "*"))[0] for d in dpr]; names = {p: d["name"] for p, d in zip(paths, dpr)}
    def work(prog):
        nid = verify(prof, paths, llm=llm, progress=prog, names=names)["id"]
        with _RUN_LOCKS[rid]:
            new = load_run(nid); (config.STORE / "runs" / f"{nid}.json").unlink()
            new["id"] = rid
            for k in ("approval", "support", "owner"):
                if k in old: new[k] = old[k]
            config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(new))
            if new.get("support"):
                from .verify.cross import cross_validate
                cross_validate(load_run(rid), prof, prog)
        _after_verify(rid, oid)
        return {"run_id": rid}
    return {"job": jobs.start("verify", work)["id"]}

@app.get("/api/cv/status")
def cv_status(): return jsonify(cv_engines.status(bool(config.GEMINI_KEY)))

@app.post("/api/runs/<rid>/drawing-ocr")
def drawing_ocr(rid):
    run = load_run(rid); eng = request.headers.get("X-CV-Engine", "auto"); b = request.get_json(silent=True) or {}
    limit = int(b.get("limit") or 8)
    ids = [d["id"] for d in run["docs"] if d.get("category") == "drawings" or b.get("all")]
    def work(prog):
        res = {}
        for i, did in enumerate(ids):
            doc = _doc_for(run, did)
            if doc["kind"] != "pdf": continue
            res[did] = cv_engines.ocr_document(doc, eng, limit, lambda s, p, m: prog("ocr", (i + p) / max(1, len(ids)), f"{doc['name'][:30]} · {m}"))
            g = llm_from_req()
            if g.enabled:
                ai = cv_engines.ai_read_document(doc, g, 6, lambda s, p, m: prog("ai", (i + p) / max(1, len(ids)), f"{doc['name'][:30]} · {m}"))
                if ai:
                    with _RUN_LOCKS[rid]:
                        r2 = load_run(rid); r2.setdefault("drawing_ai", {})[did] = ai; r2["cross_stale"] = True
                        config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(r2, default=float))
        return {"run_id": rid, "engines": sorted({r["engine"] for r in res.values()}), "errors": [e for r in res.values() for e in r["errors"]]}
    return {"job": jobs.start("ocr", work)["id"]}

@app.post("/api/runs/<rid>/findings/<fid>/explain")
def explain(rid, fid):
    run = load_run(rid); f = next((x for x in run["findings"] if x["id"] == fid), None) or abort(404)
    g = llm_from_req()
    if not g.enabled: return {"error": "Gemini key not found on the server. Put it in gemini_key.txt (project folder) and restart."}, 400
    from .llm import gemini as G
    try: G.llm_explain(g, [f])
    except Exception as e: return {"error": "Gemini: " + str(e)[:200]}, 400
    if not f.get("ai_observation"):
        return {"error": "No AI review produced: " + (g.errors[-1] if g.errors else "the generated text was rejected by the evidence check (it contained a figure not in the evidence).")}, 400
    config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run, default=float)); return jsonify(f)

@app.get("/api/approval/config")
def appr_cfg(): return jsonify(approval.STAGES)

@app.get("/api/runs/<rid>/report")
def run_report(rid):
    R = approval.report(load_run(rid)); R["ai_summary"] = None
    g = llm_from_req()
    if g.enabled:
        try:
            from .llm import gemini as G
            box = {}
            def _sum():
                try: box["v"] = G.llm_exec_summary(g, R["facts_text"])
                except Exception: pass
            t = threading.Thread(target=_sum, daemon=True); t.start(); t.join(float(os.environ.get("REPORT_AI_TIMEOUT", "8")))   # never let a slow Gemini call block the report
            R["ai_summary"] = box.get("v")
        except Exception: pass
    return jsonify(R)

@app.get("/api/runs/<rid>/approval")
def appr_get(rid):
    run = load_run(rid); a = approval.init(run); config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
    return jsonify({"approval": a, "summary": approval.summary(run), "stages": approval.STAGES})

@app.post("/api/runs/<rid>/approval")
def appr_act(rid):
    o, nm = me(); b = request.get_json(force=True)
    if not o: return {"error": "Sign in as an officer to act on a DPR"}, 401
    with _RUN_LOCKS[rid]:
        run = load_run(rid)
        try: a = approval.act(run, int(b["stage"]), b["action"], o["role"], nm or o["role"], b.get("comment", ""))
        except ValueError as e: return {"error": str(e)}, 400
        a["log"][-1]["officer"] = o["id"]
        config.write_atomic(config.STORE / "runs" / f"{rid}.json", json.dumps(run))
    e = a["log"][-1]; verb = {"approve": "approved", "recommend": "commented on", "return": "returned", "reject": "rejected"}[e["action"]]
    nxt = (" — now with " + approval.STAGES[a["current"]]["name"]) if a["state"] == "in_progress" and e["action"] in ("approve", "return") else (" — workflow " + a["state"] if a["state"] != "in_progress" else "")
    officers.notify("approval", rid, f"{e['actor']} ({e['role']}) {verb} “{', '.join(d['name'] for d in run['docs'] if d.get('category', 'dpr') == 'dpr')[:50]}”{nxt}." + (f" Comment: {e['comment']}" if e["comment"] else ""), to="all", by=o["id"])
    return jsonify({"approval": a, "summary": approval.summary(run), "stages": approval.STAGES})

def _extractions(rid):
    run = load_run(rid); out = []
    for d in run["docs"]:
        doc = _doc_for(run, d["id"]); e = extractor.extract(doc); e["id"] = d["id"]; e["category"] = d.get("category", "dpr"); out.append(e)
    return out

@app.get("/api/runs/<rid>/extraction")
def run_extraction(rid): return jsonify(_extractions(rid))

@app.get("/api/runs/<rid>/extraction.xlsx")
def run_extraction_xlsx(rid): return send_file(io.BytesIO(extractor.to_xlsx(_extractions(rid))), as_attachment=True, download_name=f"dpr_extracted_data_{rid}.xlsx")

@app.get("/api/runs/<rid>/export.<fmt>")
def run_export(rid, fmt):
    r = load_run(rid)
    if request.args.get("scope") == "cross":                  # report of anomalies found by the supporting-document cross-validation only
        fs = [f for f in r["findings"] if f.get("scope") in ("cross", "supporting")]; r = dict(r, findings=fs, stats=dict(r["stats"], total=len(fs)))
    if fmt == "json": return send_file(io.BytesIO(json.dumps(r, indent=1).encode()), mimetype="application/json", as_attachment=True, download_name=f"dpr_review_{rid}.json")
    if fmt == "report": return send_file(io.BytesIO(export.report_docx(approval.report(r))), as_attachment=True, download_name=f"dpr_review_report_{rid}.docx")
    if fmt == "summary": return send_file(io.BytesIO(export.approval_docx(r)), as_attachment=True, download_name=f"dpr_review_summary_{rid}.docx")
    if fmt == "xlsx": return send_file(io.BytesIO(export.to_xlsx(r)), as_attachment=True, download_name=f"dpr_review_{rid}.xlsx")
    if fmt == "docx": return send_file(io.BytesIO(export.to_docx(r)), as_attachment=True, download_name=f"dpr_review_{rid}.docx")
    abort(404)

@app.get("/api/library")
def lib_list(): return jsonify(library.list_packs())

@app.get("/api/library/template.xlsx")
def lib_template(): return send_file(io.BytesIO(library.template_xlsx()), as_attachment=True, download_name="DPR_Saarthi_Standards_Pack_Template.xlsx")

@app.post("/api/library")
def lib_upload():
    f = request.files.get("file") or abort(400)
    fid, dest = save_upload(f); name = request.form.get("name") or pathlib.Path(f.filename).stem
    try:
        pk = library.import_template(dest, name) if f.filename.lower().endswith((".xlsx", ".csv")) else library.import_document(dest, name, f.filename)
    except Exception as e: return {"error": f"{type(e).__name__}: {e}"}, 400
    return jsonify(pk)

@app.patch("/api/library/<pid>")
def lib_patch(pid):
    pk = library.load(pid); b = request.get_json(force=True)
    if "enabled" in b: pk["enabled"] = bool(b["enabled"])
    for rid, st in (b.get("rules") or {}).items():
        for r in pk["rules"]:
            if r["id"] == rid and (st != "approved" or r.get("key")): r["status"] = st
    library.save(pk); return jsonify(pk)

@app.delete("/api/library/<pid>")
def lib_delete(pid): library.delete(pid); return {"ok": True}

from . import alignment as _alignment
# alignment map / KMZ export routes withdrawn from this deployment (module kept for the structures register)
from . import registry as _registry
_registry.register(app, load_run, _extractions)         # structures register + quality panel (additive, read-only)          # alignment map data + KMZ export (additive routes)

@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def ui(path):
    if path and (UI / path).exists(): return send_from_directory(UI, path)
    if (UI / "index.html").exists(): return send_from_directory(UI, "index.html")
    return "UI not built – run ui/build.sh", 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), threaded=True, use_reloader=True, extra_files=[str(p) for p in pathlib.Path(__file__).resolve().parent.rglob("*.py")])
