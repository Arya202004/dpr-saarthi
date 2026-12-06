"""DOCX / XLSX / PPTX ingestion into the same page/line/table model as PDFs."""
import re

def _mk_lines(texts):
    return [{"t": t, "cells": [t], "b": [0, i * 12, 0, i * 12 + 10], "sz": 10, "bold": False, "cx": [0]} for i, t in enumerate(texts)]

def ingest_docx(path, name, progress=None):
    import docx
    d = docx.Document(path)
    body = d.element.body
    items, pages, cur, cur_tabs = [], [], [], []
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    npara = 0
    for el in body.iterchildren():
        tag = el.tag.split('}')[1]
        if tag == "p":
            p = Paragraph(el, d)
            t = p.text.strip()
            if t:
                st = (p.style.name or "") if p.style is not None else ""
                cur.append({"t": t, "cells": [t], "b": [0, len(cur) * 12, 0, len(cur) * 12 + 10], "sz": 14 if st.startswith("Heading") else 10,
                            "bold": st.startswith("Heading") or st == "Title", "cx": [0]})
                npara += 1
        elif tag == "tbl":
            tb = Table(el, d)
            rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in tb.rows]
            cur_tabs.append({"bbox": [0, len(cur) * 12, 0, len(cur) * 12 + 10], "rows": rows, "caption": "", "method": "docx"})
        if len(cur) >= 45:
            pages.append((cur, cur_tabs)); cur, cur_tabs = [], []
    if cur or cur_tabs: pages.append((cur, cur_tabs))
    out = []
    for i, (ls, ts) in enumerate(pages, 1):
        caps = []
        for l in ls:
            m = re.match(r"^\s*(Table|Fig(?:ure)?\.?)\s*([\d\.]+)\s*[:\-–.]?\s*(.{0,140})$", l["t"])
            if m: caps.append({"kind": "table" if m.group(1).lower().startswith("t") else "figure", "no": m.group(2).rstrip("."), "title": m.group(3), "b": l["b"]})
        out.append({"n": i, "w": 600, "h": 800, "flags": ["virtual-page"], "lines": ls, "text": "\n".join(l["t"] for l in ls), "label": f"¶{i}",
                    "tables": ts, "captions": caps, "visual": {}, "ocr_conf": None})
    return {"name": name, "kind": "docx", "npages": len(out), "meta": {"core": str(d.core_properties.title or "")}, "pages": out}

def ingest_xlsx(path, name, progress=None):
    import openpyxl
    wb_v = openpyxl.load_workbook(path, data_only=True)
    try:
        wb_f = openpyxl.load_workbook(path, data_only=False)
    except Exception:
        wb_f = None
    pages, issues = [], {"hidden_sheets": [], "errors": [], "hardcoded": [], "external_links": []}
    errs = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!")
    for i, ws in enumerate(wb_v.worksheets, 1):
        if ws.sheet_state != "visible": issues["hidden_sheets"].append(ws.title)
        rows = []
        for r in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 3000), max_col=min(ws.max_column, 40)):
            vals = [("" if c.value is None else (str(round(c.value, 4)) if isinstance(c.value, float) else str(c.value))) for c in r]
            if any(vals): rows.append((r[0].row, vals))
        lines = [{"t": " | ".join(v for v in vals if v), "cells": [v for v in vals if v], "b": [0, rn, 0, rn], "sz": 10, "bold": False, "cx": [0], "row": rn} for rn, vals in rows]
        for l in lines:
            for c in l["cells"]:
                if c in errs: issues["errors"].append({"sheet": ws.title, "row": l["row"], "err": c, "hidden": ws.sheet_state != "visible"})
        if wb_f is not None:
            wf = wb_f[ws.title]
            n = 0
            for row in wf.iter_rows(min_row=1, max_row=min(wf.max_row, 4000), max_col=min(wf.max_column, 40)):
                for c in row:
                    v = c.value
                    if isinstance(v, str) and v.startswith("="):
                        if "[" in v and "]" in v and "!" in v: issues["external_links"].append({"sheet": ws.title, "cell": c.coordinate, "f": v[:80]})
                        elif re.search(r"[\*/\+\-]\s*\d{4,}(\.\d+)?\b", v) and not re.search(r"ROUND|ABS", v) and len(issues["hardcoded"]) < 400:
                            issues["hardcoded"].append({"sheet": ws.title, "cell": c.coordinate, "f": v[:90], "hidden": ws.sheet_state != "visible"})
        tab = {"bbox": [0, 0, 0, 0], "rows": [vals for _, vals in rows[:400]], "caption": ws.title, "method": "xlsx"}
        text = "\n".join(l["t"] for l in lines)
        pages.append({"n": i, "w": 600, "h": 800, "flags": ["sheet"] + (["hidden-sheet"] if ws.sheet_state != "visible" else []), "lines": lines[:1500], "text": text[:200000],
                      "label": ws.title, "tables": [tab] if rows else [], "captions": [], "visual": {}, "ocr_conf": None, "sheet": ws.title})
        if progress: progress(i, len(wb_v.worksheets))
    return {"name": name, "kind": "xlsx", "npages": len(pages), "meta": {"issues": issues}, "pages": pages}

def ingest_pptx(path, name, progress=None):
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation(path)
    W, H = prs.slide_width, prs.slide_height
    pages = []
    for i, s in enumerate(prs.slides, 1):
        lines, tabs, hidden = [], [], []
        shapes = list(s.shapes)
        pics = [sh for sh in shapes if sh.shape_type == 13]
        for z, sh in enumerate(shapes):
            if sh.has_text_frame and sh.text_frame.text.strip():
                t = sh.text_frame.text.strip().replace("\n", " | ")
                lines.append({"t": t, "cells": [t], "b": [0, len(lines) * 12, 0, len(lines) * 12 + 10], "sz": 10, "bold": False, "cx": [0]})
                try:
                    covered = any(p_ is not sh and shapes.index(p_) > z and p_.left <= sh.left and p_.top <= sh.top and p_.left + p_.width >= sh.left + sh.width and p_.top + p_.height >= sh.top + sh.height for p_ in pics)
                    off = sh.left > W or sh.top > H or sh.left + sh.width < 0
                    if covered or off: hidden.append(t[:160])
                except Exception:
                    pass
            if getattr(sh, "has_table", False) and sh.has_table:
                tabs.append({"bbox": [0, 0, 0, 0], "rows": [[c.text.strip().replace("\n", " ") for c in r.cells] for r in sh.table.rows], "caption": "", "method": "pptx"})
        flags = ["slide"] + (["hidden-text"] if hidden else [])
        pages.append({"n": i, "w": 960, "h": 540, "flags": flags, "lines": lines, "text": "\n".join(l["t"] for l in lines), "label": f"S{i}", "tables": tabs, "captions": [],
                      "visual": {"images": len(pics)}, "ocr_conf": None, "hidden_text": " || ".join(hidden)[:300] if hidden else None})
        if progress: progress(i, len(prs.slides))
    return {"name": name, "kind": "pptx", "npages": len(pages), "meta": {}, "pages": pages}
