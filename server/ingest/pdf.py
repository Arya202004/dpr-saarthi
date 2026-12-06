"""PDF ingestion: layout-aware text, tables, hidden-text detection, computer-vision page features,
OCR fallback for scanned pages.  Pages are processed in parallel.  Everything returned is plain JSON."""
import re, statistics, io
from concurrent.futures import ProcessPoolExecutor
from .. import config

NUM = re.compile(r"^[\(\-–]?[\d,]+(\.\d+)?%?\)?$")
LABEL_RE = re.compile(r"^(\d{1,2}\s*-\s*\d{1,3}|[ivxlcIVXLC]{1,6}|\d{1,4})$")
DRAW_KEYS = ("DRAWING", "TITLE", "SCALE", "CHECKED", "DESIGNED", "APPROVED", "REV", "CLIENT", "PROJECT", "DATE")

def _group_lines(words):
    lines = []
    for w in sorted(words, key=lambda w: (round(w["top"], 0), w["x0"])):
        sz = w.get("size", 9) or 9
        if lines and abs(lines[-1]["_top"] - w["top"]) <= max(2.0, 0.45 * sz):
            lines[-1]["w"].append(w)
        else:
            lines.append({"_top": w["top"], "w": [w]})
    out = []
    for ln in lines:
        ws = sorted(ln["w"], key=lambda w: w["x0"])
        sizes = [w.get("size", 9) or 9 for w in ws]
        sz = statistics.median(sizes)
        cells, cur = [], [ws[0]]
        for a, b in zip(ws, ws[1:]):
            if b["x0"] - a["x1"] > max(7.0, 0.9 * sz):
                cells.append(cur); cur = [b]
            else:
                cur.append(b)
        cells.append(cur)
        ctext = [" ".join(w["text"] for w in c) for c in cells]
        bold = sum(1 for w in ws if "bold" in (w.get("fontname") or "").lower()) > len(ws) / 2
        out.append({"t": " ".join(ctext), "cells": ctext, "b": [round(min(w["x0"] for w in ws), 1), round(min(w["top"] for w in ws), 1),
                    round(max(w["x1"] for w in ws), 1), round(max(w["bottom"] for w in ws), 1)], "sz": round(sz, 1), "bold": bold,
                    "cx": [round(c[0]["x0"], 1) for c in cells]})
    return out

def _clean_table(rows):
    rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in rows if r]
    rows = [r for r in rows if any(r)]
    if not rows: return []
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    keep = [j for j in range(ncol) if any(r[j] for r in rows)]
    return [[r[j] for j in keep] for r in rows]

def _word_tables(lines):
    """Fallback for borderless tables: runs of >=3 lines that split into >=2 cells and contain numbers."""
    regs, run = [], []
    def flush():
        nonlocal run
        if len(run) >= 3 and sum(any(NUM.match(c.replace(" ", "")) for c in l["cells"][1:] or l["cells"]) for l in run) >= 2:
            regs.append(run)
        run = []
    for l in lines:
        if len(l["cells"]) >= 2 and len(l["t"]) < 220: run.append(l)
        else: flush()
    flush()
    out = []
    for r in regs:
        out.append({"bbox": [min(l["b"][0] for l in r), min(l["b"][1] for l in r), max(l["b"][2] for l in r), max(l["b"][3] for l in r)],
                    "rows": _clean_table([l["cells"] for l in r]), "method": "words"})
    return out

def _visual(page, words, scale=0.8):
    import numpy as np, cv2
    img = page.to_image(resolution=int(72 * scale)).original.convert("L")
    g = np.array(img)
    H, W = g.shape
    ink = (g < 190).astype("uint8")
    feats = {"ink": round(float(ink.mean()), 4)}
    bw = ink * 255
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, W // 14), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, H // 22)))
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, hk); vl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, vk)
    nh = cv2.connectedComponents(hl)[0] - 1; nv = cv2.connectedComponents(vl)[0] - 1
    feats["hlines"], feats["vlines"] = int(nh), int(nv)
    feats["grid"] = bool(nh >= 3 and nv >= 2)
    # figure regions = ink that is neither text nor ruling lines
    mask = ink.copy()
    for w in words:
        x0, y0, x1, y1 = [int(v * scale) for v in (w["x0"], w["top"], w["x1"], w["bottom"])]
        mask[max(0, y0 - 1):y1 + 2, max(0, x0 - 1):x1 + 2] = 0
    mask[(hl > 0) | (vl > 0)] = 0
    mask = cv2.dilate(mask * 255, np.ones((9, 9), np.uint8), iterations=2)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    figs = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if w * h >= 0.05 * W * H and w > 60 and h > 60:
            figs.append([round(x / scale, 1), round(y / scale, 1), round((x + w) / scale, 1), round((y + h) / scale, 1)])
    feats["figures"] = figs[:6]
    feats["frame"] = bool(nh >= 2 and nv >= 2 and hl.sum() > 0 and (np.count_nonzero(hl.max(axis=0)) > 0.85 * W))
    feats["images"] = len(page.images)
    return feats

def _ocr(page):
    try:
        import pytesseract
        img = page.to_image(resolution=200).original
        d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, config="--psm 6")
    except Exception:
        return [], None
    k = 72 / 200.0
    words = []
    confs = []
    for i, t in enumerate(d["text"]):
        t = (t or "").strip()
        if not t: continue
        c = float(d["conf"][i]) if str(d["conf"][i]).lstrip("-").replace(".", "").isdigit() else -1
        if c < 0: continue
        confs.append(c)
        x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
        words.append({"text": t, "x0": x * k, "x1": (x + w) * k, "top": y * k, "bottom": (y + h) * k, "size": h * k * 0.9, "fontname": ""})
    return words, (round(statistics.mean(confs), 1) if confs else None)

def _page_label(lines, h):
    for l in sorted(lines, key=lambda l: -l["b"][1])[:4]:
        for c in reversed(l["cells"]):
            if LABEL_RE.match(c.strip()) and l["b"][1] > 0.85 * h:
                return c.strip().replace(" ", "")
    return None

def _fast_words(pdoc, n):
    """pdfium text extraction (10-30x faster than pdfminer on CAD sheets with huge vector content)."""
    page = pdoc[n - 1]; W, H = page.get_size(); tp = page.get_textpage(); cnt = tp.count_chars()
    txt = tp.get_text_range(0, cnt); words, cur = [], None
    def close():
        if cur and cur["text"]: words.append(cur)
    for i, ch in enumerate(txt):
        if ch.isspace() or ch == "\x00":
            close(); cur = None; continue
        l, b, r, t = tp.get_charbox(i)
        if cur is None: cur = {"text": ch, "x0": l, "x1": r, "top": H - t, "bottom": H - b, "size": max(2.0, t - b), "_l": l, "_r": r}
        else:
            # pdfium emits characters in stream order, so rotated text stays contiguous; break if the jump is far from the previous glyph
            if abs(l - cur["_r"]) > 40 and abs(l - cur["_l"]) > 40 or abs((H - t) - cur["top"]) > 400: close(); cur = {"text": ch, "x0": l, "x1": r, "top": H - t, "bottom": H - b, "size": max(2.0, t - b), "_l": l, "_r": r}
            else:
                cur["text"] += ch; cur["x0"] = min(cur["x0"], l); cur["x1"] = max(cur["x1"], r); cur["top"] = min(cur["top"], H - t); cur["bottom"] = max(cur["bottom"], H - b); cur["_l"], cur["_r"] = l, r
    close()
    for w in words: w.pop("_l", None); w.pop("_r", None)
    return words, float(W), float(H)

BIG_BYTES = 30 * 1024 * 1024

def process_pages(path, page_nos, do_cv=True):
    import pdfplumber, os
    out = []
    big = os.path.getsize(path) > BIG_BYTES
    if not big:
        try: pdfplumber.open(path).close()
        except Exception: big = True          # pdfminer cannot parse this file (e.g. malformed dictionary); read it with pdfium instead
    if big:
        import pypdfium2 as pdfium
        pdoc = pdfium.PdfDocument(path)
        for n in page_nos:
            try: words, W, H = _fast_words(pdoc, n)
            except Exception: words, W, H = [], 842.0, 595.0
            lines = _group_lines(words) if words else []
            rec = {"n": n, "w": round(W, 1), "h": round(H, 1), "flags": ["vector-heavy", "fast-text"], "lines": lines, "text": "\n".join(l["t"] for l in lines), "ocr_conf": None, "tables": [], "captions": [], "visual": {}}
            rec["label"] = _page_label(lines, rec["h"])
            up = rec["text"].upper(); hits = [k for k in DRAW_KEYS if k in up]
            if len(hits) >= 5 and len(words) < 1500:
                fields = {}
                for k, rx in (("drawing_no", r"DRAWING\s*NO[\.:\s]*([A-Z0-9/\-_\.]+)"), ("rev", r"REV[\.:\s]*([A-Z]?\d+)"), ("scale", r"SCALE[:\s]*([\d:\.]+)"), ("date", r"(\d{2}-\d{2}-\d{4})")):
                    m = re.search(rx, up)
                    if m: fields[k] = m.group(1)
                rec["drawing"] = fields; rec["flags"].append("drawing-sheet")
            out.append(rec)
        return out
    with pdfplumber.open(path) as pdf:
        for n in page_nos:
            p = pdf.pages[n - 1]
            rec = {"n": n, "w": round(float(p.width), 1), "h": round(float(p.height), 1), "flags": []}
            try:
                words = p.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False)
            except Exception:
                words = []
            try: heavy = (len(p.lines) + len(p.rects) + len(p.curves)) > 2500     # CAD drawing sheet: thousands of vector strokes
            except Exception: heavy = True
            if heavy: rec["flags"].append("vector-heavy")
            ocr_conf = None
            if len(words) < 15 and config.OCR_ENABLED and (p.images or len(p.rects) == 0):
                ow, ocr_conf = _ocr(p)
                if len(ow) > len(words):
                    words = ow; rec["flags"].append("ocr")
            lines = _group_lines(words) if words else []
            rec["lines"] = lines
            rec["text"] = "\n".join(l["t"] for l in lines)
            rec["label"] = _page_label(lines, rec["h"])
            rec["ocr_conf"] = ocr_conf
            # hidden text layer: white / micro text
            hid = []
            try:
                for ch in ([] if heavy else p.chars):
                    col = ch.get("non_stroking_color")
                    white = col in ((1, 1, 1), (1,), [1, 1, 1], 1, (1.0, 1.0, 1.0)) if col is not None else False
                    if white or (ch.get("size") or 9) < 1.5:
                        hid.append(ch["text"])
                    if len(hid) > 400: break
            except Exception:
                pass
            if len(hid) >= 12:
                rec["hidden_text"] = "".join(hid)[:300]; rec["flags"].append("hidden-text")
            # tables
            tabs = []
            try:
                for t in ([] if heavy else p.find_tables()):
                    rows = _clean_table(t.extract())
                    if len(rows) >= 2 and len(rows[0]) >= 2:
                        tabs.append({"bbox": [round(v, 1) for v in t.bbox], "rows": rows, "method": "ruled"})
            except Exception:
                pass
            if not tabs and lines:
                tabs = _word_tables(lines)
            # captions
            caps = []
            for l in lines:
                m = re.match(r"^\s*(Table|TABLE|Fig(?:ure)?\.?|FIG(?:URE)?\.?)\s*[-:]?\s*([\dA-Za-z]+(?:[\.\-]\d+)*[A-Za-z]?)\s*[:\-–.]?\s*(.{0,140})$", l["t"])
                if m and re.match(r"^\d", m.group(2)):
                    caps.append({"kind": "table" if m.group(1).lower().startswith("t") else "figure", "no": m.group(2).rstrip("."), "title": m.group(3).strip(), "b": l["b"]})
            rec["captions"] = caps
            for t in tabs:
                above = [c for c in caps if c["kind"] == "table" and 0 <= t["bbox"][1] - c["b"][3] < 60]
                t["caption"] = (above[-1]["no"] + " " + above[-1]["title"]).strip() if above else ""
            rec["tables"] = tabs
            if do_cv:
                try:
                    rec["visual"] = _visual(p, words)
                    def _ov(a, b):
                        ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
                        return ix * iy / max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
                    rec["visual"]["figures"] = [f for f in rec["visual"]["figures"] if not any(_ov(f, t["bbox"]) > 0.5 for t in tabs)]
                except Exception as e:
                    rec["visual"] = {"error": str(e)[:80]}
            # drawing-sheet hint
            up = rec["text"].upper()
            hits = [k for k in DRAW_KEYS if k in up]
            if len(hits) >= 5 and (rec.get("visual", {}).get("frame") or len(words) < 600):
                fields = {}
                for k, rx in (("drawing_no", r"DRAWING\s*NO[\.:\s]*([A-Z0-9/\-_\.]+)"), ("rev", r"REV[\.:\s]*([A-Z]?\d+)"),
                              ("scale", r"SCALE[:\s]*([\d:\.]+)"), ("date", r"(\d{2}-\d{2}-\d{4})")):
                    m = re.search(rx, up)
                    if m: fields[k] = m.group(1)
                rec["drawing"] = fields; rec["flags"].append("drawing-sheet")
            if not words and rec.get("visual", {}).get("images"):
                rec["flags"].append("image-only")
            out.append(rec)
    return out

def ingest_pdf(path, name, progress=None, do_cv=True):
    import pdfplumber
    try:
        with pdfplumber.open(path) as pdf:
            npages = len(pdf.pages)
            meta = {k: str(v) for k, v in (pdf.metadata or {}).items() if k in ("Title", "Author", "Creator", "Producer", "CreationDate", "ModDate")}
    except Exception:
        import pypdfium2 as pdfium
        _d = pdfium.PdfDocument(str(path)); npages = len(_d); meta = {}; _d.close()
    nos = list(range(1, npages + 1))
    cv_pages = set(nos) if npages <= config.CV_MAX_PAGES else set(nos[:: max(1, npages // config.CV_MAX_PAGES)])
    chunks = [nos[i:i + 6] for i in range(0, npages, 6)]
    pages, done = [], 0
    if config.WORKERS > 1 and npages > 12:
        with ProcessPoolExecutor(max_workers=config.WORKERS) as ex:
            futs = [ex.submit(process_pages, str(path), c, do_cv) for c in chunks]
            for f in futs:
                pages.extend(f.result()); done += 6
                if progress: progress(min(done, npages), npages)
    else:
        for c in chunks:
            pages.extend(process_pages(str(path), c, do_cv)); done += len(c)
            if progress: progress(min(done, npages), npages)
    pages.sort(key=lambda p: p["n"])
    return {"name": name, "kind": "pdf", "npages": npages, "meta": meta, "pages": pages}
