"""Standards Library: officer-supplied IRC / MoRTH packs. Two ways in:
 1. Filled template (XLSX/CSV)  -> authoritative rows, enforced when enabled.
 2. Source document (PDF/DOCX)  -> auto-extracted *candidate* rules; nothing is enforced until an officer approves it."""
import io, json, re, uuid, time, csv
from . import config

OPS = [">=", "<=", "==", ">", "<"]
SEVS = ["Critical", "Major", "Minor", "Advisory"]
RULE_COLS = ["rule_id", "code", "edition", "clause", "parameter_key", "operator", "value", "unit", "severity", "applies_to", "requirement_text"]
CODE_COLS = ["code", "title", "edition", "status", "source_note"]

def _dir():
    d = config.STORE / "library"; d.mkdir(parents=True, exist_ok=True); return d

def template_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    from .intel.params import LEX
    wb = Workbook(); ws = wb.active; ws.title = "Instructions"
    for line in ["DPR Saarthi – Standards Pack Template",
                 "1. Fill 'Codes' with each IRC / MoRTH document you are supplying (one row per edition).",
                 "2. Fill 'Rules' with checkable requirements. Each rule compares ONE design parameter (see 'ParameterKeys') with a value.",
                 "3. clause = the clause/table number in your document (e.g. 'Cl. 5.3.1' or 'Table 2.1') – it is shown to reviewers as the basis.",
                 "4. operator: >=  <=  ==  >  <   (the submitted value must satisfy 'submitted  operator  value').",
                 "5. severity: Critical / Major / Minor / Advisory.   applies_to: free text, e.g. 'Four-lane NH, plain terrain' (shown to the officer).",
                 "6. Upload the file in Standards Library. Rules are enforced only while the pack is enabled; the source is shown as 'officer-supplied'.",
                 "Only rows with a valid parameter_key, operator and numeric value are enforced. Others are kept as reference text.",
                 "Rows in the example (marked EXAMPLE) are ignored – delete them or replace them."]:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=14); ws.column_dimensions["A"].width = 130
    c = wb.create_sheet("Codes"); c.append(CODE_COLS)
    c.append(["IRC:SP:84", "EXAMPLE – Manual for Four Laning of Highways", "2019", "current", "Supplied by NHAI officer"])
    r = wb.create_sheet("Rules"); r.append(RULE_COLS)
    r.append(["EXAMPLE-1", "IRC:SP:84", "2019", "Cl. 2.x (example)", "design_speed", ">=", 100, "km/h", "Major", "Four-lane NH, plain terrain", "EXAMPLE – design speed shall not be less than 100 km/h"])
    k = wb.create_sheet("ParameterKeys"); k.append(["parameter_key", "meaning", "unit"])
    for key, label, klass, unit, _ in LEX: k.append([key, label, unit])
    dv = DataValidation(type="list", formula1='"' + ",".join(OPS) + '"', allow_blank=True); r.add_data_validation(dv); dv.add("F2:F500")
    dv2 = DataValidation(type="list", formula1='"' + ",".join(SEVS) + '"', allow_blank=True); r.add_data_validation(dv2); dv2.add("I2:I500")
    dv3 = DataValidation(type="list", formula1=f"=ParameterKeys!$A$2:$A${len(LEX)+1}", allow_blank=True); r.add_data_validation(dv3); dv3.add("E2:E500")
    for s in (c, r, k):
        for cell in s[1]: cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="1F2A44")
        for col in "ABCDEFGHIJK": s.column_dimensions[col].width = 24
    b = io.BytesIO(); wb.save(b); return b.getvalue()

def _num(v):
    try: return float(str(v).replace(",", "").strip())
    except Exception: return None

def import_template(path, name):
    from .intel.params import LEXMAP
    rules, codes, warn = [], [], []
    if str(path).lower().endswith(".csv"):
        rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
        data = {"Rules": rows, "Codes": []}
    else:
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True); data = {}
        for sh in ("Codes", "Rules"):
            if sh not in wb.sheetnames: data[sh] = []; continue
            it = wb[sh].iter_rows(values_only=True); hdr = [str(h or "").strip() for h in next(it, [])]
            data[sh] = [dict(zip(hdr, ["" if v is None else v for v in row])) for row in it if any(v not in (None, "") for v in row)]
    for row in data["Codes"]:
        if not row.get("code") or str(row.get("title", "")).startswith("EXAMPLE"): continue
        codes.append({"code": str(row["code"]).strip(), "title": str(row.get("title", "")), "edition": str(row.get("edition", "")).strip(), "status": str(row.get("status", "")), "note": str(row.get("source_note", ""))})
    for i, row in enumerate(data["Rules"], 2):
        rid = str(row.get("rule_id") or f"U{i-1:03d}").strip()
        if rid.upper().startswith("EXAMPLE") or str(row.get("requirement_text", "")).startswith("EXAMPLE"): continue
        key, op, val = str(row.get("parameter_key", "")).strip(), str(row.get("operator", "")).strip(), _num(row.get("value"))
        enforce = key in LEXMAP and op in OPS and val is not None
        if not enforce: warn.append(f"Rules row {i} ({rid}): not enforceable (needs valid parameter_key, operator and numeric value) – stored as text only")
        sev = str(row.get("severity", "Major")).strip().title(); sev = sev if sev in SEVS else "Major"
        rules.append({"id": rid, "code": str(row.get("code", "")).strip(), "edition": str(row.get("edition", "")).strip(), "clause": str(row.get("clause", "")).strip(), "key": key if enforce else "",
                      "op": op if enforce else "", "value": val if enforce else None, "unit": str(row.get("unit", "")), "severity": sev, "applies_to": str(row.get("applies_to", "")),
                      "text": str(row.get("requirement_text", "")), "status": "approved" if enforce else "reference-only"})
    return _save(name, "template", rules, codes, warn)

def import_document(path, name, filename):
    """PDF/DOCX -> candidate rules. Nothing is enforced until an officer approves each rule."""
    from .ingest import ingest_file
    from .intel.analyze import analyze_doc, key_for_rule
    doc = ingest_file(path, filename)
    a = analyze_doc(doc, rules=True)
    code = None
    m = re.search(r"(IRC)[\s:\-_.]*(SP)?[\s:\-_.]*(\d{1,3})", filename + " " + (doc["pages"][0]["text"][:400] if doc["pages"] else ""), re.I)
    if m: code = f"IRC:{'SP:' if m.group(2) else ''}{int(m.group(3))}"
    ed = re.search(r"(19|20)\d{2}", filename); edition = ed.group(0) if ed else ""
    rules = []
    for r in a["rules"]:
        key = key_for_rule(r)
        if r["kind"] != "numeric" or not key or not r.get("op"): continue
        rules.append({"id": f"D{len(rules)+1:03d}", "code": code or (r["codes"][0] if r["codes"] else ""), "edition": edition, "clause": (r["clause"][0] if r["clause"] else f"p. {r.get('plabel') or r['page']}"),
                      "key": key, "op": r["op"], "value": r["value"], "unit": r["unit"], "severity": "Major", "applies_to": "", "text": r["text"], "page": r["page"], "status": "candidate"})
    codes = [{"code": code or filename, "title": filename, "edition": edition, "status": "supplied", "note": "auto-extracted from the uploaded document"}]
    warn = [f"{len(rules)} candidate rule(s) extracted automatically from the text; review and enable the ones that are correct. Candidates are NOT enforced."]
    return _save(name, "document", rules, codes, warn)

def _save(name, kind, rules, codes, warn):
    pk = {"id": uuid.uuid4().hex[:8], "name": name, "kind": kind, "created": time.strftime("%Y-%m-%d %H:%M"), "enabled": True, "source": "officer-supplied", "codes": codes, "rules": rules, "warnings": warn}
    (_dir() / f"{pk['id']}.json").write_text(json.dumps(pk)); return pk

def load(pid): return json.loads((_dir() / f"{pid}.json").read_text())
def save(pk): (_dir() / f"{pk['id']}.json").write_text(json.dumps(pk))
def list_packs(): return [json.loads(f.read_text()) for f in sorted(_dir().glob("*.json"), key=lambda p: -p.stat().st_mtime)]
def delete(pid): (_dir() / f"{pid}.json").unlink(missing_ok=True)
def enabled_packs(): return [p for p in list_packs() if p.get("enabled")]
