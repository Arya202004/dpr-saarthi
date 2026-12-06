import hashlib, json, gzip, pathlib
from .. import config
from .pdf import ingest_pdf
from .office import ingest_docx, ingest_xlsx, ingest_pptx

def file_id(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]

def ingest_file(path, name=None, progress=None, use_cache=True):
    path = pathlib.Path(path); name = name or path.name
    did = file_id(path)
    cache = config.STORE / "ingest" / f"{did}.json.gz"
    if use_cache and cache.exists():
        with gzip.open(cache, "rt", encoding="utf8") as f:
            doc = json.load(f)
        doc["path"] = str(path)   # a cached ingest may come from another machine or folder; always point at the file we were given
        return doc
    ext = path.suffix.lower()
    if ext == ".pdf": doc = ingest_pdf(path, name, progress)
    elif ext == ".docx": doc = ingest_docx(path, name, progress)
    elif ext in (".xlsx", ".xlsm"): doc = ingest_xlsx(path, name, progress)
    elif ext == ".pptx": doc = ingest_pptx(path, name, progress)
    elif ext in (".kml", ".kmz"):
        from .geo import ingest_kml; doc = ingest_kml(path, name, progress)
    elif ext == ".dxf":
        from .dxf import ingest_dxf; doc = ingest_dxf(path, name, progress)
    elif ext == ".csv":
        from .geo import ingest_csv; doc = ingest_csv(path, name, progress)
    else: raise ValueError(f"Unsupported file type: {ext} (supported: PDF, DOCX, XLSX, PPTX, KML/KMZ, DXF, CSV)")
    doc["id"] = did; doc["path"] = str(path)
    with gzip.open(cache, "wt", encoding="utf8") as f:
        json.dump(doc, f, default=float)
    return doc
