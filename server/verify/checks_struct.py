"""Completeness checks against the reference structure DNA."""
from ..intel.textutil import sim
from .common import add, ev

def check_structure(ctx):
    ref = ctx.profile["outline"]; tgt = ctx.intel[ctx.primary["id"]]["outline"]; doc = ctx.primary
    tsecs = tgt["sections"]
    if len(tsecs) < 3:
        add(ctx, "structure.no_toc", "Completeness", "Major", "Target structure could not be recognised",
            "No table of contents / numbered headings were detected in the target; section-level completeness could not be assessed.",
            [ev(doc, 1, doc["pages"][0]["text"][:200])], action="Provide a text-searchable report with a table of contents.", conf=0.6)
        return
    matched, miss_l1 = {}, []
    for r in ref["sections"]:
        if r["level"] > 2: continue
        cands = [(sim(r["title"], t["title"]) + (0.08 if t["num"] == r["num"] else 0), t) for t in tsecs if abs(t["level"] - r["level"]) <= 1]
        s, t = max(cands, key=lambda x: x[0]) if cands else (0, None)
        thr = 0.55 if r["level"] == 1 else 0.62
        if s >= thr: matched[r["num"]] = t
        elif r["level"] == 1: miss_l1.append(r)
    for r in miss_l1:
        add(ctx, "structure.missing_chapter", "Completeness", "Major", f"Chapter missing: {r['num']} {r['title']}",
            f"The IRC / MoRTH baseline contains chapter {r['num']} '{r['title']}' (p. {r.get('label') or r['page']}). No equivalent chapter heading was found in the target.",
            [ev(ctx.profile["_doc"], r["page"], r["num"] + " " + r["title"], "reference"), ev(doc, 1, f"{len(tsecs)} headings scanned; no match for '{r['title']}'", "target")],
            action=f"Confirm whether '{r['title']}' is covered elsewhere (e.g. as an annexure/volume). If not, request the consultant to add it.", conf=0.75)
    missing_l1_nums = {r["num"] for r in miss_l1}
    miss_l2 = [r for r in ref["sections"] if r["level"] == 2 and r["num"] not in matched and r["num"].split(".")[0] not in missing_l1_nums]
    for r in miss_l2:
        add(ctx, "structure.missing_section", "Completeness", "Minor", f"Section missing: {r['num']} {r['title']}",
            f"Baseline section {r['num']} '{r['title']}' (p. {r.get('label') or r['page']}) has no counterpart in the target outline.",
            [ev(ctx.profile["_doc"], r["page"], r["num"] + " " + r["title"], "reference")],
            action="Check whether the topic is addressed under a differently named heading; add the section if it is genuinely absent.", conf=0.6)
    # size anomalies
    def spans(outline, npages):
        l1 = [e for e in outline["sections"] if e["level"] == 1]
        return {e["num"]: ((l1[i + 1]["page"] if i + 1 < len(l1) else npages + 1) - e["page"]) for i, e in enumerate(l1)}
    rs, ts = spans(ref, ctx.profile["npages"]), spans(tgt, doc["npages"])
    for num, t in matched.items():
        if "." in num: continue
        a, b = rs.get(num), ts.get(t["num"])
        if a and b is not None and a >= 6 and b <= 0.3 * a:
            add(ctx, "structure.thin_chapter", "Completeness", "Advisory", f"Chapter {t['num']} '{t['title']}' is much shorter than the baseline",
                f"Baseline chapter {num} spans {a} pages; the target chapter spans {b}.",
                [ev(ctx.profile["_doc"], ref["sections"][0]["page"], "", "reference", value=f"{a} pages"), ev(doc, t["page"], t["num"] + " " + t["title"], value=f"{b} pages")],
                action="Check the chapter for omitted analyses, tables or drawings.", conf=0.5)
    # annexures
    tann = tgt["annexures"]
    for a in ref["annexures"]:
        if not any(sim(a["title"] or a["id"], b["title"] or b["id"]) > 0.6 or (a["id"] and a["id"] == b["id"] and a["kind"] == b["kind"]) for b in tann):
            add(ctx, "structure.missing_annexure", "Completeness", "Major", f"{a['kind']} {a['id']} {a['title']} not found",
                f"The baseline includes {a['kind']} {a['id']} '{a['title']}' (p. {a.get('label') or a['page']}); no similar annexure was detected in the target.",
                [ev(ctx.profile["_doc"], a["page"], f"{a['kind']} {a['id']} {a['title']}", "reference")], action="Request the annexure or confirm it is submitted as a separate volume.", conf=0.65)

def check_inventory(ctx):
    """Tables / figures listed in the baseline that have no counterpart in the target."""
    ref_items = ctx.profile["outline"]["captions"]
    tgt = ctx.intel[ctx.primary["id"]]["outline"]["captions"]
    doc = ctx.primary
    by_chapter = {}
    for r in ref_items:
        if len(r["title"]) < 6: continue
        ok = any(sim(r["title"], t["title"]) >= 0.7 for t in tgt if t["kind"] == r["kind"])
        if not ok:
            ch = r["no"].split(".")[0]
            by_chapter.setdefault((ch, r["kind"]), []).append(r)
    for (ch, kind), items in sorted(by_chapter.items()):
        if len(tgt) < 5: break
        evs = [ev(ctx.profile["_doc"], it["page"], f"{kind.title()} {it['no']}: {it['title']}", "reference") for it in items[:4]]
        add(ctx, "structure.missing_" + kind, "Completeness", "Minor" if kind == "table" else "Advisory",
            f"{len(items)} baseline {kind}{'s' if len(items) > 1 else ''} from chapter {ch} have no counterpart",
            f"Baseline {kind}s without a similar caption in the target: " + "; ".join(f"{it['no']} {it['title'][:50]}" for it in items[:6]) + ("…" if len(items) > 6 else "") + ".",
            evs, action=f"Verify that the equivalent {kind}s exist (possibly under different captions) or request them.", conf=0.5)
