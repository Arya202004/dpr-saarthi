"""Evidence linking: every observation → document, chapter/section, page, table / drawing reference, extracted value, requirement relied upon."""
from ..intel.structure import section_of, chapter_of

def enrich(findings, docs, intel, cat_of=None):
    byid = {d["id"]: d for d in docs}
    for f in findings:
        for e in f["evidence"]:
            d = byid.get(e.get("docid"))
            if not d: continue
            e["doc_category"] = (cat_of or {}).get(d["id"], e.get("doc_category", "dpr"))
            pg = e.get("page")
            ol = (intel.get(d["id"]) or {}).get("outline")
            if ol and pg and d["kind"] in ("pdf", "docx"):
                c, s = chapter_of(ol, pg), section_of(ol, pg)
                if c: e["chapter"] = f"{c['num']} {c['title']}".strip()
                if s and (not c or s is not c): e["section"] = f"{s['num']} {s['title']}".strip()
            elif d["kind"] in ("xlsx", "pptx") and pg and pg <= len(d["pages"]):
                e["chapter"] = d["pages"][pg - 1].get("label") or ("sheet" if d["kind"] == "xlsx" else "slide") + f" {pg}"
            if pg and pg <= len(d["pages"]):
                dr = d["pages"][pg - 1].get("drawing")
                if dr: e["drawing_ref"] = " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in dr.items())
    return findings

import re
from ..intel.textutil import norm_tokens
from ..intel.codes import extract_codes

SYNTH = re.compile(r"^(recomputed sum|\d+ headings scanned|calculated|page \d+ has)", re.I)

def verify_quotes(findings, docs):
    """Provenance guard: every quoted evidence string must be found on the cited page of the cited document. Findings with unverifiable evidence are flagged."""
    byid = {d["id"]: d for d in docs}; cache = {}
    for f in findings:
        ok_all = True; checked = 0
        for e in f["evidence"]:
            d = byid.get(e.get("docid")); q = (e.get("quote") or "").strip()
            if not d or not e.get("page") or not q or SYNTH.match(q) or e.get("role") == "other": e["verified"] = None; continue
            k = (d["id"], e["page"])
            if k not in cache: cache[k] = set(norm_tokens(d["pages"][e["page"] - 1].get("text", "")))
            qt = [t for t in norm_tokens(q)]
            if len(qt) < 3: e["verified"] = None; continue
            ok = bool(qt) and sum(1 for t in qt if t in cache[k]) / len(qt) >= 0.6
            e["verified"] = ok; checked += 1; ok_all &= ok
        f["grounded"] = (True if ok_all else False) if checked else None
        if checked and not ok_all: f["confidence"] = round(f["confidence"] * 0.8, 2); f.setdefault("tags", []).append("evidence-unverified")
    return findings

REASON = {
    "Critical": "Affects approval: a figure or fact that changes the project's financial or technical basis (e.g. a stated total, cost, length or lane configuration that disagrees with its source).",
    "Major": "Material deviation or inconsistency that must be resolved before the DPR can be accepted, but does not by itself change the sanctioned basis.",
    "Minor": "Presentation, completeness or hygiene issue that should be corrected in the next revision.",
    "Advisory": "For the reviewer's awareness; depends on context or on a source that could not be verified officially.",
}
CHECK_REASON = {
    "arith.column_total": "A total that disagrees with its items changes quantities / costs used for sanction.",
    "chainage.length_mismatch": "Length and chainages must agree; schedules and quantities are derived from them.",
    "chainage.extent_conflict": "The project extent defines scope and cost; conflicting extents put the whole package basis in doubt.",
    "chainage.extent_vs_length": "The stated project length drives cost per km and scope; it must equal the end minus start chainage.",
    "contamination.nh": "Text from another project suggests copied content; its data may not apply to this corridor.",
    "geometry.curve_length": "Curve geometry feeds alignment, quantities and design-speed checks.",
    "structure.missing_chapter": "Mandatory content expected in a DPR is absent.",
    "code.mixed_edition": "Design basis may combine incompatible editions of a code.",
}
def attach_reason(findings):
    for f in findings:
        base = REASON.get(f["severity"], "")
        f["severity_reason"] = CHECK_REASON.get(f["check"], "") + (" " if CHECK_REASON.get(f["check"]) else "") + base
    return findings

def attach_clauses(findings, ref_doc):
    """Where the benchmark comes from the reference DPR, record the IRC/MoRTH codes that the reference itself cites on that page (basis relied upon)."""
    by_page = {}
    if ref_doc.get("code_pages"):
        for pg, L in ref_doc["code_pages"].items(): by_page[int(pg)] = L
    else:
        for c in extract_codes(ref_doc): by_page.setdefault(c["page"], []).append(c)
    for f in findings:
        for e in f["evidence"]:
            if e.get("role") == "reference" and e.get("page") in by_page:
                cs = by_page[e["page"]]; names = sorted({f"{c['code']}" + (f":{c['edition']}" if c["edition"] else "") for c in cs})[:4]
                r = f["requirement"]; r["cited_codes"] = names; r["clause_note"] = f"The IRC / MoRTH baseline cites {', '.join(names)} on p. {e.get('plabel') or e['page']} where this requirement appears."
                break
    return findings
