"""Alignment data: KML / KMZ (chainage markers, polylines) and CSV tables → virtual pages the same checks can read."""
import re, math, zipfile, csv, io
import xml.etree.ElementTree as ET

CHRX = re.compile(r"^\s*(?:CH\.?\s*)?(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)\s*$", re.I)

def _hav(a, b):
    R = 6371008.8; p1, p2 = math.radians(a[1]), math.radians(b[1]); dl = math.radians(b[0] - a[0]); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))

def _lines(texts): return [{"t": t, "cells": [t], "b": [0, i * 12, 0, i * 12 + 10], "sz": 10, "bold": False, "cx": [0]} for i, t in enumerate(texts)]
def _page(n, texts, tables=None, flags=None): return {"n": n, "w": 600, "h": 800, "flags": flags or ["virtual-page"], "lines": _lines(texts), "text": "\n".join(texts), "label": f"data {n}", "tables": tables or [], "captions": [], "visual": {}, "ocr_conf": None}

def ingest_kml(path, name, progress=None):
    raw = open(path, "rb").read()
    if str(path).lower().endswith(".kmz"):
        z = zipfile.ZipFile(io.BytesIO(raw)); k = next(n for n in z.namelist() if n.lower().endswith(".kml")); raw = z.read(k)
    root = ET.fromstring(raw.lstrip(b"\xef\xbb\xbf"))
    strip = lambda t: t.split("}")[-1]
    stations, lines, pts = [], [], 0
    for pm in root.iter():
        if strip(pm.tag) != "Placemark": continue
        nm = next((e.text or "" for e in pm if strip(e.tag) == "name"), "").strip()
        for e in pm.iter():
            if strip(e.tag) != "coordinates" or not (e.text or "").strip(): continue
            coords = []
            for tok in e.text.split():
                p = tok.split(",")
                if len(p) >= 2:
                    try:
                        c = (float(p[0]), float(p[1]))
                        if abs(c[0]) > 1e-6 or abs(c[1]) > 1e-6: coords.append(c)   # CAD exports pad points with a 0,0 vertex
                    except ValueError: pass
            if not coords: continue
            pts += len(coords)
            m = CHRX.match(nm)
            if m and len(coords) == 1 and abs(coords[0][0]) > 1:
                stations.append((int(m.group(1)) * 1000 + float(m.group(2)), coords[0][0], coords[0][1], nm))
            elif len(coords) > 1 and sum(_hav(coords[i], coords[i + 1]) for i in range(len(coords) - 1)) > 1000: lines.append((nm, sum(_hav(coords[i], coords[i + 1]) for i in range(len(coords) - 1)), len(coords)))
    stations.sort()
    texts, meta = [], {"stations": len(stations), "polylines": len(lines), "points": pts}
    if stations:
        a, b = stations[0][0], stations[-1][0]
        path = sum(_hav(stations[i][1:3], stations[i + 1][1:3]) for i in range(len(stations) - 1) if stations[i + 1][0] - stations[i][0] <= 250)
        covered = sum(stations[i + 1][0] - stations[i][0] for i in range(len(stations) - 1) if stations[i + 1][0] - stations[i][0] <= 250)
        meta.update({"start_m": a, "end_m": b, "path_m": path, "covered_chainage_m": covered})
        texts += [f"Alignment data (KML) – {len(stations)} chainage markers", f"Alignment from km {a / 1000:.3f} to km {b / 1000:.3f}",
                  f"Alignment length measured along markers: {path / 1000:.3f} km (chainage span covered {covered / 1000:.3f} km)"]
    for nm, L, n in lines[:20]: texts.append(f"Polyline '{nm}' length {L / 1000:.3f} km, {n} vertices")
    pages = [_page(1, texts or ["Alignment data (KML) – no chainage markers or polylines found"])]
    for i in range(0, len(stations), 120):
        ch = stations[i:i + 120]
        rows = [["Chainage", "Longitude", "Latitude"]] + [[s[3], f"{s[1]:.6f}", f"{s[2]:.6f}"] for s in ch]
        pages.append(_page(len(pages) + 1, [f"{r[0]}  {r[1]}  {r[2]}" for r in rows[1:]], [{"bbox": [0, 0, 0, 0], "rows": rows, "caption": "Alignment chainage markers", "method": "kml"}]))
    return {"name": name, "kind": "geo", "npages": len(pages), "meta": meta, "pages": pages}

def ingest_csv(path, name, progress=None):
    txt = open(path, "rb").read().decode("utf-8-sig", "replace")
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(txt)) if any(c.strip() for c in r)]
    pages = []
    for i in range(0, max(1, len(rows)), 150):
        ch = rows[i:i + 150]; hdr = rows[0] if i else None
        t = ([hdr] if hdr else []) + ch
        pages.append(_page(len(pages) + 1, [" | ".join(c for c in r if c) for r in t], [{"bbox": [0, 0, 0, 0], "rows": t, "caption": "", "method": "csv"}]))
    return {"name": name, "kind": "csv", "npages": len(pages), "meta": {}, "pages": pages}
