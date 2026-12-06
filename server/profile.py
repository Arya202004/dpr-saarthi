"""Compliance Profile = the 'template' learned from a verified reference DPR."""
import json, time, uuid, collections
from . import config
from .ingest import ingest_file
from .intel.analyze import analyze_doc, content_mix, key_for_rule, visual_dna
from .intel.codes import summarize_codes
from .intel.params import LEXMAP
from .llm import gemini as G

def build_profile(path, name, llm=None, progress=None, use_cache=True):
    def P(stage, pct, msg=""):
        if progress: progress(stage, pct, msg)
    P("ingest", 0.02, "Reading pages, tables and layout")
    doc = ingest_file(path, name, progress=lambda a, b: P("ingest", 0.02 + 0.45 * a / max(1, b), f"page {a}/{b}"), use_cache=use_cache)
    P("structure", 0.5, "Learning chapter / table / annexure structure")
    a = analyze_doc(doc, rules=True)
    facts = a["facts"]
    P("rules", 0.72, "Distilling rules, benchmark tables and formulae")
    for r in a["rules"]:
        r["key"] = key_for_rule(r)
        r["status"] = "approved" if (r["kind"] == "numeric" and r["key"] and r["op"]) else "reference-only"
        r["severity"] = "Major"
    vis = None
    P("visual", 0.86, "Computing visual DNA")
    prof = {"id": uuid.uuid4().hex[:10], "name": name, "created": time.strftime("%Y-%m-%d %H:%M"), "source": {"id": doc["id"], "name": doc["name"], "npages": doc["npages"], "kind": doc["kind"]},
            "npages": doc["npages"], "outline": a["outline"], "facts": facts, "param_class": {}, "rules": a["rules"], "tables": a["tables"], "formulae": a["formulae"],
            "codes": summarize_codes(a["codes"]), "catalogue": a["catalogue"], "visual": visual_dna(doc, a["outline"]), "content_mix": content_mix(doc), "page_types": vis or {},
            "severity_overrides": {}, "llm": {"used": False, "calls": 0, "enrichment": "pending" if (llm and llm.enabled) else "off"}}
    # reference health: run the benchmark-free checks on the reference itself
    from .verify.engine import reference_health
    P("health", 0.92, "Health-checking the reference itself")
    prof["health"] = reference_health(prof, doc, a)
    prof["stats"] = {"sections": len(a["outline"]["sections"]), "tables": len(a["tables"]), "benchmark_tables": sum(t["benchmark"] for t in a["tables"]), "facts": len(facts),
                     "lexicon_facts": sum(1 for f in facts if not f["key"].startswith("kv:")), "rules": len(a["rules"]), "active_rules": sum(r["status"] == "approved" for r in a["rules"]),
                     "formulae": len(a["formulae"]), "codes": len(prof["codes"]), "annexures": len(a["outline"]["annexures"]), "figures": sum(v["figures"] for v in prof["visual"]),
                     "health_findings": len(prof["health"])}
    save_profile(prof)
    P("done", 1.0, "Profile ready")
    if llm and llm.enabled:
        import threading
        threading.Thread(target=enrich_profile, args=(prof["id"], llm), daemon=True).start()   # Gemini runs in the background; the profile is usable immediately
    return prof

def enrich_profile(pid, llm):
    """Optional Gemini enrichment, off the critical path (free-tier rate limits make it slow)."""
    try:
        prof = load_profile(pid); doc = ingest_file(_src(prof), prof["source"]["name"])
        dense = sorted([p for p in doc["pages"] if len(p["text"]) > 600], key=lambda p: -len(p["tables"]))[:8]
        extra = G.llm_extract_facts(llm, dense, doc)
        prof = load_profile(pid); prof["facts"] += extra
        G.llm_normalize_rules(llm, prof["rules"][:40])
        prof["llm"] = {"used": True, "calls": llm.calls, "enrichment": "done", "added_facts": len(extra)}
        save_profile(prof)
    except Exception as e:
        try:
            prof = load_profile(pid); prof["llm"] = {"used": False, "calls": llm.calls, "enrichment": "failed: " + str(e)[:100]}; save_profile(prof)
        except Exception: pass

def _src(prof):
    import glob
    return glob.glob(str(config.STORE / "uploads" / prof["source"]["id"] / "*"))[0]

def save_profile(prof): (config.STORE / "profiles" / f"{prof['id']}.json").write_text(json.dumps(prof, default=float))
def load_profile(pid): return json.loads((config.STORE / "profiles" / f"{pid}.json").read_text())
def list_profiles():
    out = []
    for f in sorted((config.STORE / "profiles").glob("*.json"), key=lambda p: -p.stat().st_mtime):
        try:
            p = json.loads(f.read_text()); out.append({"id": p["id"], "name": p["name"], "created": p["created"], "npages": p["npages"], "stats": p["stats"]})
        except Exception: pass
    return out


BASELINE_FILE = __import__("pathlib").Path(__file__).resolve().parent / "data" / "baseline_profile.json"
def ensure_baseline():
    """Install the built-in IRC / MoRTH baseline (no reference PDF is stored or needed)."""
    dst = config.STORE / "profiles" / "baseline.json"; dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists() or dst.stat().st_mtime < BASELINE_FILE.stat().st_mtime: dst.write_text(BASELINE_FILE.read_text())
    return "baseline"
