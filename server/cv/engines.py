"""Computer-vision / drawing-OCR engine registry with graceful fallback.
  opencv-tesseract : always available (OpenCV page analysis + Tesseract OCR) – baseline, runs inside ingestion
  edocr2           : optional deep-learning drawing OCR (see edocr2_adapter) – frame, tables, GD&T, dimension text
  gemini-vision    : optional, uses the user's Gemini key to classify / describe drawing sheets
"""
import json, time, io, shutil
from .. import config
from . import edocr2_adapter as E2

def status(llm_key=False):
    tess = bool(shutil.which("tesseract"))
    try:
        import pytesseract; has_py = True
    except Exception: has_py = False
    base = {"id": "opencv-tesseract", "name": "OpenCV + Tesseract (baseline)", "available": True, "why": "" if (tess and has_py) else "Tesseract binary not found – OCR of scanned pages disabled; layout / hidden-text / figure detection still run"}
    return [base, E2.status(), {"id": "gemini-vision", "name": "AI vision (sheet classification)", "available": bool(llm_key), "why": "" if llm_key else "no API key configured on the server"}]

def pick(preferred="auto"):
    st = {s["id"]: s for s in status(True)}
    if preferred in ("edocr2",) and st["edocr2"]["available"]: return "edocr2"
    if preferred == "auto" and st["edocr2"]["available"]: return "edocr2"
    return "opencv-tesseract"

def _render(doc, n, max_side=2400):
    import pypdfium2 as pdfium, numpy as np, cv2
    page = pdfium.PdfDocument(doc["path"])[n - 1]; w, h = page.get_size()
    sc = min(300 / 72, max_side / max(w, h))
    img = np.array(page.render(scale=sc).to_pil().convert("RGB"))
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

def _tess(img):
    import pytesseract, cv2
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    d = pytesseract.image_to_data(g, config="--psm 11", output_type=pytesseract.Output.DICT)
    words = [t.strip() for t, c in zip(d["text"], d["conf"]) if t.strip() and float(c) > 40]
    return {"other_text": words[:400], "dimensions_text": [w for w in words if any(ch.isdigit() for ch in w)][:300], "tables_text": [], "gdts_text": []}

def drawing_pages(doc, limit=8):
    pr = [p["n"] for p in doc["pages"] if "drawing-sheet" in p["flags"] or p.get("drawing")]
    return (pr or [p["n"] for p in doc["pages"] if (p.get("visual") or {}).get("figures")])[:limit]

def ocr_document(doc, engine="auto", limit=8, progress=None):
    """Run the chosen engine over a document's drawing sheets. Results are cached per (doc, engine, page)."""
    eng = pick(engine); out = {"engine": eng, "pages": {}, "errors": []}
    pages = drawing_pages(doc, limit)
    for i, n in enumerate(pages):
        if progress: progress("ocr", i / max(1, len(pages)), f"{eng}: sheet {n}")
        cache = config.STORE / "cache" / f"dwgocr_{doc['id']}_{eng}_{n}.json"
        if cache.exists(): out["pages"][str(n)] = json.loads(cache.read_text()); continue
        try:
            img = _render(doc, n); t = time.time()
            res = E2.run(img) if eng == "edocr2" else _tess(img)
            res["seconds"] = round(time.time() - t, 1); cache.write_text(json.dumps(res)); out["pages"][str(n)] = res
        except Exception as e:
            out["errors"].append(f"p.{n}: {type(e).__name__}: {str(e)[:120]}")
            if eng == "edocr2":                                   # fall back for this sheet
                try: out["pages"][str(n)] = dict(_tess(_render(doc, n)), engine_fallback="opencv-tesseract")
                except Exception: pass
    return out


def ai_read_document(doc, g, limit=6, progress=None):
    """Optional vision read of drawing sheets via the server-side Gemini key. Returns {page: [items]}; empty when no key or on any failure (never blocks the pipeline)."""
    from ..llm import gemini as G
    out = {}
    if not g or not g.enabled: return out
    for i, n in enumerate(drawing_pages(doc, limit)):
        if progress: progress("ai", i / max(1, limit), f"AI read: sheet {n}")
        try:
            import cv2
            img = _render(doc, n, max_side=1800); ok, buf = cv2.imencode(".png", img)
            items = G.llm_read_drawing(g, buf.tobytes()) if ok else []
            if items: out[str(n)] = items
        except G.LLMUnavailable: break
        except Exception: continue
    return out

def inject_ai(doc, items_by_page):
    """Add AI-read annotations to an in-memory document as lines prefixed [AI-read]; they are never persisted into the ingest cache."""
    for n, items in (items_by_page or {}).items():
        p = doc["pages"][int(n) - 1] if int(n) <= len(doc["pages"]) else None
        if not p: continue
        for it in items:
            t = "[AI-read] " + it["text"]; k = len(p["lines"])
            p["lines"].append({"t": t, "cells": [t], "b": [0, 5 + k, 0, 15 + k], "sz": 8, "bold": False, "cx": [0]})
        p["text"] = (p.get("text") or "") + "\n" + "\n".join("[AI-read] " + it["text"] for it in items)
