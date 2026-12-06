"""Digital approval routing and consolidated summary for a review run (DPR Cell workflow)."""
import time, collections, hashlib, json

STAGES = [
    {"id": "piu", "name": "Submission & Field Check", "office": "Project Implementation Unit (PIU)", "roles": ["Manager", "DGM", "Project Director (PD)"], "final_role": "Project Director (PD)",
     "purpose": "Site verification, alignment check and initial recommendation.", "focus": ["Consistency", "Cross-document", "Document integrity"]},
    {"id": "ro", "name": "Regional Vetting", "office": "Regional Office (RO)", "roles": ["Technical Officer", "Regional Officer (CGM/GM)"], "final_role": "Regional Officer (CGM/GM)",
     "purpose": "Scrutiny of technical schedules, SOR rates and state clearances.", "focus": ["Arithmetic", "Completeness", "Cross-document"]},
    {"id": "hq", "name": "Specialized Audit", "office": "DPR Cell & Technical Division (HQ)", "roles": ["Domain Expert", "DGM (DPR Cell)", "GM / CGM (Tech)"], "final_role": "GM / CGM (Tech)",
     "purpose": "Safety / design audit, cost evaluation and HIMS verification.", "focus": ["Technical validation", "Compliance", "Arithmetic"]},
    {"id": "apex", "name": "Final Sanction", "office": "Apex Management (HQ)", "roles": ["Member (Projects/Tech)", "Chairman"], "final_role": "Chairman",
     "purpose": "Final approval and clearance for appraisal committees / bidding.", "focus": []},
]
ALL_ROLES = [r for s in STAGES for r in s["roles"]]

def init(run):
    if "approval" not in run:
        run["approval"] = {"current": 0, "state": "in_progress", "stages": [{"id": s["id"], "status": "pending", "actor": None, "role": None, "comment": "", "at": None} for s in STAGES], "log": []}
        run["approval"]["stages"][0]["status"] = "active"
    return run["approval"]

def summary(run):
    fs = run["findings"]; sev = collections.Counter(f["severity"] for f in fs)
    decided = [f for f in fs if f.get("decision")]
    und_crit = [f for f in fs if f["severity"] == "Critical" and not f.get("decision")]
    und_major = [f for f in fs if f["severity"] == "Major" and not f.get("decision")]
    bydoc = collections.defaultdict(lambda: collections.Counter())
    for f in fs:
        d = next((e for e in f["evidence"] if e.get("role") in ("target", "dpr", "support")), None)
        if d: bydoc[(d["doc"], d.get("doc_category", "dpr"))][f["severity"]] += 1
    cats = collections.Counter(f["category"] for f in fs)
    scope = collections.Counter(f.get("scope", "dpr") for f in fs)
    top = [{"id": f["id"], "severity": f["severity"], "title": f["title"], "category": f["category"], "decision": f.get("decision", "")} for f in fs if f["severity"] in ("Critical", "Major")][:12]
    pts = []
    pts.append(f"{len(fs)} observations across {len(run['docs'])} document(s): {sev.get('Critical',0)} Critical, {sev.get('Major',0)} Major, {sev.get('Minor',0)} Minor, {sev.get('Advisory',0)} Advisory.")
    if cats: pts.append("Most observations relate to " + ", ".join(f"{k} ({v})" for k, v in cats.most_common(3)) + ".")
    if scope.get("cross"): pts.append(f"Cross-validation against supporting documents raised {scope['cross']} observation(s); {scope.get('supporting',0)} more arise inside supporting documents.")
    m = (run.get("cross") or {}).get("matrix", [])
    if m:
        mism = sum(1 for r in m for c in r["support"].values() if not c["match"]); tot = sum(len(r["support"]) for r in m)
        pts.append(f"{tot} parameter comparisons were made against supporting documents; {tot - mism} agree and {mism} differ.")
    pts.append(f"Officer decisions recorded on {len(decided)} of {len(fs)} observations; {len(und_crit)} Critical and {len(und_major)} Major are still undecided.")
    pts.append("Machine-generated observations support, and do not replace, the decision of the competent authority.")
    return {"points": pts, "severity": dict(sev), "categories": dict(cats), "scope": dict(scope), "decided": len(decided), "total": len(fs), "undecided_critical": len(und_crit), "undecided_major": len(und_major),
            "documents": [{"doc": k[0], "category": k[1], **dict(v), "total": sum(v.values())} for k, v in bydoc.items()], "top": top}

def act(run, stage_idx, action, role, name, comment):
    a = init(run); st = a["stages"]
    if a["state"] in ("approved", "rejected"): raise ValueError("Workflow already closed")
    if stage_idx != a["current"]: raise ValueError("Only the current stage can act")
    S = STAGES[stage_idx]
    if role not in S["roles"]: raise ValueError(f"{role} is not an authorised role at this stage")
    if not name.strip(): raise ValueError("Enter the officer's name")
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    sm = summary(run)
    if action == "approve":
        if role != S["final_role"] and stage_idx != 0: raise ValueError(f"Only {S['final_role']} can approve this stage; others may recommend (add a note)")
        if sm["undecided_critical"]: raise ValueError(f"{sm['undecided_critical']} Critical observation(s) still need an officer decision (confirm or dismiss) before approval")
    if action in ("return", "reject") and not comment.strip(): raise ValueError("A comment is required to return or reject")
    entry = {"at": now, "stage": S["id"], "stage_name": S["name"], "role": role, "actor": name.strip(), "action": action, "comment": comment.strip(),
             "snapshot": {"total": sm["total"], "critical": sm["severity"].get("Critical", 0), "major": sm["severity"].get("Major", 0), "undecided_critical": sm["undecided_critical"]}}
    entry["prev"] = a["log"][-1].get("hash", "") if a["log"] else ""
    entry["hash"] = hashlib.sha256((entry["prev"] + json.dumps({k: v for k, v in entry.items() if k not in ("hash",)}, sort_keys=True, default=str)).encode()).hexdigest()[:16]
    a["log"].append(entry)
    if action == "recommend": return a
    st[stage_idx].update({"status": {"approve": "approved", "return": "returned", "reject": "rejected"}[action], "actor": name.strip(), "role": role, "comment": comment.strip(), "at": now})
    if action == "approve":
        if stage_idx == len(STAGES) - 1: a["state"] = "approved"
        else: a["current"] += 1; st[a["current"]]["status"] = "active"
    elif action == "return":
        if stage_idx == 0: st[0]["status"] = "active"
        else: a["current"] -= 1; st[a["current"]]["status"] = "active"; st[stage_idx]["status"] = "pending"
    else: a["state"] = "rejected"
    return a


def verify_log(run):
    """Each approval-log entry carries a hash of its content and of the previous entry; editing or removing an entry breaks the chain."""
    prev = ""; 
    for i, e in enumerate(run.get("approval", {}).get("log", [])):
        if "hash" not in e: prev = ""; continue            # entries written before hashing was introduced
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("prev", "") != prev or hashlib.sha256((prev + json.dumps(body, sort_keys=True, default=str)).encode()).hexdigest()[:16] != e["hash"]:
            return {"ok": False, "broken_at": i + 1}
        prev = e["hash"]
    return {"ok": True, "entries": len(run.get("approval", {}).get("log", []))}

def verdict(run):
    """Is the DPR valid against the IRC / MoRTH-based checks? Indicative only - the competent authority decides."""
    dpr = [f for f in run["findings"] if f.get("scope", "dpr") == "dpr"]
    c = sum(f["severity"] == "Critical" for f in dpr); m = sum(f["severity"] == "Major" for f in dpr); n = len(dpr)
    if c: state, label, why = "not_valid", "Not valid as submitted", f"{c} Critical deviation(s) affect the sanctioned basis and must be resolved first."
    elif m: state, label, why = "revise", "Valid with revisions required", f"No Critical deviations, but {m} Major deviation(s) need correction before acceptance."
    else: state, label, why = "valid", "Valid", "No Critical or Major deviations were found."
    allf = run["findings"]; pc = sum(f["severity"] == "Critical" for f in allf); pm = sum(f["severity"] == "Major" for f in allf); extra = [f for f in allf if f.get("scope") in ("cross", "supporting")]
    pkg = None
    if run.get("support"):
        ps = "not_valid" if pc else "revise" if pm else "valid"
        pkg = {"state": ps, "label": {"not_valid": "Package not valid as submitted", "revise": "Package valid with revisions required", "valid": "Package valid"}[ps], "critical": pc, "major": pm,
               "reason": f"Including the supporting documents and cross-validation: {pc} Critical and {pm} Major observation(s) across {len(allf)}; {sum(f['severity'] == 'Critical' for f in extra)} of the Critical and {sum(f['severity'] == 'Major' for f in extra)} of the Major arise outside the DPR itself.",
               "stale": bool(run.get("cross_stale"))}
    return {"package": pkg, "state": state, "label": label, "reason": why, "critical": c, "major": m, "minor": sum(f["severity"] == "Minor" for f in dpr), "advisory": sum(f["severity"] == "Advisory" for f in dpr), "total": n,
            "basis": "Checked against the built-in IRC / MoRTH standards baseline, the IRC / MoRTH edition catalogue and any requirement packs you enabled. Indicative only - the competent authority decides."}

AREAS = [("Compliance", "IRC / MoRTH codes and editions", "Codes cited, editions, superseded or mixed editions, requirement packs"),
         ("Technical validation", "Design parameters, benchmark tables and formulae", "Values compared with the IRC / MoRTH-based baseline and enabled requirement packs"),
         ("Completeness", "Chapters, sections and required content", "Mandatory chapters, annexures, tables, figures and open items"),
         ("Arithmetic", "Calculations, totals and chainages", "Column totals, length / chainage arithmetic, curve geometry"),
         ("Consistency", "Internal consistency", "Conflicting values, foreign-project text, serial numbers, dates"),
         ("Document integrity", "Document integrity", "Hidden text, unreadable pages, workbook hygiene")]
TYPES = [("dpr", "DPR (main report)"), ("reports", "Supporting reports"), ("schedules", "Technical schedules"), ("drawings", "Drawings & GADs"), ("boq", "BOQ & cost estimates"), ("alignment", "Alignment & curve data"), ("other", "Other / presentations")]
SEV_DEF = {"Critical": "Affects approval: a figure or fact that changes the project's financial or technical basis.", "Major": "Material deviation or inconsistency to be resolved before the DPR can be accepted.",
           "Minor": "Presentation, completeness or hygiene issue to correct in the next revision.", "Advisory": "For the reviewer's awareness; depends on context or an unverifiable source."}
SEVS = ["Critical", "Major", "Minor", "Advisory"]
LIMITS = [
    ("IRC / MoRTH baseline", "The built-in IRC / MoRTH verification rests on the single public reference document and the public IRC edition catalogue available to this prototype, not on the official clause text of the codes, MoRTH Specifications or NHAI circulars. Findings against the baseline show where the DPR departs from that reference; compliance with a specific clause must be confirmed by the officer. Loading official requirement packs through the rule template extends the checks without changing the system."),
    ("Drawings", "Drawing sheets are read through their text layer, OCR and (for DXF) their annotation entities. Geometry is not interpreted: spans, clearances and cross-section dimensions are compared only where they appear as text."),
    ("Recomputation", "Line amounts, totals, units, duplicates and rate outliers are recomputed. Design quantities are not re-derived from drawings, and pavement thickness, traffic projection and economic returns are not recomputed."),
    ("Scope of automation", "Observations are machine-generated to support, not replace, the Principal and Domain Experts and Appraisal Committees. Every finding is marked for officer review."),
]

def report_facts(R):
    """Plain-text facts of a report: the only material the optional AI summary may draw on (it is discarded if it uses a number that is not here)."""
    v, o, X = R["verdict"], R["overall"], R["cross"]
    L = [f"DPR verification result: {v['label']} ({v['critical']} Critical, {v['major']} Major, {v['minor']} Minor, {v['advisory']} Advisory in the DPR itself).",
         f"All observations including supporting documents: {o['Critical']} Critical, {o['Major']} Major, {o['Minor']} Minor, {o['Advisory']} Advisory."]
    for a in R["areas"]:
        if a["total"]: L.append(f"{a['area']}: {a['total']} observation(s).")
    for t in R["types"]:
        if t["supplied"]: L.append(f"{t['label']}: {len(t['documents'])} document(s), {sum(t['counts'].values()) if t['counts'] else 0} observation(s).")
    if X["done"]: L.append(f"Cross-validation against the technical schedules: {X['discrepancies']} discrepancies between documents, {X['completeness_observations']} completeness observations, {X['inside_documents']} observations inside supporting documents.")
    return " ".join(L)

def report(run):
    """Consolidated review report: IRC / MoRTH verification → per document-type analysis → cross-validation → final severity classes."""
    a = init(run); fs = run["findings"]; v = verdict(run)
    cnt = lambda L: {s: sum(f["severity"] == s for f in L) for s in SEVS}
    top = lambda L, n=5: [{"id": f["id"], "severity": f["severity"], "title": f["title"], "decision": f.get("decision", "")} for f in sorted(L, key=lambda f: (SEVS.index(f["severity"]) if f["severity"] in SEVS else 9, -f.get("confidence", 0)))[:n]]
    dpr = [f for f in fs if f.get("scope", "dpr") == "dpr"]
    areas = []
    for cat, label, hint in AREAS:
        L = [f for f in dpr if f["category"] == cat]
        areas.append({"area": label, "hint": hint, "counts": cnt(L), "total": len(L), "top": top(L, 3)})
    X = run.get("cross") or {}; S = X.get("schedule") or {}; M = X.get("matrix", [])
    xs = [f for f in fs if f.get("scope") in ("cross", "supporting")]
    mism = sum(1 for r in M for c in r["support"].values() if not c["match"]); tot = sum(len(r["support"]) for r in M)
    cross = {"done": bool(X), "stale": bool(run.get("cross_stale")), "has_schedule": bool(S.get("anchor")), "anchor": S.get("anchor", []), "documents_compared": len(S.get("docs", [])),
             "schedule_observations": S.get("observations", 0), "completeness_observations": S.get("completeness", 0), "parameter_comparisons": tot, "parameter_mismatches": mism,
             "discrepancies": sum(f.get("scope") == "cross" for f in xs), "inside_documents": sum(f.get("scope") == "supporting" for f in xs), "counts": cnt(xs),
             "classes": S.get("classes", []), "top": top([f for f in xs if "schedule-anchor" in (f.get("tags") or [])] or xs, 6)}
    shown = {x["id"] for a_ in areas for x in a_["top"]} | {x["id"] for x in cross["top"]}
    docs = {d["id"]: d for d in run["docs"]}; sup = {s["id"]: s for s in run.get("support", [])}
    def owner(f):
        e = next((e for e in f["evidence"] if e.get("role") in ("target", "dpr", "support") and e.get("docid") in docs), None)
        return e["docid"] if e else None
    bydoc = {}
    for f in fs:
        o = owner(f)
        if o: bydoc.setdefault(o, []).append(f)
    types = []
    for key, label in TYPES:
        items = []
        for d in run["docs"]:
            if (d.get("category") or "dpr") != key: continue
            L = bydoc.get(d["id"], []); s = sup.get(d["id"], {})
            items.append({"name": d["name"], "pages": d["npages"], "kind": d["kind"], "parameters": s.get("facts"), "structures": s.get("structures"), "tables": s.get("tables"), "counts": cnt(L), "total": len(L),
                          "top": top([f for f in L if f["id"] not in shown and key != "dpr"], 3), "elsewhere": sum(1 for f in L if f["id"] in shown or key == "dpr")})
        types.append({"key": key, "label": label, "supplied": bool(items), "documents": items, "counts": cnt([f for it in items for f in bydoc.get(next(i for i, d in docs.items() if d["name"] == it["name"]), [])]) if items else {}})
    by_scope = {"DPR verification": cnt(dpr), "Cross-document discrepancies": cnt([f for f in xs if f.get("scope") == "cross"]), "Inside supporting documents": cnt([f for f in xs if f.get("scope") == "supporting"])}
    overall = cnt(fs); decided = sum(1 for f in fs if f.get("decision"))
    und = [f for f in fs if f["severity"] in ("Critical", "Major") and not f.get("decision")]
    if overall["Critical"]: concl = f"{overall['Critical']} Critical observation(s) affect the sanctioned basis; the DPR should not proceed until they are resolved."
    elif overall["Major"]: concl = f"No Critical observations, but {overall['Major']} Major observation(s) need resolution before acceptance."
    else: concl = "No Critical or Major observations were found."
    facts_text = report_facts({"verdict": v, "overall": overall, "cross": cross, "areas": areas, "types": types, "by_scope": by_scope})
    return {"facts_text": facts_text, "title": ", ".join(d["name"] for d in run["docs"] if (d.get("category") or "dpr") == "dpr"), "created": run["created"], "verified_against": run["profile_name"], "verdict": v, "verification": {"areas": areas, "counts": cnt(dpr), "total": len(dpr)},
            "types": types, "cross": cross, "classes": [{"severity": s, "definition": SEV_DEF[s], "total": overall[s], **{k: by_scope[k][s] for k in by_scope}} for s in SEVS], "scopes": list(by_scope),
            "final": {"total": len(fs), "conclusion": concl, "decided": decided, "undecided_critical_major": len(und), "workflow": a["state"], "stage": STAGES[a["current"]]["name"]},
            "log_integrity": verify_log(run), "limitations": [{"title": a, "text": b} for a, b in LIMITS], "disclaimer": run.get("disclaimer", "")}
