"""Document-internal and cross-document checks. These need no benchmark – they are what a reviewer's calculator,
index and eyes do: arithmetic, chainage logic, conflicting values, foreign content, broken references, hidden text."""
import re, collections, hashlib
from ..intel import chainage as CH
from ..intel.textutil import flat, norm, sim, NUMW
from ..intel.params import LEXMAP
from .common import add, ev, numclose

NUMRE = re.compile(r"^\(?-?\s*[\d,]+(?:\.\d+)?\s*\)?$")
def _num(c):
    c = (c or "").replace(",", "").replace(" ", "")
    return float(c.strip("()")) if NUMRE.match(c) and c.strip("()") not in ("", "-") else None

SUBROW = re.compile(r"\b(sub[\s\-]*total|total|cum|gst|cess|contingenc|tax|say|rounded|abstract)\b", re.I)
COSTCTX = re.compile(r"cost|estimate|boq|bill|quantit|abstract|amount|rupees|crore|lakh|rate", re.I)

def check_arithmetic(ctx):
    for d in ctx.docs:
        for p in d["pages"]:
            if "hidden-sheet" in p["flags"]: continue
            for t in p.get("tables", []):
                rows = t["rows"]
                if len(rows) < 3: continue
                cap = (t.get("caption") or "") + " " + " ".join(rows[0])
                money = bool(COSTCTX.search(cap)) or bool(COSTCTX.search(p.get("text", "")[:600]))
                _ser = [r[0].strip() for r in rows if r and re.fullmatch(r"\d{1,3}", r[0].strip())]
                if _ser and int(_ser[0]) > 1: tot_idx = []  # continuation page of a longer table: total covers rows on other pages
                else: tot_idx = None
                if tot_idx is None: tot_idx = [i for i, r in enumerate(rows) if r and re.match(r"^\s*(grand\s+total|sub[\s\-]*total|total|sum)\b", (next((c for c in r if c), "")), re.I)]
                start = 0
                for ti in tot_idx:
                    block = rows[start:ti]
                    ncol = max(len(r) for r in rows)
                    for j in range(ncol):
                        col = [(_num(r[j]) if j < len(r) else None) for r in block]
                        vals = [v for v in col if v is not None]
                        tv = _num(rows[ti][j]) if j < len(rows[ti]) else None
                        if len(vals) < 2 or tv is None: continue
                        # skip serial-number-like columns
                        if vals == list(range(1, len(vals) + 1)) or all(float(v).is_integer() and v <= len(rows) + 2 for v in vals) and j == 0: continue
                        s = sum(vals)
                        if any(numclose(sum(vals[-k:]), tv, 0.0, 0.6) for k in range(2, len(vals) + 1)): continue  # total matches the rows just above it (page holds several tables)
                        if s <= 0 or not (0.5 <= tv / s <= 2.0): continue  # not a plain column total (mixed summary row) – avoid false alarms
                        if numclose(s, tv, 0.0, max(0.6, 0.002 * abs(tv))): continue
                        if tv != 0 and abs(s - tv) / abs(tv) < 0.0005: continue
                        # Guards against subtotal structure: the 'sum' often double-counts a subtotal, GST/cess/contingency line or cumulative row.
                        if numclose(s, 2 * tv, 0.005, 1) or any(numclose(v, tv, 0.0005, 0.5) for v in vals): continue
                        blk_lbl = " ".join(next((c for c in r if c and _num(c) is None), "") for r in block)
                        sub_rows = bool(SUBROW.search(blk_lbl))
                        diff = abs(s - tv); explained = any(numclose(diff, v, 0.002, 0.6) for v in vals)
                        if sub_rows or explained or numclose(s, tv / 2, 0.005, 1) or diff <= 1.0: sev = "Advisory"
                        elif money and t.get("method") == "ruled" and len(vals) >= 3 and abs(s - tv) / max(1, abs(tv)) > 0.001: sev = "Critical"
                        else: sev = "Major"
                        add(ctx, "arith.column_total", "Arithmetic", sev, f"Column total does not equal sum of items (p. {p.get('label') or p['n']})",
                            f"{rows[ti][0] if rows[ti][0] else 'Total'}: stated {tv:,.2f}; recomputed sum of {len(vals)} rows = {s:,.2f} (difference {tv - s:+,.2f}).",
                            [ev(d, p["n"], " | ".join(rows[ti]), "target", value=tv, table=t.get("caption")), ev(d, p["n"], f"Recomputed sum = {s:,.2f}", "other", value=round(s, 2))],
                            requirement={"text": "Arithmetic integrity of stated totals", "source": "deterministic recomputation", "status": "verified calculation"},
                            action="Correct the total or the line items and re-issue the table; check that dependent summaries use the corrected figure." + (" The table contains subtotal/tax/cumulative rows or the gap equals one line item, so the stated total may follow a different structure - confirm before treating as an error." if sev == "Advisory" else ""), conf=(0.85 if t.get("method") == "ruled" else 0.7) if sev != "Advisory" else 0.35)
                        break
                    start = ti + 1
                # S.No continuity
                first = [r[0] for r in rows if r and re.fullmatch(r"\d{1,3}", r[0].strip())]
                if len(first) >= 8:
                    seq = [int(x) for x in first]
                    exp = list(range(seq[0], seq[0] + len(seq)))
                    if seq != exp and sorted(seq) != sorted(set(seq)):
                        dup = [k for k, v in collections.Counter(seq).items() if v > 1][:5]
                        add(ctx, "arith.serial_dup", "Consistency", "Minor", f"Duplicate serial numbers in table (p. {p.get('label') or p['n']})", f"Serial numbers repeat: {dup}.",
                            [ev(d, p["n"], " | ".join(rows[0]), "target", table=t.get("caption"))], action="Renumber and confirm no row is duplicated.", conf=0.55)
                    elif seq != exp and len(set(seq)) == len(seq) and max(seq) - min(seq) + 1 > len(seq):
                        gaps = sorted(set(range(min(seq), max(seq) + 1)) - set(seq))[:6]
                        add(ctx, "arith.serial_gap", "Completeness", "Minor", f"Serial-number gap in table (p. {p.get('label') or p['n']})", f"Missing serial numbers: {gaps}.",
                            [ev(d, p["n"], " | ".join(rows[0]), "target", table=t.get("caption"))], action="Check whether rows were deleted.", conf=0.5)

def check_chainage(ctx):
    for d in ctx.docs:
        found = CH.project_extent(d["pages"])
        ext = collections.Counter((a, b) for a, b, *_ in found)
        if len(ext) > 1:
            top = ext.most_common()
            first_alt = next(x for x in found if (x[0], x[1]) != top[0][0])
            first_main = next(x for x in found if (x[0], x[1]) == top[0][0])
            add(ctx, "chainage.extent_conflict", "Consistency", "Major", "Project extent stated with different chainages",
                "Declared 'from km … to km …' differs across the document: " + "; ".join(f"{a:g}–{b:g} (×{n})" for (a, b), n in top[:4]) + ".",
                [ev(d, first_main[2], first_main[4], "target", value=f"{first_main[0]}–{first_main[1]}"), ev(d, first_alt[2], first_alt[4], "target", value=f"{first_alt[0]}–{first_alt[1]}")],
                requirement={"text": "A single, consistent project extent", "source": "internal consistency", "status": "verified comparison"},
                action="Confirm the correct start/end chainage and correct running headers / titles / schedules.", conf=0.8)
        if ext:
            (ea, eb), _n = ext.most_common(1)[0]
            pl = [f for f in ctx.intel[d["id"]]["facts"] if f["key"] == "project_length" and re.search(r"(?:project|total|road)\s+length|length\s+of\s+(?:the\s+)?(?:project|road|highway|stretch)", f["quote"], re.I)
                  and not re.search(r"less than|more than|greater than|exceed|above|below|threshold|up to|upto|beyond", f["quote"], re.I)]
            if pl:
                f0 = max(pl, key=lambda f: f["value"]); span = eb - ea
                if f0["value"] > 0 and abs(span - f0["value"]) / f0["value"] > 0.03 and abs(span - f0["value"]) > 0.3:
                    add(ctx, "chainage.extent_vs_length", "Arithmetic", "Major", f"Stated project length {f0['value']:g} km ≠ chainage extent {span:g} km (km {ea:g}–{eb:g})",
                        f"The DPR gives the project extent as km {ea:g} to km {eb:g} ({span:.3f} km) but states a project length of {f0['value']:g} km.",
                        [ev(d, f0["page"], f0["quote"], "target", value=f0["value"])], requirement={"text": "Project length = end chainage − start chainage", "source": "deterministic recomputation", "status": "verified calculation"},
                        action="Reconcile the stated length with the start and end chainages (or explain the difference, e.g. bypass or realignment).", conf=0.75)
        # tables with ranges
        for p in d["pages"]:
            for t in p.get("tables", []):
                rr = CH.table_ranges(t["rows"])
                if len(rr) < 2: continue
                def _agrees(r):
                    if r["len"] is None: return False
                    L = r["end"] - r["start"]; return abs(r["len"] * 1000 - L) <= max(6, 0.02 * L) or abs(r["len"] - L) <= max(6, 0.02 * L)
                trust_len = any(_agrees(r) for r in rr)      # a "length" column that never matches chainage difference is some other length (e.g. of a utility line)
                for r in rr:
                    if r["end"] < r["start"] - 0.5:
                        add(ctx, "chainage.reversed", "Consistency", "Major", f"Chainage range reversed ({CH.fmt(r['start'])} → {CH.fmt(r['end'])})", "'To' chainage is smaller than 'From' chainage.",
                            [ev(d, p["n"], " | ".join(r["cells"]), "target", table=t.get("caption"))], action="Correct the chainage entries.", conf=0.8)
                    if trust_len and r["len"] is not None and r["end"] >= r["start"] - 0.5:
                        L = r["end"] - r["start"]; v = r["len"]
                        as_km = abs(v * 1000 - L) <= max(6, 0.02 * L)
                        as_m = abs(v - L) <= max(6, 0.02 * L)
                        if not (as_km or as_m):
                            add(ctx, "chainage.length_mismatch", "Arithmetic", "Major", f"Length ≠ chainage difference ({CH.fmt(r['start'])}–{CH.fmt(r['end'])})",
                                f"Stated length {v:g} vs chainage difference {L / 1000:.3f} km ({L:.0f} m).", [ev(d, p["n"], " | ".join(r["cells"]), "target", table=t.get("caption"), value=v)],
                                requirement={"text": "Length = To − From", "source": "deterministic recomputation", "status": "verified calculation"}, action="Correct the length or chainages.", conf=0.8)
                if len(rr) < 3: continue
                srt = rr
                cont = sum(1 for a, b in zip(srt, srt[1:]) if abs(a["end"] - b["start"]) <= 1)
                if cont >= 0.6 * (len(srt) - 1):
                    for a, b in zip(srt, srt[1:]):
                        gap = b["start"] - a["end"]
                        if abs(gap) > 1:
                            add(ctx, "chainage.gap_overlap", "Consistency", "Major", f"Chainage {'gap' if gap > 0 else 'overlap'} of {abs(gap):.0f} m between {CH.fmt(a['end'])} and {CH.fmt(b['start'])}",
                                "A table that is otherwise continuous has a discontinuity here.", [ev(d, p["n"], " | ".join(a["cells"]), "target", table=t.get("caption")), ev(d, p["n"], " | ".join(b["cells"]), "target")],
                                action="Check for a missing/overlapping segment.", conf=0.7)
                            break
        # outside project extent
        if ext:
            (a, b), _ = ext.most_common(1)[0]
            lo, hi = a * 1000 - 1500, b * 1000 + 1500
            outs = collections.defaultdict(list)
            for p in d["pages"]:
                for m in list(CH.CH.finditer(p.get("body", p["text"]))) + list(CH.SL.finditer(p.get("body", p["text"]))):
                    v = int(m.group(1)) * 1000 + int(m.group(2))
                    if not (lo <= v <= hi) and 1000 <= v <= 900000: outs[p["n"]].append((v, m.group(0)))
            if outs:
                pg = sorted(outs, key=lambda k: -len(outs[k]))[:1][0]
                ex = outs[pg][0]
                txt = next((l["t"] for l in d["pages"][pg - 1]["lines"] if ex[1].replace(" ", "") in l["t"].replace(" ", "")), ex[1])
                add(ctx, "chainage.outside_extent", "Consistency", "Major", f"{sum(len(v) for v in outs.values())} chainage value(s) outside the declared extent km {a:g}–{b:g}",
                    f"e.g. {ex[1]} on p. {d['pages'][pg - 1].get('label') or pg}. Pages affected: {', '.join(str(k) for k in sorted(outs)[:10])}. Possible carry-over from another project.",
                    [ev(d, pg, txt, "target", value=ex[1])], requirement={"text": f"Chainages within project extent km {a:g}–{b:g}", "source": "internal consistency", "status": "verified comparison"},
                    action="Check the table/paragraph for copy-paste content from another project.", conf=0.7)

KEYS_SINGLE = ("project_length", "project_cost", "civil_cost", "eirr", "firr", "construction_period", "design_msa")
def check_consistency(ctx):
    allf = collections.defaultdict(list)
    for d in ctx.docs:
        for f in ctx.intel[d["id"]]["facts"]:
            if f["key"] in KEYS_SINGLE: allf[f["key"]].append((d, f))
    for key, lst in allf.items():
        groups = []
        for d, f in lst:
            for g in groups:
                gv = g[0][1]["value"]
                scaled = key in ("project_cost", "civil_cost") and any(numclose(gv * k, f["value"], 0.01) or numclose(gv, f["value"] * k, 0.01) for k in (10, 100, 1e3, 1e5, 1e7))  # Rs vs lakh vs crore
                scope = key == "project_length" and any(re.search(r"district|lies within|portion|of which|package|section", x[1].get("quote") or "", re.I) for x in (g[0], (d, f)))
                if numclose(gv, f["value"], 0.01) or scaled or scope: g.append((d, f)); break
            else: groups.append([(d, f)])
        if len(groups) < 2: continue
        groups.sort(key=lambda g: -len(g))
        a, b = groups[0][0], groups[1][0]
        if key in ("design_msa",): continue
        add(ctx, "consistency." + key, "Consistency", "Major", f"{LEXMAP[key][0]}: conflicting values ({a[1]['value']:g} vs {b[1]['value']:g})",
            f"{LEXMAP[key][0]} appears with different values: {a[1]['value']:g} ({a[0]['name']} p. {a[1]['plabel'] or a[1]['page']}) and {b[1]['value']:g} ({b[0]['name']} p. {b[1]['plabel'] or b[1]['page']}). Context may differ; officer to confirm.",
            [ev(a[0], a[1]["page"], a[1]["quote"], "target", value=a[1]["value"]), ev(b[0], b[1]["page"], b[1]["quote"], "target", value=b[1]["value"])],
            requirement={"text": "Single source of truth for a project parameter", "source": "internal consistency", "status": "verified comparison"},
            action="Reconcile the values across chapters/documents and cite one source.", conf=0.55)

# Parameters that should normally have one adopted value, but can legitimately differ by terrain, reach or element.
# Flagged only when exactly two values are in play, as Minor / low confidence, with the officer asked to confirm the context.
PARAM_RANGES = {"design_speed": (20, 140), "carriageway_width": (3, 20), "design_life": (8, 35), "subgrade_cbr": (1, 40)}
def check_param_conflicts(ctx):
    allf = collections.defaultdict(list)
    for d in ctx.docs:
        for f in ctx.intel[d["id"]]["facts"]:
            r = PARAM_RANGES.get(f["key"])
            if r and r[0] <= f["value"] <= r[1]: allf[f["key"]].append((d, f))
    for key, lst in allf.items():
        vals = sorted({round(f["value"], 3) for _, f in lst})
        if len(vals) != 2: continue
        A = next((x for x in lst if round(x[1]["value"], 3) == vals[0]), None); B = next((x for x in lst if round(x[1]["value"], 3) == vals[1]), None)
        if not (A and B) or (A[0]["id"] == B[0]["id"] and A[1]["page"] == B[1]["page"] and A[1]["quote"] == B[1]["quote"]): continue
        lab = LEXMAP[key][0]
        add(ctx, "consistency." + key, "Consistency", "Minor", f"{lab}: two different values ({vals[0]:g} vs {vals[1]:g})",
            f"{lab} is stated as {A[1]['value']:g} ({A[0]['name']} p. {A[1]['plabel'] or A[1]['page']}) and as {B[1]['value']:g} ({B[0]['name']} p. {B[1]['plabel'] or B[1]['page']}). It may legitimately differ by terrain, reach or element; officer to confirm which applies.",
            [ev(A[0], A[1]["page"], A[1]["quote"], "target", value=A[1]["value"]), ev(B[0], B[1]["page"], B[1]["quote"], "target", value=B[1]["value"])],
            requirement={"text": "A design parameter should be stated consistently, or its scope of application made explicit", "source": "internal consistency", "status": "verified comparison"},
            action="Confirm the intended value, or state the section / element each value applies to.", conf=0.45)

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
          "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Orissa", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Jammu", "Kashmir", "Ladakh"]
NH = re.compile(r"\bNH[\s\-]*(\d{1,3}[A-Z]?)\b")
def check_contamination(ctx):
    for d in ctx.docs:
        if d["kind"] not in ("pdf", "docx"): continue
        nh = collections.Counter(); ctxs = collections.defaultdict(list)
        for p in d["pages"]:
            t = flat(p.get("body", p["text"]))
            for m in NH.finditer(t):
                if t[max(0, m.start() - 3):m.start()].rstrip().endswith("/") or re.match(r"\.\d", t[m.end():m.end() + 2]): continue  # circular refs "RW/NH-23", table values "NH 10.0"
                nh[m.group(1)] += 1; ctxs[m.group(1)].append((p["n"], t[max(0, m.start() - 70):m.end() + 70]))
        if nh and nh.most_common(1)[0][1] >= 8:
            dom = nh.most_common(1)[0][0]
            for k, n in nh.items():
                if k == dom or n > 3: continue
                real = [c for c in ctxs[k] if not re.search(r"junction|intersect|cross|connect|joins|meets|link|bypass|merge|terminat|starts|ends|spur|diver|\bVR\b|\bODR\b|\bMDR\b|via\b|route|NH-?\d+\s*\(", c[1], re.I)]
                if real:
                    pg, q = real[0]
                    add(ctx, "contamination.nh", "Consistency", "Major", f"Reference to NH-{k} in a document about NH-{dom}",
                        f"NH-{k} appears {n}× against NH-{dom} ×{nh[dom]}; context does not indicate an intersecting road. Possible text carried over from another DPR.",
                        [ev(d, pg, q, "target", value=f"NH-{k}")], requirement={"text": "Document content confined to the project", "source": "internal consistency", "status": "verified comparison"},
                        action="Check and correct the passage; confirm no data from another project was reused.", conf=0.6)
        sc = collections.Counter(); sctx = collections.defaultdict(list)
        for p in d["pages"]:
            t = flat(p.get("body", p["text"]))
            for s in STATES:
                for m in re.finditer(r"\b" + s + r"\b", t):
                    sc[s] += 1; sctx[s].append((p["n"], t[max(0, m.start() - 100):m.end() + 100]))
        if sc and sc.most_common(1)[0][1] >= 10:
            for s, n in sc.items():
                if n > 2 or s == sc.most_common(1)[0][0]: continue
                real = [c for c in sctx[s] if sum(1 for o in STATES if o != s and o in c[1]) == 0 and not re.search(r"border|neighbo|adjoin|influence|migrat|connect|link|state of india|all[\s\-]india", c[1], re.I)]
                if real:
                    pg, q = real[0]
                    add(ctx, "contamination.state", "Consistency", "Advisory", f"Isolated mention of {s} (project is in {sc.most_common(1)[0][0]})",
                        f"'{s}' occurs {n}× against {sc.most_common(1)[0][0]} ×{sc.most_common(1)[0][1]}, outside any list of states.", [ev(d, pg, q, "target", value=s)],
                        action="Confirm it is intended (e.g. data source) and not carried over from another project.", conf=0.4)

PH = re.compile(r"\bX{3,}\b|\bTBD\b|\bto be (?:filled|added|updated|decided|furnished)\b|lorem ipsum|\bdummy\b|Error! (?:Reference|Bookmark)[^\.]{0,40}|\[\s*insert[^\]]*\]|<<[^>]+>>|#REF!", re.I)
def check_placeholders(ctx):
    for d in ctx.docs:
        hits = []
        for p in d["pages"]:
            for m in PH.finditer(flat(p["text"])):
                hits.append((p["n"], m.group(0), flat(p["text"])[max(0, m.start() - 60):m.end() + 60]))
        if hits:
            add(ctx, "text.placeholder", "Completeness", "Minor", f"{len(hits)} unresolved placeholder / broken cross-reference marker(s)",
                "Found: " + ", ".join(sorted({h[1][:30] for h in hits})[:6]) + f" (pages {', '.join(str(h[0]) for h in hits[:8])}).", [ev(d, hits[0][0], hits[0][2], "target", value=hits[0][1])],
                action="Resolve each placeholder before submission.", conf=0.8)

WNUM = re.compile(r"\b(one|two|three|four|five|six|eight|ten)\s*\(\s*0?(\d{1,2})\s*\)", re.I)
def check_numwords(ctx):
    for d in ctx.docs:
        bad = []
        for p in d["pages"]:
            for m in WNUM.finditer(flat(p["text"])):
                if NUMW[m.group(1).lower()] != int(m.group(2)): bad.append((p["n"], flat(p["text"])[max(0, m.start() - 50):m.end() + 40], m.group(0)))
        if bad:
            add(ctx, "text.numword", "Consistency", "Minor", f"{len(bad)} number-in-words ≠ figure", f"e.g. '{bad[0][2]}'.", [ev(d, bad[0][0], bad[0][1], "target", value=bad[0][2])],
                action="Correct the figure or the words.", conf=0.85)

XREF = re.compile(r"\b(Table|Fig(?:ure)?\.?)\s*(\d{1,2}\.\d{1,2}[A-Za-z]?)\b")
def check_xrefs(ctx):
    d = ctx.primary
    caps = {(c["kind"], c["no"]) for c in ctx.intel[d["id"]]["outline"]["captions"]}
    if len(caps) < 10: return
    cnt, first = collections.Counter(), {}
    for p in d["pages"]:
        for m in XREF.finditer(flat(p.get("body", p["text"]))):
            kind = "table" if m.group(1).lower().startswith("t") else "figure"
            key = (kind, m.group(2))
            if key not in caps and not any(c[0] == kind and c[1] == m.group(2) for c in caps):
                cnt[key] += 1; first.setdefault(key, (p["n"], flat(p["text"])[max(0, m.start() - 60):m.end() + 60]))
    miss = [k for k, n in cnt.items()]
    if len(miss) >= 1:
        k0 = miss[0]
        add(ctx, "xref.unresolved", "Consistency", "Minor", f"{len(miss)} table/figure reference(s) with no matching caption",
            "Cited but not captioned: " + ", ".join(f"{k[0].title()} {k[1]}" for k in miss[:10]) + ".", [ev(d, first[k0][0], first[k0][1], "target")],
            action="Add the missing table/figure or correct the reference.", conf=0.45)

def check_duplicates(ctx):
    for d in ctx.docs:
        if d["kind"] != "pdf": continue
        seen = {}; dups = []
        for p in d["pages"]:
            for s in re.split(r"(?<=[\.;])\s+", flat(p.get("body", p["text"]))):
                if len(s) < 140: continue
                h = hashlib.md5(norm(s).encode()).hexdigest()
                if h in seen and seen[h][0] != p["n"]: dups.append((seen[h][0], p["n"], s))
                else: seen.setdefault(h, (p["n"], s))
        if len(dups) >= 2:
            add(ctx, "text.duplicate", "Consistency", "Advisory", f"{len(dups)} long passages repeated verbatim in different places",
                "Pages " + ", ".join(f"{a}↔{b}" for a, b, _ in dups[:6]) + ". Check for copy-paste duplication.", [ev(d, dups[0][0], dups[0][2][:200], "target"), ev(d, dups[0][1], dups[0][2][:200], "target")],
                action="Confirm the repetition is intentional.", conf=0.45)

def check_visual(ctx):
    for d in ctx.docs:
        hid = [p for p in d["pages"] if "hidden-text" in p["flags"]]
        for p in hid[:3]:
            add(ctx, "visual.hidden_text", "Document integrity", "Major", f"Hidden / invisible text on page {p.get('label') or p['n']}",
                f"Text that is not visible when the page is viewed (white or microscopic font, or covered by a picture): “{(p.get('hidden_text') or '')[:140]}”. May contain stale content from another document.",
                [ev(d, p["n"], (p.get("hidden_text") or "")[:200], "target")], requirement={"text": "Submitted content should be visible and intended", "source": "computer-vision / text-layer analysis", "status": "verified detection"},
                action="Remove or explain the hidden content; verify it does not conflict with visible values.", conf=0.7)
        ocr = [p for p in d["pages"] if "ocr" in p["flags"]]
        if ocr:
            add(ctx, "visual.ocr", "Document integrity", "Advisory", f"{len(ocr)} page(s) were scanned images (OCR used)", "Extracted values from these pages carry lower confidence: pages " + ", ".join(str(p['n']) for p in ocr[:12]) + ".",
                [ev(d, ocr[0]["n"], ocr[0]["text"][:160], "target", value=f"mean OCR confidence {ocr[0].get('ocr_conf')}")], action="Prefer text-searchable PDFs; verify OCR-derived numbers manually.", conf=0.9)
        img = [p for p in d["pages"] if "image-only" in p["flags"]]
        if img:
            add(ctx, "visual.unreadable", "Document integrity", "Major", f"{len(img)} page(s) contain only an image and could not be read", "Pages: " + ", ".join(str(p['n']) for p in img[:12]) + ".",
                [ev(d, img[0]["n"], "image-only page", "target")], action="Provide a searchable version of these pages.", conf=0.8)
        # caption without visual
        nov = []
        for i, p in enumerate(d["pages"]):
            for c in p.get("captions", []):
                if c["kind"] != "figure": continue
                neigh = d["pages"][max(0, i - 1):i + 2]
                if not any(q.get("visual", {}).get("figures") or q.get("visual", {}).get("images") for q in neigh): nov.append((p["n"], c))
        if len(nov) >= 1 and d["kind"] == "pdf":
            add(ctx, "visual.caption_no_figure", "Completeness", "Minor", f"{len(nov)} figure caption(s) with no figure detected on the page",
                "Figures: " + ", ".join(c['no'] for _, c in nov[:8]) + ".", [ev(d, nov[0][0], f"Figure {nov[0][1]['no']} {nov[0][1]['title']}", "target")], action="Check that the figure/drawing was included.", conf=0.45)
        sheets = [p for p in d["pages"] if p.get("drawing") is not None]
        if len(sheets) >= 3:
            revs = collections.Counter(p["drawing"].get("rev") for p in sheets if p["drawing"].get("rev"))
            if len(revs) > 1:
                add(ctx, "visual.mixed_rev", "Consistency", "Minor", f"Drawing sheets carry different revisions ({', '.join(f'{k}×{v}' for k, v in revs.items())})", "Title-block revision differs between sheets.",
                    [ev(d, sheets[0]["n"], str(sheets[0]["drawing"]), "target")], action="Confirm all sheets are of the same issue.", conf=0.6)

MONTH = re.compile(r"\b(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)[\s\-,]*(20\d\d)\b", re.I)
def check_dates(ctx):
    for d in ctx.docs:
        if d["kind"] != "pdf": continue
        found = collections.Counter(); first = {}
        for p in d["pages"][:6]:
            for m in MONTH.finditer(p["text"]):
                k = (m.group(1).upper(), m.group(2)); found[k] += 1; first.setdefault(k, (p["n"], flat(p["text"])[max(0, m.start() - 50):m.end() + 30]))
        if len(found) > 1:
            ks = list(found)
            add(ctx, "date.mixed", "Consistency", "Minor", "Different submission dates on front pages", ", ".join(f"{a} {b}" for a, b in ks[:4]),
                [ev(d, first[ks[0]][0], first[ks[0]][1], "target"), ev(d, first[ks[1]][0], first[ks[1]][1], "target")], action="Confirm the issue date.", conf=0.5)

def check_office(ctx):
    for d in ctx.docs:
        iss = d["meta"].get("issues") if d["kind"] == "xlsx" else None
        if not iss: continue
        vis = [e for e in iss["errors"] if not e["hidden"]]
        if vis:
            summ = [e for e in vis if re.search(r"recap|summary|abstract|abs", e["sheet"], re.I)]
            add(ctx, "xlsx.errors", "Arithmetic", "Critical" if summ else "Major", f"{len(vis)} formula error cell(s) in visible sheets ({', '.join(sorted({e['sheet'] for e in vis})[:4])})",
                f"Error values such as {vis[0]['err']} (e.g. sheet '{vis[0]['sheet']}' row {vis[0]['row']}). " + ("Summary/abstract sheets affected – totals may be unreliable." if summ else ""),
                [ev(d, next(p["n"] for p in d["pages"] if p["label"] == vis[0]["sheet"]), f"{vis[0]['err']} at {vis[0]['sheet']} row {vis[0]['row']}", "target", value=vis[0]["err"])], action="Repair the formulas and recheck dependent totals.", conf=0.9)
        if iss["hidden_sheets"]:
            add(ctx, "xlsx.hidden", "Document integrity", "Advisory", f"{len(iss['hidden_sheets'])} hidden sheet(s)", ", ".join(iss["hidden_sheets"][:14]), [ev(d, 1, ", ".join(iss["hidden_sheets"][:8]), "target")],
                action="Review hidden sheets – they may contain superseded data (e.g. old schedules).", conf=0.9)
        if iss["external_links"]:
            e = iss["external_links"][0]
            add(ctx, "xlsx.external", "Document integrity", "Major", f"{len(iss['external_links'])} formula(s) link to external workbooks", f"e.g. {e['sheet']}!{e['cell']}: {e['f']}",
                [ev(d, next(p["n"] for p in d["pages"] if p["label"] == e["sheet"]), f"{e['cell']}: {e['f']}", "target")], action="Embed or remove external links; they break when the file is moved.", conf=0.85)
        vh = [h for h in iss["hardcoded"] if not h["hidden"]]
        if len(vh) >= 3:
            e = vh[0]
            add(ctx, "xlsx.hardcoded", "Arithmetic", "Minor", f"{len(vh)} formula(s) embed hard-coded constants", f"e.g. {e['sheet']}!{e['cell']}: {e['f']}",
                [ev(d, next(p["n"] for p in d["pages"] if p["label"] == e["sheet"]), f"{e['cell']}: {e['f']}", "target")], action="Move constants to labelled input cells so that the basis is auditable.", conf=0.5)

CLASSES = [("box culvert", r"box\s*culvert|\bBC\b"), ("pipe culvert", r"pipe\s*culvert|hume|\bHPC\b|\bPC\b"), ("minor bridge", r"minor\s*bridge|\bMNB\b"), ("major bridge", r"major\s*bridge|\bMJB\b"),
           ("vup", r"\bVUP\b|vehicular\s*underpass"), ("lvup", r"\bLVUP\b|light\s*vehicular"), ("pup", r"\bPUP\b|pedestrian\s*underpass"), ("flyover", r"fly\s*over"), ("bus shelter", r"bus\s*(?:shelter|stop|bay)"), ("toll plaza", r"toll\s*plaza")]
def check_register(ctx):
    items = []
    for d in ctx.docs:
        for p in d["pages"]:
            for t in p.get("tables", []):
                for r in t["rows"]:
                    joined = " ".join(r)
                    m = CH.CH.search(joined)
                    if not m: continue
                    for cls, rx in CLASSES:
                        if re.search(rx, joined, re.I):
                            items.append({"doc": d, "page": p["n"], "ch": CH.parse_ch(m.group(0)), "cls": cls, "row": r}); break
    bydoc = collections.defaultdict(list)
    for it in items: bydoc[it["doc"]["id"]].append(it)
    if len(bydoc) < 2: return
    ids = list(bydoc)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            A, B = bydoc[ids[i]], bydoc[ids[j]]
            for cls, _ in CLASSES:
                a = [x for x in A if x["cls"] == cls]; b = [x for x in B if x["cls"] == cls]
                if len(a) < 4 or len(b) < 4: continue
                if len(a) != len(b):
                    add(ctx, "register.count", "Consistency", "Major", f"{cls.title()} count differs: {len(a)} in {a[0]['doc']['name'][:28]} vs {len(b)} in {b[0]['doc']['name'][:28]}",
                        f"Chainage-listed {cls} items: {len(a)} vs {len(b)}.", [ev(a[0]["doc"], a[0]["page"], " | ".join(a[0]["row"]), "target"), ev(b[0]["doc"], b[0]["page"], " | ".join(b[0]["row"]), "target")],
                        action="Reconcile the structure schedules.", conf=0.6)
                drift = []
                sb = sorted(x["ch"] for x in b)
                for x in a:
                    near = min(sb, key=lambda c: abs(c - x["ch"]))
                    if 0 < abs(near - x["ch"]) <= 20: drift.append((x, near))
                if drift:
                    x, near = drift[0]
                    add(ctx, "register.drift", "Consistency", "Minor", f"{len(drift)} {cls} chainage(s) differ slightly between documents (e.g. {CH.fmt(x['ch'])} vs {CH.fmt(near)})",
                        "Same structure appears at chainages that differ by a few metres.", [ev(x["doc"], x["page"], " | ".join(x["row"]), "target"),
                        ev(b[0]["doc"], next(y["page"] for y in B if y["ch"] == near), " | ".join(next(y["row"] for y in B if y["ch"] == near)), "target")], action="Align the chainage in both documents.", conf=0.55)

def _hdr_cols(rows, depth=4):
    """Column header text built from the first rows (multi-row headers)."""
    ncol = max(len(r) for r in rows); hs = []
    for j in range(ncol):
        hs.append(" ".join((rows[i][j] if j < len(rows[i]) else "") for i in range(min(depth, len(rows)))).strip().lower())
    return hs

def check_curves(ctx):
    """Geometry self-consistency of horizontal-curve tables: L = pi * R * delta / 180 (pure mathematics, no code clause needed)."""
    import math
    for d in ctx.docs:
        for p in d["pages"]:
            for t in p.get("tables", []):
                rows = t["rows"]
                if len(rows) < 4: continue
                hs = _hdr_cols(rows)
                def col(rx): return next((j for j, h in enumerate(hs) if re.search(rx, h)), None)
                jr, ja, jl = col(r"radius"), col(r"deflection|delta|\u0394|intersection angle|angle of"), col(r"length of curve|curve length|\blc\b|\bl\s*c\b")
                if jr is None or ja is None or jl is None or len({jr, ja, jl}) < 3: continue
                bad, n = [], 0
                for r in rows[3:]:
                    R, A, L = (_num(r[j]) if j < len(r) else None for j in (jr, ja, jl))
                    if not R or not A or not L or R <= 0 or not (0 < A < 180) or L <= 0: continue
                    n += 1; exp = math.pi * R * A / 180
                    if abs(exp - L) > max(2.0, 0.03 * exp): bad.append((R, A, L, exp, r))
                if bad:
                    R, A, L, exp, r = bad[0]
                    add(ctx, "geometry.curve_length", "Technical validation", "Major", f"{len(bad)} of {n} curves: length ≠ π·R·Δ/180 (p. {p.get('label') or p['n']})",
                        f"For R={R:g} m and Δ={A:g}°, curve length should be {exp:.1f} m; the table states {L:g} m. {len(bad)} row(s) deviate by more than 3 %.",
                        [ev(d, p["n"], " | ".join(r), "target", value=L, table=t.get("caption"))],
                        requirement={"text": "Arc length of a circular curve L = π R Δ / 180", "source": "geometry (deterministic recomputation)", "status": "verified calculation"},
                        action="Check the radius, deflection angle and length columns; correct the curve schedule and dependent alignment data.", conf=0.7)

def check_missing_info(ctx):
    """Missing information: blank cells in otherwise complete schedule columns, and open placeholders (TBD / TBC / to be finalised)."""
    TBD = re.compile(r"\b(TBD|TBC|to be (?:decided|finali[sz]ed|confirmed|furnished|provided)|yet to be (?:finali[sz]ed|decided)|XX+\b|\?\?+)", re.I)
    for d in ctx.docs:
        found = 0
        for p in d["pages"]:
            if "hidden-sheet" in p["flags"]: continue
            for t in p.get("tables", []):
                rows = [r for r in t["rows"] if r and CH.CH.search(" ".join(r))]
                if len(rows) < 8: continue
                ncol = max(len(r) for r in rows); gaps = []
                for j in range(ncol):
                    vals = [(r[j].strip() if j < len(r) else "") for r in rows]
                    fill = sum(1 for v in vals if v)
                    if fill / len(rows) >= 0.85 and fill < len(rows):
                        gaps += [(i, j) for i, v in enumerate(vals) if not v]
                if 0 < len(gaps) <= 12 and found < 6:
                    i, j = gaps[0]; found += 1
                    add(ctx, "missing.blank_cells", "Completeness", "Minor", f"{len(gaps)} blank cell(s) in a schedule where the column is otherwise complete (p. {p.get('label') or p['n']})",
                        f"Rows listing chainages have empty entries in columns that are filled in ≥85 % of rows (e.g. row {i + 1}: {' | '.join(rows[i])[:140]}).",
                        [ev(d, p["n"], " | ".join(rows[i]), "target", table=t.get("caption"))],
                        requirement={"text": "Schedules should be complete for every listed item", "source": "completeness check", "status": "verified comparison"}, action="Fill the missing entries or mark them 'Not applicable' with a reason.", conf=0.5)
        hits = [(p["n"], m.group(0), flat(p.get("body", p["text"]))[max(0, m.start() - 60):m.end() + 60]) for p in d["pages"] if "hidden-sheet" not in p["flags"] for m in [TBD.search(flat(p.get("body", p["text"])))] if m]
        if hits:
            pn, w, q = hits[0]
            add(ctx, "missing.open_items", "Completeness", "Minor", f"{len(hits)} page(s) contain open items ('{w}')",
                "Text such as TBD / TBC / 'to be finalised' indicates information still pending in the submission.", [ev(d, pn, q, "target")],
                requirement={"text": "A submitted DPR should not contain pending items", "source": "completeness check", "status": "verified comparison"}, action="Replace pending items with final information or list them as conditions.", conf=0.55)

ALL = [check_arithmetic, check_chainage, check_consistency, check_param_conflicts, check_contamination, check_placeholders, check_numwords, check_xrefs, check_duplicates, check_visual, check_dates, check_office, check_register, check_curves, check_missing_info]
