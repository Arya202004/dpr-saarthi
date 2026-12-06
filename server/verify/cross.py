"""Cross-validation of separately uploaded supporting documents against the analysed DPR."""
import re, glob, json, time, collections
from .. import config
from ..ingest import ingest_file
from ..intel.analyze import analyze_doc, analyze_cached, content_mix
from ..intel.params import LEXMAP
from ..intel import chainage as CH
from ..intel.textutil import flat
from .common import Ctx, ev, add, numclose
from . import checks_integrity as I, checks_estimate as E
from .evidence import enrich, verify_quotes, attach_reason

CATEGORIES = [
    ("reports", "Supporting reports", "Traffic, pavement, survey, hydrology, geotechnical, environmental reports (PDF/DOCX)", r"pavement design report|traffic (?:survey )?report|hydrolog\w+ report|geotechnical|soil investigation|environmental|social impact|feasibility"),
    ("schedules", "Technical schedules", "Widening, structures, junctions, curves, land, utility, tree schedules (XLSX/PDF)", r"\bschedules?\b"),
    ("drawings", "Drawings & GADs", "Plan & profile, typical cross-sections, road furniture, structure drawings, General Arrangement Drawings (PDF / DXF)", r"\bdrawings?\b|plan\s*(?:&|and)\s*profile|cross[\s\-]*sections?"),
    ("boq", "BOQ & cost estimates", "Bill of quantities, rate analysis, cost estimate (XLSX/PDF)", r"bill of quantit|\bBOQ\b|rate analysis|cost estimate"),
    ("alignment", "Alignment & curve data", "Alignment KML/KMZ, curve reports, coordinates (KML/KMZ/XLSX/CSV/PDF)", r"alignment data|curve (?:report|data)|horizontal alignment|vertical alignment"),
    ("other", "Other / presentations", "Presentations, minutes, correspondence (PPTX/PDF/DOCX)", None),
]
CAT = {c[0]: c for c in CATEGORIES}
CROSS_KEYS = ["project_length", "project_cost", "civil_cost", "cost_per_km", "lanes", "design_speed", "row_width", "design_life", "carriageway_width", "median_width", "paved_shoulder",
              "construction_period", "land_area", "trees", "toll_plaza_nos", "subgrade_cbr", "growth_rate", "eirr", "firr", "service_road_width"]
SOFT_KEYS = {"carriageway_width", "service_road_width", "subgrade_cbr", "growth_rate", "cost_per_km", "median_width", "paved_shoulder", "row_width", "design_life"}
# Which parameters a category can legitimately corroborate. Drawing sheets and cost sheets are not prose, so a keyword hit there is usually a table value, not the parameter.
CAT_KEYS = {"boq": {"project_cost", "civil_cost", "project_length", "cost_per_km"}, "drawings": set(), "alignment": {"project_length"}}
CRIT_KEYS = {"project_cost", "civil_cost", "project_length", "lanes"}

NHRE = re.compile(r"(?<![A-Za-z])N\.?\s?H\.?[\s\-]*(\d{1,3}\s?[A-Z]?)(?![A-Za-z0-9])")
SCOPERE = re.compile(r"district|lies within|portion|of which|package|state|section", re.I)
def _identity(doc):
    c = collections.Counter()
    for pg in doc["pages"][:6]:
        for m in NHRE.findall(pg.get("text", "") or ""): c[m.replace(" ", "").upper()] += 1
    return c.most_common(1)[0][0] if c else None

def cross_identity(ctx, dpr, supports):
    """One finding per supporting document that names a different NH than the DPR; returns the supports that may be compared."""
    ids = [(d, _identity(d)) for d in dpr]; ids = [(d, i) for d, i in ids if i]
    if not ids: return supports
    dd, di = ids[0]; ok = []
    for s, cat in supports:
        si = _identity(s)
        if si and si != di:
            pg = next((n for n, p in enumerate(s["pages"][:6], 1) if re.search(r"N\.?\s?H\.?[\s\-]*" + re.escape(si), p.get("text", "") or "", re.I)), 1)
            add(ctx, "cross.project_identity", "Cross-document", "Critical", f"Different project: DPR is NH-{di}, “{s['name']}” is NH-{si}",
                f"The first pages of the DPR refer to NH-{di} while this {CAT[cat][1].lower()} document refers to NH-{si}. Cross-document value comparisons with it were suppressed.",
                [ev(dd, 1, "", "dpr"), ev(s, pg, "", "support")], requirement={"text": "Documents submitted together must pertain to the same project", "source": "cross-document comparison", "status": "verified comparison"},
                action="Confirm the correct documents were uploaded; replace the wrong DPR or supporting file.", conf=0.8, tags=[cat])
        else: ok.append((s, cat))
    return ok

def _top(facts):
    c = collections.Counter(round(f["value"], 3) for f in facts)
    v = c.most_common(1)[0][0]; return v, next(f for f in facts if round(f["value"], 3) == v)

def cross_facts(ctx, dpr, supports, matrix):
    df = collections.defaultdict(list)
    for d in dpr:
        for f in ctx.intel[d["id"]]["facts"]:
            if f["key"] in CROSS_KEYS and not f["key"].startswith("kv:"): df[f["key"]].append((d, f))
    for key in CROSS_KEYS:
        if not df.get(key): continue
        dv, dfact = _top([f for _, f in df[key]]); dd = next(d for d, f in df[key] if f is dfact)
        dvals = {round(f["value"], 3) for _, f in df[key]}
        row = {"key": key, "label": LEXMAP[key][0], "unit": LEXMAP[key][2] if len(LEXMAP[key]) > 2 else "", "dpr": {"value": dv, "page": dfact["page"], "plabel": dfact.get("plabel"), "doc": dd["name"]}, "support": {}}
        for s, cat in supports:
            if key not in CAT_KEYS.get(cat, CROSS_KEYS): continue
            sf = [f for f in ctx.intel[s["id"]]["facts"] if f["key"] == key]
            if not sf: continue
            sv, sfact = _top(sf)
            ok = any(numclose(sv, x, 0.01) or numclose(sv * 100, x, 0.01) or numclose(sv, x * 100, 0.01) for x in dvals) or any(numclose(f["value"], dv, 0.01) for f in sf)
            row["support"][s["id"]] = {"value": sv, "page": sfact["page"], "plabel": sfact.get("plabel"), "match": ok, "doc": s["name"], "category": cat}
            if not ok:
                scope_amb = key in ("project_length", "project_cost", "civil_cost") and bool(SCOPERE.search(sfact.get("quote") or ""))
                add(ctx, "cross.fact." + key, "Cross-document", "Advisory" if scope_amb else ("Critical" if key in CRIT_KEYS else ("Advisory" if key in SOFT_KEYS else "Major")), f"{LEXMAP[key][0]}: DPR states {dv:g}, {CAT[cat][1].lower()} state {sv:g}",
                    f"The DPR (p. {dfact.get('plabel') or dfact['page']}) gives {LEXMAP[key][0]} = {dv:g}; “{s['name']}” (p. {sfact.get('plabel') or sfact['page']}) gives {sv:g}.",
                    [ev(dd, dfact["page"], dfact["quote"], "dpr", value=dv), ev(s, sfact["page"], sfact["quote"], "support", value=sv)],
                    requirement={"text": "A project parameter stated in the DPR must agree with the supporting document it is derived from", "source": "cross-document comparison", "status": "verified comparison"},
                    action="Identify which document is current; correct the other and re-issue both with a consistent value.", conf=0.4 if (key in SOFT_KEYS or scope_amb) else 0.65, tags=[cat])
        if row["support"]: matrix.append(row)

def cross_extent(ctx, dpr, supports):
    ext = collections.Counter()
    ref = None
    for d in dpr:
        for a, b, pg, lab, q in CH.project_extent(d["pages"]):
            ext[(a, b)] += 1; ref = ref or (d, pg, q)
    if not ext: return
    (a, b), _ = ext.most_common(1)[0]
    dref = next(((d, pg, q) for d in dpr for a2, b2, pg, lab, q in CH.project_extent(d["pages"]) if (a2, b2) == (a, b)))
    lo, hi = a * 1000 - 5, b * 1000 + 5
    for s, cat in supports:
        found = CH.project_extent(s["pages"])
        diff = [x for x in found if abs(x[0] - a) > 0.01 or abs(x[1] - b) > 0.01]
        if found and len(diff) == len(found) and not any(abs(x[0] - a) < .01 and abs(x[1] - b) < .01 for x in found) and cat in ("reports", "boq", "other"):
            x = diff[0]
            add(ctx, "cross.extent", "Cross-document", "Advisory" if (x[0] >= a - 0.01 and x[1] <= b + 0.01) else "Major", f"Project extent differs: DPR km {a:g}–{b:g}, {s['name'][:40]} km {x[0]:g}–{x[1]:g}",
                f"“{s['name']}” declares a different project extent from the DPR.", [ev(dref[0], dref[1], dref[2], "dpr", value=f"{a:g}–{b:g}"), ev(s, x[2], x[4], "support", value=f"{x[0]:g}–{x[1]:g}")],
                requirement={"text": "Supporting documents must cover the same project extent as the DPR", "source": "cross-document comparison", "status": "verified comparison"}, action="Align the extent / confirm which package the document relates to.", conf=0.7, tags=[cat])
        outs = []
        for p in s["pages"]:
            if "hidden-sheet" in p["flags"]: continue
            for v, raw in CH.all_chainages(p.get("text", "")):
                if 0 < v < 999000 and (v < lo or v > hi): outs.append((p["n"], v, raw))
        if len(outs) >= 3:
            pn, v, raw = outs[0]
            add(ctx, "cross.chainage_outside", "Cross-document", "Major", f"{len(outs)} chainage(s) in {s['name'][:36]} lie outside the DPR extent (e.g. {raw})",
                f"The DPR extent is km {a:g}–{b:g}; “{s['name']}” contains chainages such as {raw} outside it. May indicate a different project's data.",
                [ev(dref[0], dref[1], dref[2], "dpr", value=f"{a:g}–{b:g}"), ev(s, pn, raw, "support", value=raw)],
                requirement={"text": "All chainages in supporting documents must lie within the declared project extent", "source": "cross-document comparison", "status": "verified comparison"},
                action="Check whether the document belongs to this package; correct stray chainages.", conf=0.7, tags=[cat])

def _total_vals(doc):
    out = []
    for p in doc["pages"]:
        if "hidden-sheet" in p["flags"]: continue
        for t in p.get("tables", []):
            for r in t["rows"]:
                if r and re.match(r"^\s*(grand\s+total|total)\b", next((c for c in r if c), ""), re.I):
                    for c in r[1:]:
                        try: out.append((float(str(c).replace(",", "")), p["n"], " | ".join(r)))
                        except Exception: pass
    return out

def cross_cost(ctx, dpr, supports):
    civil = [f for d in dpr for f in ctx.intel[d["id"]]["facts"] if f["key"] in ("civil_cost", "project_cost")]
    if not civil: return
    f0 = max(civil, key=lambda f: f["value"]); dd = next(d for d in dpr)
    cr = f0["value"]
    for s, cat in supports:
        if cat != "boq": continue
        tv = _total_vals(s)
        if not tv: continue
        scales = (1.0, 100.0, 1e7 / 1e7 * 1e7 / 1e0 if False else 1e7, 1e5, 1e3 * 1.0)
        match = any(numclose(v / sc, cr, 0.02) for v, _, _ in tv for sc in (1.0, 100.0, 1e5 / 1e5 * 1e7, 1e5 * 100, 1e5))
        if not match:
            v, pn, q = max(tv, key=lambda x: x[0])
            add(ctx, "cross.boq_total", "Cross-document", "Advisory", f"BOQ total could not be reconciled with the DPR cost ({cr:g} crore)",
                f"The largest total in “{s['name']}” is {v:,.2f}; no total matches the DPR cost of {cr:g} crore in crore / lakh / rupee units (±2%). Components (GST, contingencies, escalation) may explain it.",
                [ev(dd, f0["page"], f0["quote"], "dpr", value=cr), ev(s, pn, q, "support", value=v)],
                requirement={"text": "BOQ / cost estimate totals must reconcile with the cost reported in the DPR", "source": "cross-document comparison", "status": "verified comparison"},
                action="Provide a reconciliation between the BOQ total and the DPR project / civil cost.", conf=0.5, tags=["boq"])

def cross_coverage(ctx, dpr, supports):
    have = {c for _, c in supports}
    for key, label, hint, rx in CATEGORIES:
        if key in have or not rx: continue
        for d in dpr:
            for p in d["pages"]:
                m = re.search(rx, p.get("body", p["text"]), re.I)
                if m:
                    t = flat(p.get("body", p["text"])); q = t[max(0, m.start() - 70):m.end() + 90]
                    add(ctx, "cross.missing." + key, "Cross-document", "Advisory", f"{label} are referred to in the DPR but none were supplied",
                        f"The DPR mentions “{m.group(0)}” (p. {p.get('label') or p['n']}); no {label.lower()} were uploaded, so related values could not be cross-validated.", [ev(d, p["n"], q, "dpr")],
                        requirement={"text": "Documents cited in the DPR should be available for review", "source": "cross-document coverage", "status": "verified comparison"}, action=f"Upload the {label.lower()} to complete cross-validation.", conf=0.5, tags=[key])
                    break
            else: continue
            break

DIMKW = re.compile(r"\b(span|width|length|height|size|dia|diameter|clear|skew|no\.? of (?:spans|cells|barrels)|vent|depth|thickness)", re.I)
def _items(doc):
    """Structure items with chainage and header-mapped numeric dimensions."""
    out = []
    for p in doc["pages"]:
        if "hidden-sheet" in p["flags"]: continue
        for t in p.get("tables", []):
            rows = t["rows"]
            if len(rows) < 4: continue
            hs = I._hdr_cols(rows, 3)
            dcols = {j: re.sub(r"[^a-z0-9]+", " ", h).strip() for j, h in enumerate(hs) if DIMKW.search(h) and "chainage" not in h}
            if not dcols: continue
            for r in rows[2:]:
                joined = " ".join(r); m = CH.CH.search(joined)
                if not m: continue
                cls = next((c for c, rx in I.CLASSES if re.search(rx, joined + " " + (t.get("caption") or ""), re.I)), None)
                if not cls: continue
                dims = {}
                for j, h in dcols.items():
                    v = I._num(r[j]) if j < len(r) else None
                    if v is not None and v > 0: dims[h] = v
                if dims: out.append({"cls": cls, "ch": CH.parse_ch(m.group(0)), "page": p["n"], "row": r, "dims": dims, "table": t.get("caption")})
    return out

def cross_dimensions(ctx, dpr, supports):
    docs = [(d, "dpr") for d in dpr] + [(s, c) for s, c in supports]
    items = {d["id"]: _items(d) for d, _ in docs}
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            (A, ca), (B, cb) = docs[i], docs[j]
            ia, ib = items[A["id"]], items[B["id"]]
            if not ia or not ib: continue
            diffs = []
            for x in ia:
                cands = [y for y in ib if y["cls"] == x["cls"] and abs(y["ch"] - x["ch"]) <= 20]
                if not cands: continue
                y = min(cands, key=lambda y: abs(y["ch"] - x["ch"]))
                for h, v in x["dims"].items():
                    if h in y["dims"] and not numclose(v, y["dims"][h], 0.02, 0.05): diffs.append((x, y, h, v, y["dims"][h]))
            if diffs:
                x, y, h, v, w = diffs[0]; n_items = len({(d[0]["ch"], d[0]["cls"]) for d in diffs})
                add(ctx, "cross.dimensions", "Cross-document", "Major", f"{n_items} structure(s) with differing dimensions: {A['name'][:26]} vs {B['name'][:26]} (e.g. {x['cls']} at {CH.fmt(x['ch'])}: {h} {v:g} vs {w:g})",
                    f"Structures matched by type and chainage (±20 m) carry different values for the same dimension column; {len(diffs)} differing value(s) in total.",
                    [ev(A, x["page"], " | ".join(x["row"]), "dpr" if ca == "dpr" else "support", value=v, table=x["table"]), ev(B, y["page"], " | ".join(y["row"]), "dpr" if cb == "dpr" else "support", value=w, table=y["table"])],
                    requirement={"text": "Dimensions of the same structure must agree between schedules, DPR chapters and drawings", "source": "cross-document comparison", "status": "verified comparison"},
                    action="Confirm the adopted dimensions for these structures and correct the inconsistent document; re-check quantities.", conf=0.6, tags=["dimensions"])

def cross_geo(ctx, dpr, supports):
    """Alignment data (KML/KMZ) vs DPR: marker extent, path length vs chainage span, length vs DPR project length."""
    dlen = [f for d in dpr for f in ctx.intel[d["id"]]["facts"] if f["key"] == "project_length"]
    for s, cat in supports:
        m = s.get("meta") or {}
        if s["kind"] != "geo" or "path_m" not in m: continue
        path, cov = m["path_m"], m["covered_chainage_m"]
        if cov > 1000 and abs(path - cov) / cov > 0.02:
            add(ctx, "geo.path_vs_chainage", "Technical validation", "Major", f"{s['name'][:36]}: surveyed path {path / 1000:.2f} km vs chainage {cov / 1000:.2f} km (Δ {abs(path - cov) / cov * 100:.1f} %)",
                "The distance along consecutive chainage markers (great-circle) differs from the chainage difference by more than 2 %: markers may be mis-labelled, mis-ordered or from different alignments.",
                [ev(s, 1, ctx and s["pages"][0]["text"][:200], "support", value=f"{path / 1000:.3f} km")],
                requirement={"text": "Distance between chainage markers should equal the chainage difference", "source": "geometry (deterministic recomputation)", "status": "verified calculation"}, action="Check the alignment file against the approved alignment; correct marker labels.", conf=0.6, tags=[cat])
        if dlen:
            df = max(dlen, key=lambda f: f["value"]); span = (m["end_m"] - m["start_m"]) / 1000
            if not numclose(span, df["value"], 0.03) and not re.search(r"less than|more than|greater than|exceed|up\s?to|below|above|threshold", df["quote"] or "", re.I):
                dd = next(d for d in dpr)
                add(ctx, "geo.length_vs_dpr", "Cross-document", "Major", f"Alignment file spans {span:.2f} km but the DPR states a project length of {df['value']:g} km",
                    f"Chainage markers in “{s['name']}” run from km {m['start_m'] / 1000:.3f} to {m['end_m'] / 1000:.3f}.", [ev(dd, df["page"], df["quote"], "dpr", value=df["value"]), ev(s, 1, s["pages"][0]["text"][:200], "support", value=f"{span:.3f} km")],
                    requirement={"text": "Alignment data must cover the project length stated in the DPR", "source": "cross-document comparison", "status": "verified comparison"}, action="Confirm the alignment package and project length.", conf=0.65, tags=[cat])

def _structs(doc):
    out, seen = [], set()
    for p in doc["pages"]:
        if "hidden-sheet" in p["flags"]: continue
        for t in p.get("tables", []):
            for r in t["rows"]:
                row = [str(x or "") for x in r]; j = " ".join(row); m = CH.CH.search(j)
                if not m: continue
                cls = next((c for c, rx in I.CLASSES if re.search(rx, j + " " + (t.get("caption") or ""), re.I)), None)
                if not cls: continue
                ch = CH.parse_ch(m.group(0)); k = (cls, round(ch))
                if k in seen: continue
                seen.add(k); out.append({"cls": cls, "ch": ch, "page": p["n"], "row": row, "table": t.get("caption")})
    return out

def _reg_counts(doc):
    n = collections.Counter()
    for p in doc["pages"]:
        for t in p.get("tables", []):
            for r in t["rows"]:
                j = " ".join(str(x or "") for x in r)
                if CH.CH.search(j):
                    for cls, rx in I.CLASSES:
                        if re.search(rx, j, re.I): n[cls] += 1; break
    return n

def cross_schedule(ctx, dpr, supports, info):
    """The technical schedules are the anchor: every other document is checked against the structures they list."""
    sch = [s for s, c in supports if c == "schedules"]
    info["anchor"] = [s["name"] for s in sch]; info["classes"] = []; info["docs"] = []
    if not sch: return
    S = collections.defaultdict(list)
    for s in sch:
        for x in _structs(s): S[x["cls"]].append(dict(x, doc=s))
    others = [(d, "dpr") for d in dpr] + [(s, c) for s, c in supports if c != "schedules"]
    counts = {}
    for d, c in others:
        it = _structs(d); counts[d["id"]] = _reg_counts(d)
        info["docs"].append({"name": d["name"], "category": c, "structures": len(it)})
        miss, extra = [], []
        for cls, sitems in S.items():
            ditems = [x for x in it if x["cls"] == cls]
            if len(ditems) < 3: continue
            miss += [(cls, x, ditems[0]) for x in sitems if not any(abs(y["ch"] - x["ch"]) <= 20 for y in ditems)]
            extra += [(cls, y, sitems[0]) for y in ditems if not any(abs(y["ch"] - x["ch"]) <= 20 for x in sitems)]
        role = "dpr" if c == "dpr" else "support"
        if miss:
            cls, x, y0 = miss[0]; by = collections.Counter(m[0] for m in miss)
            add(ctx, "schedule.missing", "Cross-document", "Major", f"{len(miss)} structure(s) in the Technical Schedule are not found in {d['name'][:40]}",
                "Listed in the schedule but absent (by type and chainage ±20 m) from a register of the same type in this document: " + ", ".join(f"{k} ×{v}" for k, v in by.most_common(4)) + f". First: {cls} at {CH.fmt(x['ch'])}.",
                [ev(x["doc"], x["page"], " | ".join(x["row"]), "support", value=CH.fmt(x["ch"]), table=x["table"]), ev(d, y0["page"], " | ".join(y0["row"]), role, value="not listed", table=y0["table"])],
                requirement={"text": "Every structure in the technical schedule must be carried into the DPR, drawings and BOQ", "source": "schedule-anchored cross-validation", "status": "verified comparison"},
                action="Confirm whether the structure was dropped or re-chainaged; update the document or the schedule.", conf=0.55, tags=["schedule-anchor"])
        if extra:
            cls, y, x0 = extra[0]; by = collections.Counter(m[0] for m in extra)
            add(ctx, "schedule.extra", "Cross-document", "Major", f"{len(extra)} structure(s) in {d['name'][:40]} are not in the Technical Schedule",
                "Present in this document but not in the schedule: " + ", ".join(f"{k} ×{v}" for k, v in by.most_common(4)) + f". First: {cls} at {CH.fmt(y['ch'])}.",
                [ev(d, y["page"], " | ".join(y["row"]), role, value=CH.fmt(y["ch"]), table=y["table"]), ev(x0["doc"], x0["page"], " | ".join(x0["row"]), "support", value="not listed", table=x0["table"])],
                requirement={"text": "Structures in the DPR, drawings and BOQ must be covered by the technical schedule", "source": "schedule-anchored cross-validation", "status": "verified comparison"},
                action="Add the structure to the schedule or remove it from the other document.", conf=0.55, tags=["schedule-anchor"])
    sc = collections.Counter()
    for s in sch: sc.update(_reg_counts(s))
    for cls in sorted(sc):
        info["classes"].append({"cls": cls, "schedule": sc[cls], "docs": {d["name"]: counts[d["id"]].get(cls, 0) for d, _ in others if counts.get(d["id"], {}).get(cls, 0)}})

RANGE = re.compile(r"(\d{1,3}\s*\+\s*\d{3}(?:\.\d+)?)\s*(?:to|-|–|—)\s*(\d{1,3}\s*\+\s*\d{3}(?:\.\d+)?)", re.I)

def _text_structs(doc):
    """Structures named together with a chainage on a drawing line (annotation text, not tables)."""
    out, seen = [], set()
    for p in doc["pages"]:
        for l in p.get("lines", []):
            t = l["t"]; m = CH.CH.search(t)
            if not m: continue
            cls = next((c for c, rx in I.CLASSES if re.search(rx, t, re.I)), None)
            if not cls: continue
            ch = CH.parse_ch(m.group(0)); k = (cls, round(ch))
            if k in seen: continue
            seen.add(k); out.append({"cls": cls, "ch": ch, "page": p["n"], "row": [t], "table": None})
    return out

def cross_drawings(ctx, dpr, supports):
    """Drawing sheets vs the technical schedules: chainage coverage of the sheet set, structures shown on drawings but absent from the schedule, and scheduled structures a drawing's range should show."""
    dr = [s for s, c in supports if c == "drawings"]
    if not dr: return
    sch = [s for s, c in supports if c == "schedules"]
    S = collections.defaultdict(list)
    for sd in sch:
        for x in _structs(sd): S[x["cls"]].append(dict(x, doc=sd))
    for d in dr:
        rng = []
        for p in d["pages"]:
            for m in RANGE.finditer(re.sub(r"\s+", " ", p.get("text", ""))):
                a, b = CH.parse_ch(m.group(1)), CH.parse_ch(m.group(2))
                if a is not None and b is not None and 0 < b - a <= 20000: rng.append((a, b, p["n"], m.group(0)))
        rng.sort()
        gaps = [(rng[i][1], rng[i + 1][0], rng[i], rng[i + 1]) for i in range(len(rng) - 1) if rng[i + 1][0] - max(r[1] for r in rng[:i + 1]) > 50]
        if len(rng) >= 2 and gaps:
            g = gaps[0]
            add(ctx, "drawing.sheet_gap", "Completeness", "Major", f"{len(gaps)} chainage gap(s) between drawing sheets in {d['name'][:36]}",
                f"No sheet covers {CH.fmt(g[0])} to {CH.fmt(g[1])} ({g[1] - g[0]:.0f} m)" + (f" and {len(gaps) - 1} further gap(s)" if len(gaps) > 1 else "") + "; sheets are matched by the chainage range printed on each.",
                [ev(d, g[2][2], g[2][3], "support", value=CH.fmt(g[2][1])), ev(d, g[3][2], g[3][3], "support", value=CH.fmt(g[3][0]))],
                requirement={"text": "The drawing set should cover the full project chainage without gaps", "source": "drawing sheet index (deterministic)", "status": "verified comparison"}, action="Check for missing sheets in the drawing set.", conf=0.6)
        ds = _text_structs(d)
        if not sch or not ds: continue
        extra = [x for x in ds if S.get(x["cls"]) and not any(abs(y["ch"] - x["ch"]) <= 20 for y in S[x["cls"]])]
        if extra:
            x = extra[0]; y0 = S[x["cls"]][0]
            add(ctx, "drawing.not_in_schedule", "Cross-document", "Major", f"{len(extra)} structure(s) shown on drawings in {d['name'][:36]} are not in the Technical Schedule",
                "Drawn but not scheduled (type and chainage ±20 m): " + ", ".join(f"{e['cls']} at {CH.fmt(e['ch'])}" for e in extra[:5]) + ".",
                [ev(d, x["page"], x["row"][0], "support", value=CH.fmt(x["ch"])), ev(y0["doc"], y0["page"], " | ".join(y0["row"]), "support", value="nearest scheduled " + CH.fmt(y0["ch"]), table=y0["table"])],
                requirement={"text": "Structures on drawings must be covered by the technical schedule", "source": "drawing-to-schedule cross-validation", "status": "verified comparison"},
                action="Add the structure to the schedule (and BOQ) or correct the drawing.", conf=0.6, tags=["schedule-anchor"])
        if rng:
            inside = [(cls, y) for cls, ys in S.items() for y in ys if any(a - 20 <= y["ch"] <= b + 20 for a, b, _, _ in rng) and not any(x["cls"] == cls and abs(x["ch"] - y["ch"]) <= 20 for x in ds)]
            if inside and ds:
                cls, y = inside[0]
                add(ctx, "drawing.schedule_not_drawn", "Completeness", "Minor", f"{len(inside)} scheduled structure(s) within the sheet ranges are not annotated on {d['name'][:36]}",
                    "Scheduled structures that fall inside the chainage ranges of these sheets but are not labelled with type and chainage: " + ", ".join(f"{c} at {CH.fmt(v['ch'])}" for c, v in inside[:5]) + ".",
                    [ev(y["doc"], y["page"], " | ".join(y["row"]), "support", value=CH.fmt(y["ch"]), table=y["table"]), ev(d, rng[0][2], rng[0][3], "support", value="sheet range")],
                    requirement={"text": "Structures within a drawing's range should be shown on it", "source": "drawing-to-schedule cross-validation", "status": "for officer review"}, action="Confirm the structure is drawn and labelled on the relevant sheet.", conf=0.4)

SUPPORT_CHECKS = [I.check_arithmetic, I.check_chainage, I.check_contamination, I.check_placeholders, I.check_numwords, I.check_duplicates, I.check_visual, I.check_dates, I.check_office, I.check_curves, I.check_missing_info] + E.ALL

DRAWING_CHECKS = [I.check_chainage, I.check_visual, I.check_dates, I.check_curves]   # CAD text is fragmentary: skip prose-oriented checks

def _src_path(docid): return glob.glob(str(config.STORE / "uploads" / docid / "*"))[0]

def cross_validate(run, profile, progress=None):
    def P(s, p, m=""):
        if progress: progress(s, p, m)
    from .engine import SEV_ORDER
    dpr_meta = [d for d in run["docs"] if d.get("category", "dpr") == "dpr"]
    P("ingest", 0.05, "Loading the analysed DPR")
    dpr = [ingest_file(_src_path(d["id"]), d["name"]) for d in dpr_meta]
    supports = []
    for i, s in enumerate(run.get("support", [])):
        P("ingest", 0.1 + 0.35 * i / max(1, len(run["support"])), f"Reading {s['name']}")
        sd = ingest_file(s["path"], s["name"]); supports.append((sd, s["category"]))
        if (run.get("drawing_ai") or {}).get(sd["id"]):
            from ..cv.engines import inject_ai; inject_ai(sd, run["drawing_ai"][sd["id"]])
    intel = {d["id"]: analyze_cached(d) for d in dpr + [s for s, _ in supports]}
    cat_of = {d["id"]: "dpr" for d in dpr}; cat_of.update({s["id"]: c for s, c in supports})
    P("cross", 0.55, "Cross-validating parameters, extents and registers")
    ctx = Ctx(profile, dpr + [s for s, _ in supports], intel)
    matrix = []; sched_info = {}
    try: supports = cross_identity(ctx, dpr, supports)
    except Exception as e: print("identity check failed", e)
    for fn in (lambda c: cross_facts(c, dpr, supports, matrix), lambda c: cross_extent(c, dpr, supports), lambda c: cross_cost(c, dpr, supports), lambda c: cross_coverage(c, dpr, supports), lambda c: cross_drawings(c, dpr, supports), lambda c: cross_dimensions(c, dpr, supports), lambda c: cross_geo(c, dpr, supports), lambda c: cross_schedule(c, dpr, supports, sched_info), I.check_register):
        try: fn(ctx)
        except Exception as e: print("cross check failed", e)
    for f in ctx.findings:
        if f["check"].startswith("register."): f["category"] = "Cross-document"; f["tags"] = ["register"]
    ctx.findings += [dict(f, scope="cross") for f in []]
    for f in ctx.findings: f["scope"] = "cross"
    P("supporting", 0.75, "Checking each supporting document on its own")
    for s, cat in supports:
        c2 = Ctx(profile, [s], {s["id"]: intel[s["id"]]})
        for fn in (DRAWING_CHECKS if cat == "drawings" else SUPPORT_CHECKS):
            try: fn(c2)
            except Exception as e: print("support check failed", fn.__name__, e)
        for f in c2.findings:
            f["scope"] = "supporting"; f["tags"] = (f.get("tags") or []) + [cat]
            for e in f["evidence"]: e["role"] = "support"
        ctx.findings += c2.findings
    for f in ctx.findings:
        if any((e.get("quote") or "").startswith("[AI-read]") for e in f["evidence"]):
            f["severity"] = "Advisory" if f["severity"] in ("Critical", "Major", "Minor") else f["severity"]; f["tags"] = (f.get("tags") or []) + ["ai-read-unverified"]
            f["description"] += " (Based on an AI vision read of the sheet – not independently verified; confirm on the drawing.)"; f["confidence"] = min(f.get("confidence", .5), .4)
    P("finalise", 0.9, "Linking evidence")
    enrich(ctx.findings, ctx.docs, intel, cat_of); verify_quotes(ctx.findings, ctx.docs); attach_reason(ctx.findings)
    for f in ctx.findings:
        for e in f["evidence"]:
            if e.get("docid") in {d["id"] for d in dpr} and e["role"] != "dpr" and f["scope"] == "cross": e["role"] = "dpr"
    # merge into run
    keep = [f for f in run["findings"] if f.get("scope") not in ("cross", "supporting")]
    new = sorted(ctx.findings, key=lambda f: (SEV_ORDER.get(f["severity"], 9), -f["confidence"]))
    seen, out = set(), []
    for f in new:
        k = (f["check"], f["title"], f["evidence"][0]["page"] if f["evidence"] else 0)
        if k in seen: continue
        seen.add(k); out.append(f)
    prev = {(f["check"], f["title"]): f for f in run["findings"] if f.get("scope") in ("cross", "supporting") and f.get("decision")}
    for i, f in enumerate(out, 1):
        f["id"] = f"XV-{i:03d}"; o = prev.get((f["check"], f["title"]))
        if o:
            for k in ("decision", "note", "status", "decided_by", "decided_name"):
                if k in o: f[k] = o[k]
    run["findings"] = keep + out
    run["docs"] = dpr_meta + [{"id": s["id"], "name": s["name"], "kind": s["kind"], "npages": s["npages"], "mix": content_mix(s), "category": c} for s, c in supports]
    heat = {k: v for k, v in run["heat"].items() if k in {d["id"] for d in dpr_meta}}
    for s, _ in supports: heat[s["id"]] = {}
    for f in out:
        for e in f["evidence"]:
            if e["docid"] in heat and e.get("page") and e["role"] in ("support", "dpr") and e["docid"] not in {d["id"] for d in dpr_meta}:
                h = heat[e["docid"]].setdefault(e["page"], {"n": 0, "worst": 9}); h["n"] += 1; h["worst"] = min(h["worst"], SEV_ORDER.get(f["severity"], 9))
    run["heat"] = heat
    fs = run["findings"]
    run["stats"]["total"] = len(fs); run["stats"]["by_severity"] = dict(collections.Counter(f["severity"] for f in fs)); run["stats"]["by_category"] = dict(collections.Counter(f["category"] for f in fs))
    sid = {s["id"] for s, c_ in supports if c_ == "schedules"}
    for f in out:
        if any(e.get("docid") in sid for e in f["evidence"]) and "schedule-anchor" not in (f.get("tags") or []): f["tags"] = (f.get("tags") or []) + ["schedule-anchor"]
    sched_info["observations"] = sum(1 for f in out if any(e.get("docid") in sid for e in f["evidence"])); sched_info["completeness"] = sum(1 for f in out if f["category"] == "Completeness")
    run["cross"] = {"schedule": sched_info, "matrix": matrix, "updated": time.strftime("%Y-%m-%d %H:%M"), "n_cross": sum(f["scope"] == "cross" for f in out), "n_supporting": sum(f["scope"] == "supporting" for f in out),
                    "categories": [{"id": k, "label": l, "hint": h, "files": [s["name"] for s, c in supports if c == k]} for k, l, h, _ in CATEGORIES]}
    config.write_atomic(config.STORE / "runs" / f"{run['id']}.json", json.dumps(run, default=float))
    P("done", 1.0, "Cross-validation complete")
    return run
