"""ASCII DXF drawings: annotation text, dimensions, layers and block references → virtual pages the existing checks can read.

Geometry is not interpreted; what an engineer typed on the sheet (chainages, dimension values, notes, title block) is.
"""
import re, collections

def _clean(t):
    t = re.sub(r"\\[A-Za-z][^;\\]*;", "", t or ""); t = t.replace("\\P", " ").replace("\\~", " ").replace("%%c", "dia ").replace("%%C", "dia ").replace("%%d", "°").replace("%%p", "±")
    return re.sub(r"[{}]", "", t).strip()

def _lines(texts): return [{"t": t, "cells": [t], "b": [0, i * 12, 0, i * 12 + 10], "sz": 10, "bold": False, "cx": [0]} for i, t in enumerate(texts)]
def _page(n, texts, tables=None, label=None): return {"n": n, "w": 600, "h": 800, "flags": ["virtual-page", "cad"], "lines": _lines(texts), "text": "\n".join(texts), "label": label or f"sheet {n}", "tables": tables or [], "captions": [], "visual": {}, "ocr_conf": None}

def ingest_dxf(path, name, progress=None):
    raw = open(path, "rb").read()
    if raw.startswith(b"AutoCAD Binary DXF"): raise ValueError("Binary DXF is not supported – save the drawing as ASCII DXF (or export it to PDF).")
    txt = raw.decode("utf-8", "replace").replace("\r", "").split("\n")
    pairs = []
    for i in range(0, len(txt) - 1, 2):
        try: pairs.append((int(txt[i].strip()), txt[i + 1].strip()))
        except ValueError: continue
    ents, cur, insec = [], None, None
    for c, v in pairs:
        if c == 0 and v == "SECTION": insec = "?"; continue
        if c == 2 and insec == "?": insec = v; continue
        if c == 0 and v == "ENDSEC": insec = None; cur = None; continue
        if insec != "ENTITIES": continue
        if c == 0: cur = {"type": v, "g": collections.defaultdict(list)}; ents.append(cur)
        elif cur is not None: cur["g"][c].append(v)
    kinds = collections.Counter(e["type"] for e in ents); layers = collections.Counter(e["g"][8][0] for e in ents if e["g"].get(8))
    texts, dims, blocks = [], [], collections.Counter()
    for e in ents:
        g = e["g"]; lay = g[8][0] if g.get(8) else ""
        try: x = float(g[10][0]) if g.get(10) else 0.0; y = float(g[20][0]) if g.get(20) else 0.0
        except ValueError: x = y = 0.0
        if e["type"] in ("TEXT", "MTEXT", "ATTRIB"):
            t = _clean("".join(g.get(3, [])) + "".join(g.get(1, [])))
            if t: texts.append((-round(y, 1), x, t, lay))
        elif e["type"] == "DIMENSION":
            m = g[42][0] if g.get(42) else ""; ov = _clean(g[1][0]) if g.get(1) else ""
            try: val = f"{float(m):.3f}".rstrip("0").rstrip(".") if m else ""
            except ValueError: val = m
            dims.append([lay, val, ov if ov and ov != "<>" else ""])
        elif e["type"] == "INSERT" and g.get(2): blocks[g[2][0]] += 1
    texts.sort(); body = [t[2] for t in texts]
    summary = [f"CAD drawing (DXF) – {len(ents)} entities on {len(layers)} layers", "Entity counts: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common(8)),
               "Layers: " + ", ".join(k for k, _ in layers.most_common(12)), f"Annotation text items: {len(texts)}; dimensions: {len(dims)}; block references: {sum(blocks.values())} ({len(blocks)} distinct)"]
    if blocks: summary.append("Blocks: " + ", ".join(f"{k} ×{v}" for k, v in blocks.most_common(10)))
    pages = [_page(1, summary, label="summary")]
    for i in range(0, len(body), 200): pages.append(_page(len(pages) + 1, body[i:i + 200], label=f"text {len(pages)}"))
    if dims: pages.append(_page(len(pages) + 1, [f"{d[1]} {d[2]}".strip() for d in dims[:300]], [{"bbox": [0, 0, 0, 0], "rows": [["Layer", "Measured value", "Override text"]] + dims[:300], "caption": "Dimension entities", "method": "dxf"}], label="dimensions"))
    return {"name": name, "kind": "cad", "npages": len(pages), "meta": {"entities": len(ents), "layers": len(layers), "texts": len(texts), "dimensions": len(dims)}, "pages": pages}
