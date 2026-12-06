"""Estimate / BOQ checks that recompute rather than merely read: line amounts, unit consistency, duplicated lines and statistical rate outliers.

These are deterministic or robust-statistics checks (no external model), so they work offline and can be explained line by line.
"""
import re, math, statistics, collections
from ..intel.textutil import norm_tokens
from .common import add, ev
from .checks_integrity import _num

HDR = {"qty": r"^(qty|quantity)\b", "rate": r"^rate\b", "amt": r"^(amount|total amount)\b", "desc": r"description|^item$|particulars", "unit": r"^(unit|uom)\b", "per": r"^per\b|^rate unit"}
UNITS = {"cum": "cum", "cu.m": "cum", "cu.m.": "cum", "m3": "cum", "cubic metre": "cum", "cubic meter": "cum", "sqm": "sqm", "sq.m": "sqm", "sq.m.": "sqm", "m2": "sqm",
         "rmt": "rmt", "rm": "rmt", "r.m.": "rmt", "mtr": "rmt", "m": "rmt", "metre": "rmt", "meter": "rmt", "km": "km", "kg": "kg", "mt": "mt", "tonne": "mt", "ton": "mt",
         "nos": "nos", "no": "nos", "no.": "nos", "each": "nos", "ha": "ha", "hectare": "ha", "ls": "ls", "lump sum": "ls", "ltr": "ltr", "litre": "ltr"}

def _unit(c):
    u = re.sub(r"\s+", " ", (c or "").strip().lower()).strip(".")
    return UNITS.get(u) or UNITS.get(u + ".")

def _cols(rows):
    """Locate the header row and the quantity / rate / amount columns of a BOQ-like table."""
    for i, r in enumerate(rows[:10]):
        cells = [re.sub(r"\s+", " ", c.strip().lower()) for c in r]
        m = {}
        for k, rx in HDR.items():
            for j, c in enumerate(cells):
                if c and j not in m.values() and re.search(rx, c): m[k] = j; break
        if {"qty", "rate", "amt"} <= m.keys(): return i, m
    return None, None

def _lines(ctx):
    """Yield (doc, page, table, header_index, cols, [(row_index, row, qty, rate, amount)]) for every BOQ-like table."""
    for d in ctx.docs:
        for p in d["pages"]:
            if "hidden-sheet" in p["flags"]: continue
            for t in p.get("tables", []):
                rows = t["rows"]
                if len(rows) < 4: continue
                hi, m = _cols(rows)
                if hi is None: continue
                out = []
                for ri in range(hi + 1, len(rows)):
                    r = rows[ri]
                    if all(re.fullmatch(r"\d{1,2}", c.strip()) for c in r if c.strip()): continue   # column-number row (1 2 3 …)
                    g = lambda k: _num(r[m[k]]) if k in m and m[k] < len(r) else None
                    q, rt, a = g("qty"), g("rate"), g("amt")
                    if q is None or rt is None or a is None: continue
                    out.append((ri, r, q, rt, a))
                if len(out) >= 2: yield d, p, t, hi, m, out

def _lab(p): return p.get("label") or p["n"]

def check_boq_amounts(ctx):
    """Line amount must equal quantity × rate."""
    for d, p, t, hi, m, L in _lines(ctx):
        bad = []
        for ri, r, q, rt, a in L:
            exp = q * rt
            if exp == 0 and a == 0: continue
            if abs(a - exp) <= max(1.0, 0.002 * abs(exp)): continue
            bad.append((abs(a - exp), ri, r, q, rt, a, exp))
        if not bad: continue
        bad.sort(reverse=True); tot = sum(b[0] for b in bad); w = bad[0]
        sev = "Critical" if tot > 10000 and w[0] / max(1, abs(w[6])) > 0.01 else "Major"
        evs = [ev(d, p["n"], " | ".join(c for c in b[2] if c)[:300], "target", value=round(b[5], 2), table=t.get("caption")) for b in bad[:3]]
        evs.append(ev(d, p["n"], f"Recomputed worst line: {w[3]:,.2f} × {w[4]:,.2f} = {w[6]:,.2f}", "other", value=round(w[6], 2)))
        add(ctx, "estimate.line_amount", "Arithmetic", sev, f"{len(bad)} line amount(s) differ from quantity × rate (p. {_lab(p)})",
            f"{len(bad)} of {len(L)} priced lines do not equal quantity × rate; worst: stated {w[5]:,.2f} against recomputed {w[6]:,.2f} (difference {w[5] - w[6]:+,.2f}); total absolute difference {tot:,.2f}.",
            evs, requirement={"text": "Line amount = quantity × rate", "source": "deterministic recomputation", "status": "verified calculation"},
            action="Recompute the flagged lines from their quantity and rate and correct the amount (or the quantity / rate if the amount is right); then refresh every abstract that sums these lines.", conf=0.9)

def check_boq_units(ctx):
    """The unit a quantity is counted in must be the unit the rate is quoted for."""
    for d, p, t, hi, m, L in _lines(ctx):
        if "unit" not in m or "per" not in m: continue
        bad = []
        for ri, r, q, rt, a in L:
            u1 = _unit(r[m["unit"]]) if m["unit"] < len(r) else None; u2 = _unit(r[m["per"]]) if m["per"] < len(r) else None
            if u1 and u2 and u1 != u2 and q and rt: bad.append((ri, r, u1, u2))
        if bad:
            add(ctx, "estimate.unit_mismatch", "Consistency", "Major", f"Quantity unit differs from rate unit on {len(bad)} line(s) (p. {_lab(p)})",
                f"Quantity is measured in one unit but the rate is quoted per a different unit, e.g. {bad[0][2]} vs {bad[0][3]}. The amount is then not meaningful.",
                [ev(d, p["n"], " | ".join(c for c in b[1] if c)[:300], "target", table=t.get("caption")) for b in bad[:3]],
                requirement={"text": "Unit of quantity = unit of rate", "source": "deterministic check", "status": "verified calculation"},
                action="Convert the quantity or the rate so both use the same unit, then recompute the amount.", conf=0.85)

def check_boq_duplicates(ctx):
    """Same description, unit, quantity and rate appearing twice: a classic copy-paste double count."""
    seen = {}
    for d, p, t, hi, m, L in _lines(ctx):
        if "desc" not in m: continue
        for ri, r, q, rt, a in L:
            if q <= 0 or rt <= 0 or m["desc"] >= len(r): continue
            desc = " ".join(norm_tokens(r[m["desc"]]))
            if len(desc) < 25: continue
            k = (desc, round(q, 3), round(rt, 2))
            seen.setdefault(k, []).append((d, p, t, r, ri))
    n = 0
    for k, hits in seen.items():
        locs = {(h[0]["id"], h[1]["n"], h[4]) for h in hits}
        if len(locs) < 2: continue
        n += 1
        if n > 12: break
        h0, h1 = hits[0], hits[1]
        add(ctx, "estimate.duplicate_line", "Consistency", "Major", f"Possible duplicated BOQ line (p. {_lab(h0[1])} and p. {_lab(h1[1])})",
            f"Two lines carry the same description, quantity ({k[1]:,}) and rate ({k[2]:,}); the amount may be counted twice.",
            [ev(h[0], h[1]["n"], " | ".join(c for c in h[3] if c)[:300], "target", table=h[2].get("caption")) for h in hits[:2]],
            requirement={"text": "No item is priced twice", "source": "deterministic check", "status": "for officer review"},
            action="Confirm whether both lines are genuinely required (different location / structure); if not, delete one and refresh the abstract.", conf=0.6)

def check_rate_outliers(ctx):
    """Robust statistical outlier test (median / MAD on log-rate) across lines of the same item: flags rates far from the rest of the same estimate."""
    groups = collections.defaultdict(list)
    for d, p, t, hi, m, L in _lines(ctx):
        if "desc" not in m: continue
        for ri, r, q, rt, a in L:
            if q <= 0 or rt <= 0 or m["desc"] >= len(r): continue
            toks = norm_tokens(r[m["desc"]])
            if len(toks) < 4: continue
            unit = _unit(r[m["per"]]) if "per" in m and m["per"] < len(r) else (_unit(r[m["unit"]]) if "unit" in m and m["unit"] < len(r) else None)
            groups[(" ".join(toks[:10]), unit)].append((rt, d, p, t, r))
    n = 0
    for (key, unit), G in groups.items():
        if len(G) < 4: continue
        rates = [math.log(g[0]) for g in G]; med = statistics.median(rates); mad = statistics.median(abs(x - med) for x in rates)
        for g, x in zip(G, rates):
            ratio = math.exp(abs(x - med))
            z = 0.6745 * (x - med) / mad if mad > 1e-9 else (3.6 if ratio > 2 else 0)
            if abs(z) > 3.5 and ratio > 1.5:
                n += 1
                if n > 10: return
                d, p, t, r = g[1], g[2], g[3], g[4]
                add(ctx, "estimate.rate_outlier", "Consistency", "Minor", f"Rate far from the same item elsewhere in the estimate (p. {_lab(p)})",
                    f"This line is priced at {g[0]:,.2f} whereas {len(G)} lines for the same item have a median of {math.exp(med):,.2f} ({ratio:.1f}× apart). Statistical outlier (robust median / MAD test) — for officer judgement.",
                    [ev(d, p["n"], " | ".join(c for c in r if c)[:300], "target", value=g[0], table=t.get("caption"))],
                    requirement={"text": "Consistent rate for the same item within one estimate", "source": "statistical outlier test", "status": "for officer review"},
                    action="Check the rate analysis / SOR reference for this line and justify or correct the rate.", conf=0.5, tags=["statistical"])

ALL = [check_boq_amounts, check_boq_units, check_boq_duplicates, check_rate_outliers]
