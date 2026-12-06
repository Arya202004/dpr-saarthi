import io, json
def to_xlsx(run):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook(); ws = wb.active; ws.title = "Observations"
    hdr = ["ID", "Severity", "Category", "Observation", "Details", "Document", "Document type", "Chapter / section", "Page", "Table / drawing ref", "Value extracted", "Evidence (quote)", "Compared with (document · page · value)", "Requirement / clause relied upon", "Basis status", "Suggested action", "Confidence", "Status", "Officer decision"]
    ws.append(hdr)
    col = {"Critical": "FF4D5E", "Major": "FF9F43", "Minor": "F7D154", "Advisory": "6CB6FF"}
    for f in run["findings"]:
        t = next((e for e in f["evidence"] if e.get("role") in ("target", "dpr")), f["evidence"][0] if f["evidence"] else {})
        o = next((e for e in f["evidence"] if e is not t and e.get("role") in ("support", "reference", "target", "dpr")), {})
        ws.append([f["id"], f["severity"], f["category"], f["title"], f["description"], t.get("doc", ""), t.get("doc_category", "dpr"), " › ".join(x for x in (t.get("chapter"), t.get("section")) if x), t.get("plabel") or t.get("page", ""),
                   " · ".join(x for x in (t.get("table"), t.get("drawing_ref")) if x), t.get("value", ""), (t.get("quote") or "")[:300], (f"{o.get('doc','')} · p.{o.get('plabel') or o.get('page','')} · {o.get('value','')}" if o else ""),
                   (f.get("requirement") or {}).get("text", ""), (f.get("requirement") or {}).get("status", ""), f.get("action", ""), f["confidence"], f["status"], f.get("decision", "")])
        ws.cell(ws.max_row, 2).fill = PatternFill("solid", fgColor=col.get(f["severity"], "DDDDDD"))
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F2A44")
    for i, w in enumerate([9, 10, 18, 46, 60, 26, 14, 30, 8, 28, 14, 46, 38, 40, 18, 46, 11, 18, 16], 1): ws.column_dimensions[__import__('openpyxl').utils.get_column_letter(i)].width = w
    for r in ws.iter_rows(min_row=2):
        for c in r: c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    s = wb.create_sheet("Summary")
    for k, v in [("Verified against", run["profile_name"]), ("Generated", run["created"]), ("Pages analysed", run["stats"]["pages"]), ("Tables analysed", run["stats"]["tables"]), ("Observations", run["stats"]["total"])] + list(run["stats"]["by_severity"].items()):
        s.append([k, v])
    s.append([]); s.append([run["disclaimer"]])
    b = io.BytesIO(); wb.save(b); return b.getvalue()

def approval_docx(run):
    from docx import Document
    from .. import approval as A
    a = A.init(run); sm = A.summary(run)
    d = Document(); d.add_heading("DPR Review Summary & Approval Record", 0)
    d.add_paragraph(f"Reference profile: {run['profile_name']}   |   Generated: {run['created']}   |   Workflow state: {a['state']}")
    d.add_heading("Summary", 1)
    for p in sm["points"]: d.add_paragraph(p, style="List Bullet")
    d.add_heading("Key observations (Critical / Major)", 1)
    for t in sm["top"]: d.add_paragraph(f"{t['id']} [{t['severity']}] {t['title']} — {t['decision'] or 'undecided'}", style="List Bullet")
    d.add_heading("Approval trail", 1)
    for e in a["log"]: d.add_paragraph(f"{e['at']} · {e['stage_name']} · {e['role']} ({e['actor']}) · {e['action'].upper()}" + (f" — {e['comment']}" if e["comment"] else ""), style="List Bullet")
    if not a["log"]: d.add_paragraph("No actions recorded yet.")
    b = io.BytesIO(); d.save(b); return b.getvalue()

def to_docx(run):
    from docx import Document
    d = Document(); d.add_heading("DPR Review – Machine-assisted observations", 0)
    d.add_paragraph(f"Reference profile: {run['profile_name']}   |   Generated: {run['created']}")
    d.add_paragraph(run["disclaimer"])
    d.add_heading("Summary", 1)
    for k, v in run["stats"]["by_severity"].items(): d.add_paragraph(f"{k}: {v}", style="List Bullet")
    for sev in ("Critical", "Major", "Minor", "Advisory"):
        fs = [f for f in run["findings"] if f["severity"] == sev]
        if not fs: continue
        d.add_heading(f"{sev} observations ({len(fs)})", 1)
        for f in fs:
            d.add_heading(f"{f['id']} – {f['title']}", 3)
            d.add_paragraph(f["description"])
            for e in f["evidence"][:3]: d.add_paragraph(f"[{e.get('role')}] {e.get('doc')} p.{e.get('plabel') or e.get('page')}: “{(e.get('quote') or '')[:200]}”", style="List Bullet")
            if f.get("requirement", {}).get("text"): d.add_paragraph(f"Basis: {f['requirement']['text']} ({f['requirement'].get('status','')})")
            if f.get("action"): d.add_paragraph(f"Suggested action: {f['action']}")
    b = io.BytesIO(); d.save(b); return b.getvalue()

def report_docx(R):
    """Consolidated review report as a Word document (same content as the Review Report page)."""
    from docx import Document
    d = Document(); d.add_heading("DPR Review Report", 0)
    d.add_paragraph(f"DPR: {R['title']}\nReview generated: {R['created']}\nVerified against: {R['verified_against']}")
    v = R["verdict"]; d.add_heading("1. IRC / MoRTH verification", 1)
    d.add_paragraph(f"Result: {v['label']}. {v['reason']}"); d.add_paragraph(v["basis"])
    t = d.add_table(rows=1, cols=6); t.style = "Light Grid Accent 1"
    for i, h in enumerate(["Verification area", "Critical", "Major", "Minor", "Advisory", "Total"]): t.rows[0].cells[i].text = h
    for a in R["verification"]["areas"]:
        c = t.add_row().cells; c[0].text = a["area"]
        for i, k in enumerate(["Critical", "Major", "Minor", "Advisory"]): c[i + 1].text = str(a["counts"][k])
        c[5].text = str(a["total"])
    d.add_paragraph()
    for a in R["verification"]["areas"]:
        for x in a["top"]: d.add_paragraph(f"[{x['severity']}] {x['id']} – {x['title']}", style="List Bullet")
    d.add_heading("2. Analysis summary by document type", 1)
    for ty in R["types"]:
        d.add_heading(ty["label"], 2)
        if not ty["supplied"]: d.add_paragraph("Not supplied."); continue
        for it in ty["documents"]:
            c = it["counts"]; d.add_paragraph(f"{it['name']} — {it['pages']} pages" + (f", {it['parameters']} parameters, {it['structures']} structure rows" if it.get("parameters") is not None else "") + f". Observations: {c['Critical']} Critical, {c['Major']} Major, {c['Minor']} Minor, {c['Advisory']} Advisory.")
            for x in it["top"]: d.add_paragraph(f"[{x['severity']}] {x['id']} – {x['title']}", style="List Bullet")
    X = R["cross"]; d.add_heading("3. Cross-validation against the technical schedules", 1)
    if not X["done"]: d.add_paragraph("Cross-validation has not been run.")
    else:
        d.add_paragraph(("Anchor: " + ", ".join(X["anchor"])) if X["has_schedule"] else "No technical schedule was supplied; documents were compared with the DPR only.")
        d.add_paragraph(f"{X['documents_compared']} document(s) compared; {X['discrepancies']} discrepancies between documents, {X['completeness_observations']} completeness observations, {X['inside_documents']} anomalies inside documents; {X['parameter_mismatches']} of {X['parameter_comparisons']} parameter comparisons differ.")
        for x in X["top"]: d.add_paragraph(f"[{x['severity']}] {x['id']} – {x['title']}", style="List Bullet")
    d.add_heading("4. Final severity classes", 1)
    t = d.add_table(rows=1, cols=6); t.style = "Light Grid Accent 1"
    for i, h in enumerate(["Class", "Meaning", "Total"] + R["scopes"]): t.rows[0].cells[i].text = h
    for c in R["classes"]:
        r = t.add_row().cells; r[0].text = c["severity"]; r[1].text = c["definition"]; r[2].text = str(c["total"])
        for i, k in enumerate(R["scopes"]): r[3 + i].text = str(c[k])
    f = R["final"]; d.add_paragraph(); d.add_paragraph(f"{f['total']} observations in total. {f['conclusion']} Officer decisions recorded on {f['decided']}; {f['undecided_critical_major']} Critical/Major still undecided. Approval workflow: {f['workflow']} (stage: {f['stage']}).")
    if v.get("package"): d.add_paragraph(f"{v['package']['label']}. {v['package']['reason']}")
    d.add_heading("5. Scope and limitations", 1)
    for l in R.get("limitations", []): d.add_paragraph(f"{l['title']}. {l['text']}", style="List Bullet")
    d.add_paragraph(R["disclaimer"] or "Machine-generated observations support, and do not replace, the decision of the competent authority.")
    b = io.BytesIO(); d.save(b); return b.getvalue()
