import re
CH = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,3})\s*\+\s*(\d{3})(?:\.(\d{1,3}))?(?!\d)")
KM = re.compile(r"\bkm\.?\s*(\d{1,3}\.\d{1,3})\b", re.I)
SL = re.compile(r"\b(?:km|ch(?:ainage|\.)?)\.?\s*(\d{1,3})\s*/\s*(\d{3})\b", re.I)     # Km 12/500 style

def parse_ch(s):
    m = CH.search(str(s))
    if m:
        return int(m.group(1)) * 1000 + int(m.group(2)) + (float("0." + m.group(3)) if m.group(3) else 0)
    m = SL.search(str(s))
    if m: return int(m.group(1)) * 1000 + int(m.group(2))
    m = KM.search(str(s))
    if m: return float(m.group(1)) * 1000
    return None

def fmt(m): return f"{int(m // 1000)}+{int(round(m % 1000)):03d}"

def all_chainages(text):
    out = [(int(m.group(1)) * 1000 + int(m.group(2)), m.group(0)) for m in CH.finditer(text)]
    out += [(int(m.group(1)) * 1000 + int(m.group(2)), m.group(0)) for m in SL.finditer(text)]
    return out

_T = r"(?:(\d{1,3})\s*\+\s*(\d{3})|(\d{1,3})\s*/\s*(\d{3})|(\d{1,3}\.\d{1,3}))"
_P = r"(?:km\.?|ch(?:ainage|\.)?|chainage)?\.?\s*"
EXT = re.compile(r"(?:from\s+)?" + r"(?:km\.?|ch(?:ainage)?\.?)\s*" + _T + r"\s*(?:km)?\s*(?:to|-|–|—|and)\s*" + _P + _T, re.I)
def _tok(g, o):
    if g[o] is not None: return int(g[o]) + int(g[o + 1]) / 1000
    if g[o + 2] is not None: return int(g[o + 2]) + int(g[o + 3]) / 1000
    return float(g[o + 4])

def project_extent(pages):
    """Declared project extent: 'from km A to km B' in any usual form (12.500 / 12+500 / 12/500, with Km or Ch. prefixes); most common wins."""
    found = []
    for p in pages:
        t = re.sub(r"\s+", " ", p.get("text", ""))
        for m in EXT.finditer(t):
            g = m.groups()
            try: a, b = _tok(g, 0), _tok(g, 5)
            except Exception: continue
            a, b = round(a, 3), round(b, 3)
            if 0 <= a < b < 1000 and b - a > 1: found.append((a, b, p["n"], p.get("label"), t[max(0, m.start() - 30):m.end() + 30]))
    return found

def table_ranges(rows):
    """Detect (from,to,length) chainage ranges in a table. Returns list of dicts with row index."""
    if not rows: return []
    ncol = max(len(r) for r in rows)
    chc = []
    for j in range(ncol):
        vals = [parse_ch(r[j]) for r in rows if j < len(r) and CH.search(str(r[j]))]
        if len(vals) >= 2: chc.append(j)
    out = []
    lencol = None
    for hr in rows[:3]:
        for j, c in enumerate(hr):
            if re.search(r"\blength\b|\blen\.?\b|\bdistance\b", str(c), re.I) and j not in chc: lencol = j; break
        if lencol is not None: break
    if len(chc) >= 2:
        a, b = chc[0], chc[1]
        for i, r in enumerate(rows):
            if max(a, b) < len(r) and CH.search(str(r[a])) and CH.search(str(r[b])):
                s, e = parse_ch(r[a]), parse_ch(r[b])
                ln = None
                if lencol is not None and lencol < len(r):
                    try: ln = float(re.sub(r"[^\d.]", "", str(r[lencol])) or "x")
                    except Exception: ln = None
                for j in range(b + 1, len(r)) if ln is None else ():
                    try:
                        v = float(str(r[j]).replace(",", ""))
                        if abs(v - (e - s)) < 0.3 * max(1, abs(e - s)) + 5 or abs(v * 1000 - (e - s)) < 50: ln = v; break
                    except Exception: pass
                out.append({"row": i, "start": s, "end": e, "len": ln, "cells": r})
    return out
