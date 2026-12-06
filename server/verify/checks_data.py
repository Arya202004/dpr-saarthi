"""Checks that compare the target against benchmark *content* (parameters, standards tables, rules, codes, formulae)."""
import re, collections
from ..intel.textutil import sim, norm
from ..intel.params import LEXMAP
from ..intel.codes import IRC
from .common import add, ev, numclose

def _tfacts(ctx):
    out = []
    for d in ctx.docs:
        for f in ctx.intel[d["id"]]["facts"]:
            out.append((d, f))
    return out

SOFT = {"concrete_grade", "steel_grade", "lanes", "carriageway_width", "service_road_width", "median_width", "paved_shoulder", "earthen_shoulder", "subgrade_cbr"}

def check_params(ctx):
    prof = ctx.profile
    ref = collections.defaultdict(list)
    for f in prof["facts"]:
        if not f["key"].startswith("kv:"): ref[f["key"]].append(f)
    cls = prof.get("param_class", {})
    tf = collections.defaultdict(list)
    for d, f in _tfacts(ctx):
        if not f["key"].startswith("kv:"): tf[f["key"]].append((d, f))
    for key, rf in ref.items():
        klass = cls.get(key, LEXMAP[key][1])
        if klass not in ("standard", "range"): continue
        rvals = sorted({r["value"] for r in rf})
        label = LEXMAP[key][0]; unit = LEXMAP[key][2]
        pairs = tf.get(key, [])
        if not pairs:
            if len(rf) >= 2:
                add(ctx, "param.not_stated", "Completeness", "Minor", f"{label}: not stated in target",
                    f"The baseline states {label.lower()} (value(s): {', '.join(str(v) for v in rvals)} {unit}). No value for this parameter was extracted from the target.",
                    [ev(prof["_doc"], rf[0]["page"], rf[0]["quote"], "reference", value=rf[0]["value"])], action=f"Confirm that {label.lower()} is declared in the design-basis chapter.", conf=0.5)
            continue
        seen = set()
        for d, f in pairs:
            if f["value"] in seen: continue
            seen.add(f["value"])
            tol = 0.0 if key in ("concrete_grade", "steel_grade") else 0.01
            if any(numclose(f["value"], v, tol, 1e-6) for v in rvals): continue
            sev = "Advisory" if (key in SOFT or klass == "range") else "Major"
            add(ctx, f"param.{key}", "Technical validation", sev, f"{label}: {f['value']:g} {unit} differs from the baseline ({', '.join(f'{v:g}' for v in rvals[:4])})",
                f"Target states {label.lower()} = {f['value']:g} {unit}; the IRC / MoRTH baseline uses {', '.join(f'{v:g}' for v in rvals[:6])} {unit}. The target value does not appear among the baseline values.",
                [ev(d, f["page"], f["quote"], "target", value=f["value"]), ev(prof["_doc"], rf[0]["page"], rf[0]["quote"], "reference", value=rf[0]["value"])],
                action="Ask the consultant to justify the deviation with the applicable code clause or site-specific condition, or correct the value.", conf=0.65 if key not in SOFT else 0.4)

def _nums(row):
    out = []
    for c in row:
        c2 = c.replace(",", "").replace(" ", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", c2): out.append(float(c2))
    return out

def _rowkey(row):
    for c in row:
        if c and not re.fullmatch(r"[\d\.,\s%\-–]+", c): return norm(c)
    return ""

def check_std_tables(ctx):
    prof = ctx.profile
    ttabs = []
    for d in ctx.docs:
        for p in d["pages"]:
            for i, t in enumerate(p.get("tables", [])):
                if len(t["rows"]) >= 2: ttabs.append((d, p, t))
    missing = []
    for rt in prof["tables"]:
        if not rt.get("benchmark") or rt.get("disabled"): continue
        rhead = rt["caption"] or " ".join(rt["rows"][0])
        best, bs = None, 0
        for d, p, t in ttabs:
            thead = t.get("caption") or " ".join(t["rows"][0])
            s = sim(rhead, thead)
            if rt["caption"] and t.get("caption"): s = max(s, sim(rt["caption"], t["caption"]))
            if s > bs: best, bs = (d, p, t), s
        if not best or bs < 0.62:
            if rt["caption"]: missing.append(rt)
            continue
        d, p, t = best
        rmap = {_rowkey(r): _nums(r) for r in rt["rows"] if _rowkey(r)}
        tmap = {_rowkey(r): (_nums(r), r) for r in t["rows"] if _rowkey(r)}
        diffs = []
        for k, rn in rmap.items():
            if not rn: continue
            m = max(tmap.items(), key=lambda kv: sim(k, kv[0]))[0] if tmap else None
            if m is None or sim(k, m) < 0.8: diffs.append((k, rn, None, None)); continue
            tn, row = tmap[m]
            if tn and rn and (len(tn) != len(rn) or not all(numclose(a, b, 0.01) for a, b in zip(tn, rn))):
                diffs.append((k, rn, tn, row))
        if diffs:
            k, rn, tn, row = diffs[0]
            desc = "; ".join(f"row '{k}': baseline {rn} vs target {tn if tn is not None else 'row absent'}" for k, rn, tn, _ in diffs[:4])
            add(ctx, "table.values", "Technical validation", "Major", f"{len(diffs)} value difference(s) vs baseline table '{(rt['caption'] or rhead)[:60]}'",
                f"Target table on p. {p.get('label') or p['n']} differs from the benchmark table: {desc}.",
                [ev(d, p["n"], " | ".join(row) if row else (t.get("caption") or rhead), "target", table=t.get("caption")),
                 ev(prof["_doc"], rt["page"], " | ".join(next((r for r in rt["rows"] if _rowkey(r) == k), rt["rows"][0])), "reference", table=rt["caption"])],
                action="Reconcile with the clause cited for the benchmark table; correct the value or record the justified deviation.", conf=0.7)

    if missing:
        n = len(missing)
        add(ctx, "table.missing", "Completeness", "Major" if n > 12 else "Minor", f"{n} baseline benchmark table(s) have no counterpart in the submission",
            "No table with a similar caption/header was found for: " + "; ".join(r["caption"][:55] for r in missing[:8]) + (" …" if n > 8 else "") + ". Table numbering may differ; confirm the same design data is tabulated elsewhere.",
            [ev(prof["_doc"], r["page"], r["caption"], "reference", table=r["caption"]) for r in missing[:6]], action="Provide the missing tabulations or indicate where the same data is presented.", conf=0.5)

def check_rules(ctx):
    prof = ctx.profile
    tf = collections.defaultdict(list)
    for d, f in _tfacts(ctx): tf[f["key"]].append((d, f))
    for r in prof["rules"]:
        if r.get("status") != "approved" or r["kind"] != "numeric" or not r.get("key"): continue
        _lx = LEXMAP.get(r["key"]); _lu = (_lx[2] if _lx and len(_lx) > 2 else "").strip().lower()
        if r.get("unit") and _lu and r["unit"].strip().lower() != _lu: continue  # garbled rule: unit does not match the parameter
        for d, f in tf.get(r["key"], []):
            ok = {">=": f["value"] >= r["value"] - 1e-9, "<=": f["value"] <= r["value"] + 1e-9, "==": numclose(f["value"], r["value"], 0.01)}[r["op"]]
            if not ok:
                add(ctx, "rule." + r["id"], "Technical validation", r.get("severity", "Major"), f"Rule {r['id']} not met: {LEXMAP.get(r['key'], (r['key'],))[0]} {f['value']:g} (requires {r['op']} {r['value']:g} {r['unit']})",
                    f"Baseline requirement: “{r['text'][:220]}”. Target value {f['value']:g} {f['unit']} does not satisfy {r['op']} {r['value']:g}.",
                    [ev(d, f["page"], f["quote"], "target", value=f["value"]), ev(prof["_doc"], r["page"], r["text"], "reference", value=r["value"])],
                    requirement={"text": (r["clause"][0] if r["clause"] else r["text"][:120]), "source": "baseline-profile rule " + r["id"], "status": "from baseline; codes: " + ", ".join(r["codes"])},
                    action="Revise the design value or document the clause that permits the deviation.", conf=0.6)
                break

def check_codes(ctx):
    prof = ctx.profile
    rc = {c["code"]: c for c in prof["codes"]}
    tcodes = collections.defaultdict(lambda: {"ed": collections.Counter(), "pages": [], "doc": None, "quote": ""})
    for d in ctx.docs:
        for c in ctx.intel[d["id"]]["codes"]:
            e = tcodes[c["code"]]; e["ed"][c["edition"]] += 1; e["doc"] = e["doc"] or d
            if len(e["pages"]) < 4: e["pages"].append(c["page"])
            e["quote"] = e["quote"] or c["quote"]
    for code, e in tcodes.items():
        eds = {k for k in e["ed"] if k}
        if len(eds) > 1:
            add(ctx, "code.mixed_edition", "Compliance", "Major", f"{code}: more than one edition cited ({', '.join(str(x) for x in sorted(eds))})",
                f"The target cites {code} in editions {sorted(eds)}. Design basis and calculations may mix editions.", [ev(e["doc"], e["pages"][0], e["quote"], "target")],
                action="Confirm the single applicable edition and align all references.", conf=0.7)
        r = rc.get(code)
        if r:
            ref_eds = {k for k in r["editions"] if k}
            ref_max = max((int(x) for x in ref_eds), default=None)
            for ed in eds:
                if ref_max and ed < ref_max:
                    add(ctx, "code.older_edition", "Compliance", "Major", f"{code}-{ed} cited; baseline uses {code}-{ref_max}",
                        f"The target cites an older edition of {code} ({ed}) than the IRC / MoRTH baseline ({ref_max}).", [ev(e["doc"], e["pages"][0], e["quote"], "target", value=ed),
                        ev(prof["_doc"], r["pages"][0], r["quote"], "reference", value=ref_max)], action="Check which edition governs this project and update the citation / design accordingly.", conf=0.7)
                elif ref_max and ed > ref_max:
                    add(ctx, "code.newer_edition", "Compliance", "Advisory", f"{code}-{ed} cited; baseline benchmark predates it ({ref_max})",
                        f"The target cites a newer edition ({ed}) than the baseline ({ref_max}). Benchmark values derived from the baseline for this code may not apply unchanged.",
                        [ev(e["doc"], e["pages"][0], e["quote"], "target", value=ed), ev(prof["_doc"], r["pages"][0], r["quote"], "reference", value=ref_max)],
                        action="Do not apply the baseline benchmark mechanically; confirm requirements against the newer edition.", conf=0.6)
    noed = [c for c, e in tcodes.items() if not [k for k in e["ed"] if k]]
    if noed:
        c0 = noed[0]
        add(ctx, "code.no_edition", "Compliance", "Minor", f"{len(noed)} code citation(s) without edition year",
            "Codes cited without an edition/year are ambiguous: " + ", ".join(noed[:12]) + ".", [ev(tcodes[c0]["doc"], tcodes[c0]["pages"][0], tcodes[c0]["quote"], "target")],
            action="Cite codes with edition year so that the applicable version is traceable.", conf=0.7)
    missing = [(c, r) for c, r in rc.items() if c not in tcodes and r["n"] >= 2]
    if missing:
        missing.sort(key=lambda x: -x[1]["n"])
        add(ctx, "code.not_cited", "Compliance", "Minor", f"{len(missing)} code(s) cited in the baseline are never cited in the target",
            "Not cited in target: " + ", ".join(f"{c} (×{r['n']} in ref)" for c, r in missing[:14]) + ".",
            [ev(prof["_doc"], missing[0][1]["pages"][0], missing[0][1]["quote"], "reference")], action="Confirm whether the omitted codes are applicable to this project's scope.", conf=0.45)
    extra = [c for c in tcodes if c not in rc and c.startswith("IRC")]
    if extra:
        c0 = extra[0]
        add(ctx, "code.not_in_reference", "Compliance", "Advisory", f"{len(extra)} IRC code(s) cited in the target are outside the baseline library",
            "Applicability cannot be verified from the baseline: " + ", ".join(extra[:14]) + ".", [ev(tcodes[c0]["doc"], tcodes[c0]["pages"][0], tcodes[c0]["quote"], "target")],
            action="Officer to confirm applicability from the official code.", conf=0.4)

def check_formulae(ctx):
    prof = ctx.profile
    tf = [(d, f) for d in ctx.docs for f in ctx.intel[d["id"]]["formulae"]]
    for rf in prof["formulae"]:
        lhs = rf["text"].split("=")[0]
        for d, f in tf:
            if f["text"].split("=")[0] == lhs and f["text"] != rf["text"]:
                add(ctx, "formula.differs", "Technical validation", "Major", f"Formula for {lhs} differs from the baseline",
                    f"Baseline: {rf['raw']}  |  Target: {f['raw']}", [ev(d, f["page"], f["raw"], "target"), ev(prof["_doc"], rf["page"], rf["raw"], "reference")],
                    action="Verify the formula against the cited code clause.", conf=0.6)
                break

def check_irc_library(ctx):
    """Cross-check cited IRC editions against the public-mirror catalogue. Advisory only: the mirror is not an official source."""
    import json, pathlib
    lib = json.loads((pathlib.Path(__file__).resolve().parent.parent / "data" / "irc_editions.json").read_text())
    for pk in ctx.profile.get("_library") or []:
        for c in pk["codes"]:
            if str(c.get("edition", "")).isdigit():
                e = lib.setdefault(c["code"], {"t": c.get("title", ""), "y": []}); e["t"] = e["t"] or c.get("title", ""); e["y"] = sorted(set(e["y"]) | {int(c["edition"])})
    seen = set()
    for d in ctx.docs:
        for c in ctx.intel[d["id"]]["codes"]:
            ent = lib.get(c["code"])
            if not ent or not c["edition"]: continue
            k = (c["code"], c["edition"])
            if k in seen: continue
            seen.add(k)
            ys = ent["y"]; ed = int(c["edition"])
            if ed < max(ys):
                add(ctx, "code.superseded", "Compliance", "Advisory", f"{c['code']}:{ed} – later edition {max(ys)} exists in the IRC catalogue",
                    f"{ent['t']}. The submission cites the {ed} edition; the catalogue lists {', '.join(map(str, ys))}. Confirm the edition applicable on the DPR date / in the NHAI instructions.",
                    [ev(d, c["page"], c["quote"], "target")],
                    requirement={"text": f"{c['code']} editions: {', '.join(map(str, ys))}", "source": "public IRC publications index", "status": "public-mirror (unverified against official IRC)"},
                    action="Confirm the applicable edition and, if superseded, re-check the dependent design values.", conf=0.6)
            elif ed not in ys:
                add(ctx, "code.unknown_edition", "Compliance", "Advisory", f"{c['code']}:{ed} – edition not in IRC catalogue",
                    f"Catalogue editions for {c['code']}: {', '.join(map(str, ys))}. Possible typo in the year.", [ev(d, c["page"], c["quote"], "target")],
                    requirement={"text": ent["t"], "source": "public IRC publications index", "status": "public-mirror (unverified against official IRC)"}, action="Verify the code number and year.", conf=0.5)

def check_library(ctx):
    """Enforce officer-supplied standards packs (Standards Library). Basis = the officer's own document, tagged as such."""
    packs = ctx.profile.get("_library") or []
    if not packs: return
    tf = collections.defaultdict(list)
    for d, f in _tfacts(ctx): tf[f["key"]].append((d, f))
    for pk in packs:
        for r in pk["rules"]:
            if r.get("status") != "approved" or not r.get("key") or r.get("value") is None: continue
            for d, f in tf.get(r["key"], []):
                ok = {">=": f["value"] >= r["value"] - 1e-9, "<=": f["value"] <= r["value"] + 1e-9, ">": f["value"] > r["value"], "<": f["value"] < r["value"], "==": numclose(f["value"], r["value"], 0.01)}[r["op"]]
                if ok: continue
                basis = f"{r['code']}{':' + r['edition'] if r.get('edition') else ''} {r['clause']}".strip()
                add(ctx, f"library.{pk['id']}.{r['id']}", "Technical validation", r.get("severity", "Major"),
                    f"{LEXMAP.get(r['key'], (r['key'],))[0]} {f['value']:g} violates {basis}",
                    f"Pack '{pk['name']}' requires {r['op']} {r['value']:g} {r['unit']}" + (f" ({r['applies_to']})" if r.get("applies_to") else "") + f"; the submission states {f['value']:g} {f['unit']}. " + (f"Requirement: {r['text'][:200]}" if r.get("text") else ""),
                    [ev(d, f["page"], f["quote"], "target", value=f["value"])],
                    requirement={"text": f"{basis}: {r['key']} {r['op']} {r['value']:g} {r['unit']}", "source": f"Standards Library pack '{pk['name']}' rule {r['id']}", "status": "officer-supplied"},
                    action="Revise the value or record the clause that permits the deviation.", conf=0.7)
                break
