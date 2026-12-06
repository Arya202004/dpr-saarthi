"""Citation extraction: IRC / IS / MoRTH / SP / circulars, with edition years."""
import re
from .textutil import flat

IRC = re.compile(r"\bIRC\s*[:\-\.]?\s*(SP)?\s*[:\-\.]?\s*(\d{1,3})(?:\s*[:\-–\(]\s*((?:19|20)\d{2}))?", re.I)
IS = re.compile(r"\bIS\s*[:\-\.]?\s*(\d{2,5})(?:\s*\(?\s*(?:Part\s*\w+)?\)?\s*[:\-–]\s*((?:19|20)\d{2}))?", re.I)
MORTH = re.compile(r"\b(MoRTH|MORT&H|MoRT&H)\b[^\.\n]{0,60}?(?:Specifications?|Circular|Guidelines|Standards?)[^\.\n]{0,40}?((?:5th|fifth|4th|fourth)[\s\w]{0,12}(?:revision|edition))?", re.I)
CIRC = re.compile(r"\b(?:circular|office memorandum|OM)\b[^\.\n]{0,50}?(?:no\.?|dated)\s*[:\-]?\s*([A-Za-z0-9/\-\.\s]{4,30})", re.I)

def extract_codes(doc):
    out = []
    for p in doc["pages"]:
        t = flat(p.get("text", ""))
        for m in IRC.finditer(t):
            num = int(m.group(2)); ed = int(m.group(3)) if m.group(3) else None
            if num < 1 or num > 300: continue
            code = f"IRC:SP:{num}" if m.group(1) else f"IRC:{num}"
            out.append({"code": code, "edition": ed, "page": p["n"], "label": p.get("label"), "quote": t[max(0, m.start() - 70):m.end() + 60]})
        for m in IS.finditer(t):
            ed = int(m.group(2)) if m.group(2) else None
            out.append({"code": f"IS:{m.group(1)}", "edition": ed, "page": p["n"], "label": p.get("label"), "quote": t[max(0, m.start() - 60):m.end() + 50]})
        for m in MORTH.finditer(t):
            out.append({"code": "MoRTH-Specs", "edition": None, "rev": (m.group(2) or "").lower() or None, "page": p["n"], "label": p.get("label"), "quote": t[max(0, m.start() - 40):m.end() + 40]})
    return out

def summarize_codes(codes):
    by = {}
    for c in codes:
        d = by.setdefault(c["code"], {"code": c["code"], "editions": {}, "pages": [], "n": 0, "quote": c["quote"]})
        d["n"] += 1
        if c["edition"]: d["editions"][str(c["edition"])] = d["editions"].get(str(c["edition"]), 0) + 1
        if len(d["pages"]) < 12: d["pages"].append(c["page"])
    return sorted(by.values(), key=lambda d: -d["n"])
