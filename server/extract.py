"""Structured extraction register (requirement i): everything pulled from a document, with page references."""
import re, io
from .intel import chainage as CH
from .intel.analyze import analyze_doc
from .intel.codes import extract_codes
from .verify.checks_integrity import CLASSES, _num

def extract(doc, a=None):
    a = a or analyze_doc(doc)
    facts = [{"parameter": f.get("label") or f["key"], "key": f["key"], "value": f["value"], "unit": f.get("unit", ""), "page": f.get("plabel") or f["page"], "section": f.get("section", ""), "quote": (f.get("quote") or "")[:200]}
             for f in a["facts"] if not f["key"].startswith("kv:")]
    tables, structures, boq = [], [], []
    for p in doc["pages"]:
        if "hidden-sheet" in p["flags"]: continue
        for t in p.get("tables", []):
            rows = t["rows"]; 
            if not rows: continue
            tables.append({"page": p.get("label") or p["n"], "caption": t.get("caption") or "", "rows": len(rows), "cols": max(len(r) for r in rows), "method": t.get("method", ""), "preview": " | ".join(c for c in rows[0] if c)[:140]})
            for r in rows:
                j = " ".join(str(c or "") for c in r); m = CH.CH.search(j)
                if m:
                    cls = next((c for c, rx in CLASSES if re.search(rx, j + " " + (t.get("caption") or ""), re.I)), None)
                    if cls: structures.append({"type": cls, "chainage": CH.fmt(CH.parse_ch(m.group(0))), "page": p.get("label") or p["n"], "table": t.get("caption") or "", "row": " | ".join(c for c in r if c)[:200]})
            if re.search(r"boq|bill of quant|cost|amount|rate|estimate|abstract", (t.get("caption") or "") + " " + (p.get("label") or "") + " " + " ".join(str(c or "") for c in rows[0]), re.I) or doc["kind"] == "xlsx":
                for r in rows:
                    if r and re.match(r"^\s*(grand\s+total|total|sub[\s\-]*total)\b", next((c for c in r if c), ""), re.I):
                        nums = [_num(c) for c in r[1:] if _num(c) is not None]
                        if nums: boq.append({"sheet/page": p.get("label") or p["n"], "item": next((c for c in r if c), ""), "amount": max(nums), "row": " | ".join(c for c in r if c)[:180]})
    drawings = []
    for p in doc["pages"]:
        d = p.get("drawing")
        if d or "drawing-sheet" in p["flags"]:
            title = ""
            for l in p["lines"]:
                m = re.search(r"TITLE\s*[:\-]?\s*(.{6,90})", l["t"], re.I)
                if m: title = m.group(1).strip(); break
            chs = [v for v, _ in CH.all_chainages(p.get("text", ""))]
            drawings.append({"page": p.get("label") or p["n"], "drawing_no": (d or {}).get("drawing_no", ""), "revision": (d or {}).get("rev", ""), "scale": (d or {}).get("scale", ""), "date": (d or {}).get("date", ""), "title": title,
                             "chainage_range": f"{CH.fmt(min(chs))} – {CH.fmt(max(chs))}" if chs else ""})
    import json, glob
    from . import config
    dwo = []
    for fpath in sorted(glob.glob(str(config.STORE / "cache" / f"dwgocr_{doc['id']}_*_*.json"))):
        eng, pg = fpath.rsplit("dwgocr_" + doc["id"] + "_", 1)[1][:-5].rsplit("_", 1)
        r = json.load(open(fpath))
        for kind, key in (("dimension", "dimensions_text"), ("table", "tables_text"), ("GD&T", "gdts_text"), ("other text", "other_text")):
            for tx in (r.get(key) or [])[:120]: dwo.append({"sheet": pg, "engine": r.get("engine_fallback") or eng, "kind": kind, "text": str(tx)[:160]})
    codes = [{"code": c["code"], "edition": c["edition"] or "", "page": c.get("label") or c["page"], "quote": (c["quote"] or "")[:140]} for c in extract_codes(doc)]
    outline = [{"no": s["num"], "title": s["title"], "page": s.get("label") or s["page"], "level": s["level"]} for s in a["outline"]["sections"]]
    return {"doc": doc["name"], "kind": doc["kind"], "pages": doc["npages"], "parameters": facts, "tables": tables, "structures": structures, "boq_totals": boq, "drawings": drawings, "drawing_ocr": dwo, "codes": codes, "outline": outline}

def to_xlsx(exts):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); first = True
    for e in exts:
        for key in ("parameters", "tables", "structures", "boq_totals", "drawings", "drawing_ocr", "codes", "outline"):
            rows = e[key]
            if not rows: continue
            ws = wb.active if first else wb.create_sheet(); first = False
            ws.title = (f"{key[:10]}-{e['doc'][:14]}")[:31].replace("/", "_").replace("[", "(").replace("]", ")")
            cols = list(rows[0].keys()); ws.append(cols)
            for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F2A44")
            for r in rows[:5000]: ws.append([r.get(c, "") for c in cols])
            ws.freeze_panes = "A2"
    if first: wb.active.append(["nothing extracted"])
    b = io.BytesIO(); wb.save(b); return b.getvalue()
