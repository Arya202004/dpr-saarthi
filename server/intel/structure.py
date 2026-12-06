"""Document structure DNA: TOC / heading tree, annexures, caption inventory, page->section map."""
import re, statistics
from .textutil import norm, sim

TOC_LINE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+(.{3,110}?)[\s\.…]{1,}((?:\d{1,2}\s*-\s*\d{1,3})|\d{1,3})(?:\s+to\s+(?:\d{1,2}\s*-\s*)?\d{1,3})?\s*$")
HEAD_LINE = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+([A-Za-z][^\|]{2,100})$")
ANNEX = re.compile(r"^\s*(ANNEXURE|ANNEXURES|APPENDIX|APPENDICES|Annexure|Appendix|ANNEX)\b[\s\-–:\.]*([A-Z0-9][\w\.\-]{0,6})?\s*[:\-–]?\s*(.{0,100})$")

def _level(num): return num.count(".") + 1

def parse_toc(doc, max_pages=16):
    ents, seen, lists, mode = [], set(), {"table": [], "figure": []}, "toc"
    for p in doc["pages"][:max_pages]:
        for l in p["lines"]:
            tt = l["t"].strip()
            if re.match(r"^(LIST\s+OF\s+TABLES?|List of Tables?)\b", tt): mode = "table"; continue
            if re.match(r"^(LIST\s+OF\s+(FIGURES?|DRAWINGS?|PLATES?)|List of (Figures?|Drawings?))\b", tt): mode = "figure"; continue
            m = TOC_LINE.match(l["t"])
            if not m: continue
            num, title, pg = m.group(1), m.group(2).strip(" .\u2026"), m.group(3).replace(" ", "")
            if len(title) < 3 or re.fullmatch(r"[\d\W]+", title) or re.match(r"^\d+\s*-\s*\d+", title) or title.lower().startswith("to "): continue
            if mode in ("table", "figure"):
                lists[mode].append({"no": num, "title": title, "label": pg}); continue
            if num in seen: continue
            seen.add(num)
            ents.append({"num": num, "title": title, "level": _level(num), "label": pg})
    return ents, lists

def detect_headings(doc):
    sizes = [l["sz"] for p in doc["pages"][:40] for l in p["lines"] if l["sz"]]
    body = statistics.median(sizes) if sizes else 10
    ents, seen = [], set()
    for p in doc["pages"]:
        for l in p["lines"]:
            if len(l["cells"]) > 2: continue
            m = HEAD_LINE.match(l["t"])
            if not m: continue
            num, title = m.group(1), m.group(2).strip()
            up = title.isupper() and len(title) > 4
            if not (l["bold"] or l["sz"] > body * 1.08 or up): continue
            if re.search(r"\b(Table|Fig)\b", title[:6]) or num in seen or len(title.split()) > 14 or len(title) < 6 or title.endswith("-") or int(num.split(".")[0]) > 30: continue
            seen.add(num)
            ents.append({"num": num, "title": title, "level": _level(num), "label": p.get("label"), "page": p["n"]})
    return ents

CHAP = re.compile(r"^\s*CHAPTER[\s\-–:]*(\d{1,2})\s*[:\-–]?\s*(.*)$", re.I)

def detect_chapters(doc):
    out = []
    for p in doc["pages"]:
        ls = p["lines"]
        for i, l in enumerate(ls[:12]):
            m = CHAP.match(l["t"])
            if m and l["sz"] >= 11:
                title = m.group(2).strip()
                j = i + 1
                while j < len(ls) and j < i + 3 and ls[j]["t"].isupper() and not re.match(r"^\d+(\.\d+)+\b", ls[j]["t"]):
                    title = (title + " " + ls[j]["t"]).strip(); j += 1
                out.append({"num": str(int(m.group(1))), "title": title.title() if title.isupper() else title, "level": 1, "label": p.get("label"), "page": p["n"], "found": True, "bbox": l["b"], "src": "body"})
                break
    return out

def build_outline(doc):
    toc, lists = parse_toc(doc)
    method = "toc"
    if len(toc) < 6:
        toc = detect_headings(doc); method = "headings"
    lab2pg = {p["label"]: p["n"] for p in doc["pages"] if p.get("label")}
    start = 1
    if method == "toc":
        tocpages = [p["n"] for p in doc["pages"][:14] if any(TOC_LINE.match(l["t"]) for l in p["lines"])]
        start = (max(tocpages) + 1) if tocpages else 1
    for e in toc:
        if "page" not in e:
            e["page"] = lab2pg.get(e["label"])
        key = norm(e["title"])
        cand = range(start, doc["npages"] + 1) if e["page"] is None else [e["page"], e["page"] + 1, e["page"] - 1, e["page"] + 2]
        e["found"] = False
        for pn in cand:
            if pn < 1 or pn > doc["npages"]: continue
            for l in doc["pages"][pn - 1]["lines"]:
                if l["t"].lstrip().startswith(e["num"]) and sim(l["t"], e["num"] + " " + e["title"]) > 0.6:
                    e["page"], e["found"] = pn, True; e["bbox"] = l["b"]; break
            if e["found"]: break
        e["norm"] = key
    toc = [e for e in toc if e.get("page")]
    have = {e["num"]: e for e in toc}
    for e in detect_chapters(doc) + (detect_headings(doc) if method == "toc" else []):
        if e["num"] in have:
            if e.get("found") or e.get("src") == "body":
                have[e["num"]].update({"page": e["page"], "found": True, "bbox": e.get("bbox", have[e["num"]].get("bbox"))}) if e.get("src") == "body" and e["level"] == 1 else None
        else:
            e.setdefault("found", True); e["src"] = "body"; e["norm"] = norm(e["title"]); toc.append(e); have[e["num"]] = e
    ann = []
    for p in doc["pages"]:
        for l in p["lines"][:6]:
            m = ANNEX.match(l["t"])
            if m and (l["bold"] or l["sz"] > 11 or l["t"].isupper()) and len(l["t"]) < 120:
                ann.append({"id": (m.group(2) or "").strip(), "title": (m.group(3) or "").strip(), "kind": m.group(1).title(), "page": p["n"], "label": p.get("label")})
                break
    seenk, ann2 = set(), []
    for a in ann:
        k = (a["kind"], a["id"], norm(a["title"]))
        if k not in seenk: seenk.add(k); ann2.append(a)
    caps = []
    for p in doc["pages"]:
        for c in p["captions"]:
            caps.append({"kind": c["kind"], "no": c["no"], "title": c["title"], "page": p["n"], "label": p.get("label"), "norm": norm(c["title"])})
    key = lambda e: (e["page"], [int(x) for x in e["num"].split(".")])
    return {"method": method, "sections": sorted(toc, key=key), "annexures": ann2, "captions": caps, "listed_tables": lists["table"], "listed_figures": lists["figure"]}

def section_of(outline, page_n):
    best = None
    for e in outline["sections"]:
        if e["page"] <= page_n and e["level"] <= 2: best = e
    return best

def chapter_of(outline, page_n):
    best = None
    for e in outline["sections"]:
        if e["page"] <= page_n and e["level"] == 1: best = e
    return best
