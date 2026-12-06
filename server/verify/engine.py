import time, collections, json, uuid
from .. import config
from ..ingest import ingest_file
from ..intel.analyze import analyze_doc, analyze_cached
from ..llm import gemini as G
from .common import Ctx
from .evidence import enrich, verify_quotes, attach_reason, attach_clauses
from . import checks_struct as S, checks_data as D, checks_integrity as I, checks_estimate as E

SEV_ORDER = {"Critical": 0, "Major": 1, "Minor": 2, "Advisory": 3, "Info": 4}

def _run(ctx, fns, progress=None, base=0.0, span=1.0):
    for i, fn in enumerate(fns):
        if progress: progress("verify", base + span * i / len(fns), fn.__name__.replace("check_", "").replace("_", " "))
        try: fn(ctx)
        except Exception as e:
            ctx.findings.append({"id": "ERR", "check": "engine." + fn.__name__, "category": "System", "severity": "Info", "title": f"Check {fn.__name__} skipped", "description": f"{type(e).__name__}: {str(e)[:140]}",
                                 "evidence": [], "requirement": {}, "action": "", "confidence": 0, "status": "internal", "tags": ["engine"]})

def reference_health(profile, doc, a):
    """Run benchmark-free checks on the reference: even a verified DPR is not guaranteed flawless, and reviewers should know."""
    ctx = Ctx(dict(profile, _doc=doc), [doc], {doc["id"]: dict(a, outline=a["outline"])})
    _run(ctx, I.ALL)
    return [f for f in ctx.findings if f["id"] != "ERR" and f["severity"] in ("Critical", "Major", "Minor")][:60]

def verify(profile, paths, llm=None, progress=None, names=None):
    from ..ingest import file_id
    t0 = time.time()
    def P(stage, pct, msg=""):
        if progress: progress(stage, pct, msg)
    docs, intel = [], {}
    for i, path in enumerate(paths):
        nm = (names or {}).get(str(path)) or str(path).split("/")[-1]
        P("ingest", 0.02 + 0.4 * i / len(paths), f"Reading {nm}")
        d = ingest_file(path, nm, progress=lambda a, b, i=i: P("ingest", 0.02 + 0.4 * (i + a / max(1, b)) / len(paths), f"{nm}: page {a}/{b}"))
        docs.append(d)
    P("structure", 0.45, "Extracting structure, parameters, citations")
    for d in docs: intel[d["id"]] = analyze_cached(d)
    from ..profile import load_profile
    if profile["source"].get("builtin"):
        ref_doc = {"id": "baseline", "name": profile["source"]["name"], "kind": "baseline", "npages": profile["npages"], "pages": [], "code_pages": profile.get("code_pages", {})}
    else: ref_doc = ingest_file(profile["source"].get("path") or _src_path(profile), profile["source"]["name"])
    from .. import library
    prof = dict(profile, _doc=ref_doc, _library=library.enabled_packs())
    ctx = Ctx(prof, docs, intel)
    fns = [S.check_structure, S.check_inventory, D.check_params, D.check_std_tables, D.check_rules, D.check_codes, D.check_formulae, D.check_irc_library, D.check_library] + I.ALL + E.ALL
    _run(ctx, fns, progress, 0.55, 0.35)
    fs = [f for f in ctx.findings]
    # de-duplicate identical title+evidence and rank
    seen, out = set(), []
    for f in fs:
        k = (f["check"], f["title"], f["evidence"][0]["page"] if f["evidence"] else 0)
        if k in seen: continue
        seen.add(k); out.append(f)
    out.sort(key=lambda f: (SEV_ORDER.get(f["severity"], 9), -f["confidence"]))
    for i, f in enumerate(out, 1): f["id"] = f"OBS-{i:03d}"
    enrich(out, docs, intel); verify_quotes(out, docs); attach_reason(out); attach_clauses(out, ref_doc)
    for f in out: f["scope"] = "dpr"
    P("finalise", 0.97, "Building coverage map")
    heat = {d["id"]: {} for d in docs}
    for f in out:
        for e in f["evidence"]:
            if e.get("role") == "target" and e.get("docid") in heat and e.get("page"):
                h = heat[e["docid"]].setdefault(e["page"], {"n": 0, "worst": 9}); h["n"] += 1; h["worst"] = min(h["worst"], SEV_ORDER.get(f["severity"], 9))
    stats = {"total": len(out), "by_severity": dict(collections.Counter(f["severity"] for f in out)), "by_category": dict(collections.Counter(f["category"] for f in out)),
             "pages": sum(d["npages"] for d in docs), "tables": sum(len(p.get("tables", [])) for d in docs for p in d["pages"]), "facts": sum(len(intel[d["id"]]["facts"]) for d in docs),
             "seconds": round(time.time() - t0, 1), "grounded": sum(1 for f in out if f.get("grounded")), "ungrounded": sum(1 for f in out if f.get("grounded") is False and "evidence-unverified" in f.get("tags", []))}
    run = {"id": uuid.uuid4().hex[:10], "profile_id": profile["id"], "profile_name": profile["name"], "created": time.strftime("%Y-%m-%d %H:%M"),
           "docs": [{"id": d["id"], "name": d["name"], "kind": d["kind"], "category": "dpr", "npages": d["npages"], "mix": __import__("server.intel.analyze", fromlist=["x"]).content_mix(d)} for d in docs],
           "support": [], "findings": out, "stats": stats, "heat": heat, "llm": {"used": bool(llm and llm.enabled), "calls": llm.calls if llm else 0, "cached": llm.cached if llm else 0, "model": llm.model if llm else None},
           "disclaimer": "All machine-generated observations are for review by the NHAI officer and do not constitute approval or rejection."}
    config.write_atomic(config.STORE / "runs" / f"{run['id']}.json", json.dumps(run, default=float))
    P("done", 1.0, "Review ready")
    return run

def _src_path(profile):
    from .. import config as C
    import glob
    cands = glob.glob(str(C.STORE / "uploads" / profile["source"]["id"] / "*"))
    return cands[0]
