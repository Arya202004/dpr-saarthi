import re, difflib
STOP = set("a an and are as at be by for from in is it of on or the to with this that these those shall will".split())
SYN = [("survey", "investigation", "reconnaissance"), ("junction", "intersection"), ("bypass", "realignment"), ("estimate", "estimation", "cost"),
       ("bridge", "structure"), ("environment", "environmental"), ("socio", "socioeconomic"), ("drainage", "drain"), ("signs", "signage"), ("traffic", "volume")]
SYNMAP = {w: g[0] for g in SYN for w in g}

def norm_tokens(t):
    t = re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower())
    toks = []
    for w in t.split():
        if w in STOP or w.isdigit(): continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"): w = w[:-1]
        toks.append(SYNMAP.get(w, w))
    return toks

def norm(t): return " ".join(norm_tokens(t))

def sim(a, b):
    ta, tb = set(norm_tokens(a)), set(norm_tokens(b))
    if not ta or not tb: return 0.0
    jac = len(ta & tb) / len(ta | tb)
    cont = len(ta & tb) / min(len(ta), len(tb))
    seq = difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
    return max(jac, 0.85 * cont if min(len(ta), len(tb)) >= 2 else 0, seq * 0.95)

def flat(page_text): return re.sub(r"\s+", " ", page_text or "")

def sentences(text):
    t = flat(text)
    parts = re.split(r"(?<=[\.;])\s+(?=[A-Z0-9•\(])", t)
    return [p.strip() for p in parts if 25 <= len(p.strip()) <= 600]

NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10}
def to_num(s):
    s = str(s).strip().lower().replace(",", "")
    if s in NUMW: return float(NUMW[s])
    try: return float(s)
    except Exception: return None
