import re, itertools
from ..intel.textutil import sim, norm_tokens

_ctr = itertools.count(1)
STATUS = "For officer review"

class Ctx:
    """Everything a check needs: profile (benchmark), target documents and their derived intel."""
    def __init__(self, profile, docs, intel):
        self.profile, self.docs, self.intel = profile, docs, intel
        self.primary = max(docs, key=lambda d: d["npages"] if d["kind"] == "pdf" else d["npages"] * 0.5)
        self.findings = []
    def by_id(self, did): return next(d for d in self.docs if d["id"] == did)

def locate(doc, page_n, needle):
    """Best-matching line bbox for a quote (cheap, line-level; page-space points)."""
    if not needle or page_n is None or page_n < 1 or page_n > len(doc["pages"]): return None
    p = doc["pages"][page_n - 1]
    nt = set(norm_tokens(needle))
    if not nt: return None
    best, bs = None, 0.0
    for l in p["lines"]:
        lt = set(norm_tokens(l["t"]))
        if not lt: continue
        s = len(nt & lt) / max(1, min(len(nt), len(lt)))
        if s > bs and (nt & lt): best, bs = l, s
    if best and bs >= 0.34:
        return {"page_w": p["w"], "page_h": p["h"], "box": best["b"]}
    return None

def ev(doc, page, quote, role="target", value=None, label=None, table=None):
    pg = doc["pages"][page - 1] if doc and page and page <= len(doc["pages"]) else {}
    return {"role": role, "doc": doc["name"] if doc else "", "docid": doc.get("id") if doc else None, "page": page, "plabel": label or pg.get("label"),
            "quote": (quote or "")[:380], "value": value, "table": table, "loc": locate(doc, page, quote) if doc and doc["kind"] == "pdf" else None}

def add(ctx, check, category, severity, title, desc, evidence, requirement=None, action="", conf=0.8, tags=None):
    f = {"id": f"F{next(_ctr):04d}", "check": check, "category": category, "severity": severity, "title": title, "description": desc, "evidence": evidence,
         "requirement": requirement or {"text": "IRC / MoRTH-based standards baseline (built-in)", "source": "baseline-profile", "status": "from baseline"},
         "action": action, "confidence": conf, "status": STATUS, "tags": tags or []}
    ov = (ctx.profile.get("severity_overrides") or {}).get(check)
    if ov: f["severity"] = ov
    ctx.findings.append(f)
    return f

def numclose(a, b, rel=0.02, abs_=1e-6):
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))
