"""Optional drawing-OCR engine: eDOCr2 (github.com/javvi51/edocr2; Hugging Face Space jeyanthangj2004/ocr).
Detects the drawing frame, tables (title block / schedules), GD&T frames and dimension text with Keras recognisers.
Installed separately with setup_edocr2.bat (TensorFlow + ~130 MB of weights). If anything is missing the engine reports itself unavailable and the app falls back to OpenCV + Tesseract.
Call sequence follows the reference Space's app.py (segment_img → ocr_tables → ocr_gdt → ocr_dimensions)."""
import os, sys, pathlib, threading
from .. import config

MODELS = pathlib.Path(os.environ.get("EDOCR2_MODELS", config.ROOT / "models" / "edocr2"))
VENDOR = pathlib.Path(os.environ.get("EDOCR2_HOME", config.ROOT / "vendor" / "edocr2"))
GDT, DIM = "recognizer_gdts.keras", "recognizer_dimensions_2.keras"
_lock = threading.Lock(); _state = {"loaded": None, "error": None}

def _paths():
    if VENDOR.exists() and str(VENDOR) not in sys.path: sys.path.insert(0, str(VENDOR))

def status():
    _paths()
    missing = [f for f in (GDT, DIM) if not (MODELS / f).exists()]
    try:
        import importlib.util
        has_pkg = importlib.util.find_spec("edocr2") is not None
        has_tf = importlib.util.find_spec("tensorflow") is not None
    except Exception: has_pkg = has_tf = False
    ok = has_pkg and has_tf and not missing
    why = [] if ok else ([] if has_pkg else ["edocr2 package not found (run setup_edocr2.bat)"]) + ([] if has_tf else ["tensorflow not installed"]) + ([f"weights missing: {', '.join(missing)}"] if missing else [])
    return {"id": "edocr2", "name": "eDOCr2 (drawing OCR)", "available": ok, "why": "; ".join(why), "models_dir": str(MODELS)}

def _load():
    with _lock:
        if _state["loaded"]: return _state["loaded"]
        _paths()
        from edocr2 import tools
        from edocr2.keras_ocr.recognition import Recognizer
        from edocr2.keras_ocr.detection import Detector
        g, d = str(MODELS / GDT), str(MODELS / DIM)
        rg = Recognizer(alphabet=tools.ocr_pipelines.read_alphabet(g)); rg.model.load_weights(g)
        ad = tools.ocr_pipelines.read_alphabet(d); rd = Recognizer(alphabet=ad); rd.model.load_weights(d)
        _state["loaded"] = {"tools": tools, "rg": rg, "rd": rd, "ad": ad, "det": Detector()}
        return _state["loaded"]

def _plain(x, depth=0):
    """Turn numpy / tuple / object results into JSON-friendly data."""
    try:
        import numpy as np
        if isinstance(x, np.generic): return x.item()
        if isinstance(x, np.ndarray): return x.tolist() if x.size < 50 else f"array{list(x.shape)}"
    except Exception: pass
    if isinstance(x, (str, int, float, bool)) or x is None: return x
    if depth > 4: return str(x)[:120]
    if isinstance(x, dict): return {str(k): _plain(v, depth + 1) for k, v in list(x.items())[:200]}
    if isinstance(x, (list, tuple, set)): return [_plain(v, depth + 1) for v in list(x)[:400]]
    return str(x)[:160]

def _texts(x, out):
    if isinstance(x, str) and x.strip(): out.append(x.strip())
    elif isinstance(x, dict):
        for v in x.values(): _texts(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x: _texts(v, out)

def run(img_bgr):
    """img_bgr: numpy image of one drawing sheet → {dimensions, gdts, tables, other} (texts + raw)."""
    m = _load(); t = m["tools"]
    img_boxes, frame, gdt_boxes, tables, dim_boxes = t.layer_segm.segment_img(img_bgr, autoframe=True, frame_thres=0.7, GDT_thres=0.02, binary_thres=127)
    process_img = img_bgr.copy()
    table_results, updated_tables, process_img = t.ocr_pipelines.ocr_tables(tables, process_img, language="eng")
    gdt_results, updated_gdt, process_img = t.ocr_pipelines.ocr_gdt(process_img, gdt_boxes, m["rg"])
    if frame:
        process_img = process_img[frame.y: frame.y + frame.h, frame.x: frame.x + frame.w]
    dims, other = t.ocr_pipelines.ocr_dimensions(process_img, m["det"], m["rd"], m["ad"], frame, dim_boxes, cluster_thres=20, max_img_size=1048, language="eng", backg_save=False)[:2]
    res = {"dimensions": _plain(dims), "gdts": _plain(gdt_results), "tables": _plain(table_results), "other": _plain(other)}
    for k in ("dimensions", "gdts", "tables", "other"):
        tx = []; _texts(res[k], tx); res[k + "_text"] = tx[:300]
    return res
