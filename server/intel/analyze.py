import re, collections
from .structure import build_outline, chapter_of
from .params import collect_facts, LEXMAP, canonical_key
from .codes import extract_codes, summarize_codes
from .norms import boilerplate, extract_rules, extract_formulae, code_catalogue, standard_tables

def analyze_doc(doc, rules=False, progress=None):
    """Derived intelligence for one ingested document (outline, facts, codes, formulae)."""
    boilerplate(doc)
    out = {"outline": build_outline(doc)}
    if progress: progress("structure")
    out["facts"] = collect_facts(doc, out["outline"])
    out["codes"] = extract_codes(doc)
    out["formulae"] = extract_formulae(doc)
    if rules:
        out["rules"] = extract_rules(doc, out["outline"])
        out["tables"] = standard_tables(doc, out["outline"])
        out["catalogue"] = code_catalogue(doc)
    return out

def content_mix(doc):
    c = collections.Counter()
    for p in doc["pages"]:
        v = p.get("visual", {}) or {}
        if "drawing-sheet" in p["flags"]: c["drawing"] += 1
        elif "ocr" in p["flags"] or "image-only" in p["flags"]: c["scanned"] += 1
        elif v.get("figures"): c["figure"] += 1
        elif p.get("tables"): c["table"] += 1
        elif "sheet" in p["flags"] or "slide" in p["flags"]: c["office"] += 1
        else: c["text"] += 1
    return dict(c)

KEYWORD_KEYS = [("gradient", "max_gradient"), ("super", "max_superelevation"), ("camber", "camber"), ("cbr", "subgrade_cbr"), ("radius", "min_radius"), ("design speed", "design_speed"),
                ("right of way", "row_width"), ("vertical clearance", "vertical_clearance"), ("design life", "design_life"), ("median", "median_width"), ("shoulder", "paved_shoulder"),
                ("carriageway", "carriageway_width"), ("side slope", "embankment_slope")]
def key_for_rule(r):
    s = (r["subject"] + " " + r["text"][:90]).lower()
    for kw, key in KEYWORD_KEYS:
        if kw in s: return key
    return canonical_key(r["subject"])

def visual_dna(doc, outline):
    per = {}
    for p in doc["pages"]:
        ch = chapter_of(outline, p["n"])
        k = ch["num"] if ch else "0"
        d = per.setdefault(k, {"chapter": k, "title": ch["title"] if ch else "Front matter", "pages": 0, "figures": 0, "tables": 0, "scanned": 0})
        d["pages"] += 1
        d["figures"] += len((p.get("visual") or {}).get("figures", [])) + (1 if (p.get("visual") or {}).get("images") and not (p.get("visual") or {}).get("figures") else 0)
        d["tables"] += len(p.get("tables", []))
        d["scanned"] += 1 if "ocr" in p["flags"] else 0
    return sorted(per.values(), key=lambda d: [int(x) if x.isdigit() else 0 for x in [d["chapter"]]])


def analyze_cached(doc, rules=False):
    """Disk-cached analyze_doc (analysis is deterministic for a given file)."""
    import json, gzip
    from .. import config
    f = config.STORE / "cache" / f"an_{doc['id']}_{int(rules)}_v1.json.gz"
    if f.exists():
        try:
            with gzip.open(f, "rt", encoding="utf8") as h: return json.load(h)
        except Exception: pass
    a = analyze_doc(doc, rules=rules)
    try:
        with gzip.open(f, "wt", encoding="utf8") as h: json.dump(a, h, default=float)
    except Exception: pass
    return a
