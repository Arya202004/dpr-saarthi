"""Parameter DNA.  A curated highway-DPR lexicon (canonical keys, classes, units) + generic key/value
mining from tables.  Nothing here asserts a standard: values are only *observed* from documents."""
import re
from .textutil import flat, to_num, norm, sim

# klass: standard = design basis that should match the benchmark; project = project-specific quantity (plausibility + consistency only)
LEX = [
 ("design_speed", "Design speed", "standard", "km/h", [r"design\s+speed[^0-9\n]{0,70}?(\d{2,3})\s*(?:km\s*/?\s*h|kmph|kph)"]),
 ("lanes", "Number of lanes (target configuration)", "standard", "", [r"(?:upgrad\w+|widen\w+|strengthen\w+)[^\.\n]{0,60}?(two|four|six|eight|2|4|6|8)[\s\-]*lane"]),
 ("design_life", "Pavement design life", "standard", "years", [r"design\s+(?:life|period)[^0-9\n]{0,60}?(\d{1,2})\s*years?"]),
 ("growth_rate", "Traffic growth rate", "project", "%", [r"growth\s+rate[^0-9\n]{0,70}?(\d{1,2}(?:\.\d+)?)\s*(?:%|per\s*cent|percent)"]),
 ("design_msa", "Design traffic (MSA)", "project", "msa", [r"(\d{1,4}(?:\.\d+)?)\s*msa"]),
 ("subgrade_cbr", "Subgrade CBR", "standard", "%", [r"CBR[^0-9\n]{0,50}?(\d{1,2}(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("vdf", "Vehicle damage factor", "project", "", [r"(?:vehicle\s+damage\s+factor|\bVDF)[^0-9\n]{0,60}?(\d{1,2}(?:\.\d+)?)"]),
 ("row_width", "Right of way width", "standard", "m", [r"(?:right[\s\-]*of[\s\-]*way|\bROW)[^0-9\n]{0,60}?(\d{2,3}(?:\.\d+)?)\s*m\b"]),
 ("carriageway_width", "Carriageway width", "standard", "m", [r"(?:carriageway|carriage\s*way)[^0-9\n]{0,50}?(\d{1,2}(?:\.\d+)?)\s*m\b"]),
 ("median_width", "Median width", "standard", "m", [r"median[^0-9\n]{0,50}?(\d{1,2}(?:\.\d+)?)\s*m\b"]),
 ("paved_shoulder", "Paved shoulder width", "standard", "m", [r"paved\s+shoulders?[^0-9\n]{0,50}?(\d(?:\.\d+)?)\s*m\b"]),
 ("earthen_shoulder", "Earthen shoulder width", "standard", "m", [r"(?:earthen|granular|soil)\s+shoulders?[^0-9\n]{0,50}?(\d(?:\.\d+)?)\s*m\b"]),
 ("service_road_width", "Service road width", "standard", "m", [r"service\s+roads?[^0-9\n]{0,60}?(\d{1,2}(?:\.\d+)?)\s*m\b"]),
 ("camber", "Camber / cross-fall", "standard", "%", [r"(?:camber|cross[\s\-]*fall)[^0-9\n]{0,50}?(\d(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("max_superelevation", "Maximum superelevation", "standard", "%", [r"(?:max\w*\s+)?super[\s\-]*elevation[^0-9\n]{0,50}?(\d(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("min_radius", "Minimum horizontal curve radius", "standard", "m", [r"minimum\s+(?:horizontal\s+)?(?:curve\s+)?radius[^0-9\n]{0,60}?(\d{2,4})\s*m\b"]),
 ("max_gradient", "Maximum gradient", "standard", "%", [r"(?:maximum|ruling|limiting)\s+gradient[^0-9\n]{0,50}?(\d(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("embankment_slope", "Embankment side slope (H:V)", "standard", "H:1V", [r"(\d(?:\.\d+)?)\s*H\s*:\s*1\s*V"]),
 ("vertical_clearance", "Minimum vertical clearance", "standard", "m", [r"vertical\s+clearance[^0-9\n]{0,60}?(\d(?:\.\d+)?)\s*m\b"]),
 ("bridge_width", "Bridge / structure width", "standard", "m", [r"(?:bridge|structure)\s+width[^0-9\n]{0,50}?(\d{1,2}(?:\.\d+)?)\s*m\b"]),
 ("pavement_overlay", "Overlay / bituminous thickness", "project", "mm", [r"(?:bituminous\s+concrete|BC)[^0-9\n]{0,40}?(\d{2,3})\s*mm"]),
 ("gsb_thickness", "GSB thickness", "project", "mm", [r"(?:GSB|granular\s+sub[\s\-]*base)[^0-9\n]{0,40}?(\d{2,3})\s*mm"]),
 ("wmm_thickness", "WMM thickness", "project", "mm", [r"(?:WMM|wet\s+mix\s+macadam)[^0-9\n]{0,40}?(\d{2,3})\s*mm"]),
 ("concrete_grade", "Concrete grade", "standard", "MPa", [r"\bM[\s\-]?(\d{2})\b(?:\s*grade|\s*concrete)?"]),
 ("steel_grade", "Reinforcement steel grade", "standard", "", [r"\bFe[\s\-]?(\d{3})[A-Z]?\b"]),
 ("project_length", "Project length", "project", "km", [r"(?:project\s+(?:road\s+)?length|total\s+length\s+of\s+(?:the\s+)?(?:project|road|corridor|stretch))[^0-9\n]{0,40}?(\d{1,3}(?:\.\d+)?)\s*km"]),
 ("project_cost", "Total project cost", "project", "Rs crore", [r"total\s+(?:project|capital)\s+cost[^0-9\n]{0,70}?(?:Rs\.?|INR|₹)?\s*([\d,]{3,}(?:\.\d+)?)\s*(crore|cr\b|lakh|lac|lacs)?"]),
 ("civil_cost", "Civil construction cost", "project", "Rs crore", [r"total\s+(?:civil|construction)\s+cost[^0-9\n]{0,70}?(?:Rs\.?|INR|₹)?\s*([\d,]{3,}(?:\.\d+)?)\s*(crore|cr\b|lakh|lac|lacs)?"]),
 ("cost_per_km", "Cost per km", "project", "Rs crore/km", [r"(?:per\s+km|/\s*km)[^0-9\n]{0,40}?(?:Rs\.?|INR|₹)?\s*([\d,]{1,}(?:\.\d+)?)\s*(crore|cr\b|lakh|lac|lacs)?"]),
 ("eirr", "EIRR", "project", "%", [r"\bEIRR[^0-9\n]{0,60}?(\d{1,2}(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("firr", "FIRR", "project", "%", [r"\bFIRR[^0-9\n]{0,60}?(\d{1,2}(?:\.\d+)?)\s*(?:%|per\s*cent)"]),
 ("land_area", "Land requirement", "project", "ha", [r"(?:land\s+(?:acquisition|required|requirement)|acquisition\s+of)[^0-9\n]{0,60}?(\d{1,4}(?:\.\d+)?)\s*(?:ha\b|hac|hectare)"]),
 ("trees", "Trees to be felled", "project", "nos", [r"(\d[\d,]*)\s*(?:nos\.?\s*of\s*)?trees"]),
 ("construction_period", "Construction period", "project", "months", [r"construction\s+period[^0-9\n]{0,50}?(\d{1,2})\s*months?"]),
 ("aadt_pcu", "Base-year traffic (PCU/day)", "project", "PCU", [r"(\d[\d,]{3,})\s*PCU"]),
 ("rainfall", "Annual rainfall", "project", "mm", [r"(?:annual\s+)?rainfall[^0-9\n]{0,50}?(\d{3,4}(?:\.\d+)?)\s*mm"]),
 ("toll_plaza_nos", "Toll plazas", "project", "nos", [r"(\w+)\s*(?:nos\.?\s*of\s*)?toll\s+plazas?"]),
]
_C = [(k, lab, kl, u, [re.compile(p, re.I) for p in pats]) for k, lab, kl, u, pats in LEX]
LEXMAP = {k: (lab, kl, u) for k, lab, kl, u, _ in LEX}

SCALE = {"crore": 1.0, "cr": 1.0, "lakh": 0.01, "lac": 0.01, "lacs": 0.01}
def lex_facts(doc, outline=None, max_per_key_page=2):
    out = []
    for p in doc["pages"]:
        t = flat(p.get("body", p.get("text", "")))
        if len(t) < 40: continue
        if len(re.findall(r"\.{5,}", t)) >= 4: continue  # table of contents / list of tables or figures
        for key, lab, kl, unit, pats in _C:
            n = 0
            for rx in pats:
                for m in rx.finditer(t):
                    raw = m.group(1)
                    v = to_num(raw)
                    if v is None: continue
                    if key in ("project_cost", "civil_cost", "cost_per_km"):
                        sc = SCALE.get((m.group(2) or "").lower())
                        if sc is None and v > 5000: sc = 1e-7  # rupees -> crore
                        v = v * (sc if sc is not None else 1.0)
                    if key == "toll_plaza_nos" and v is None: continue
                    out.append({"key": key, "label": lab, "value": round(v, 4), "unit": unit, "klass": kl, "page": p["n"], "plabel": p.get("label"),
                                "quote": t[max(0, m.start() - 60):m.end() + 40], "method": "lexicon", "conf": 0.8})
                    n += 1
                    if n >= max_per_key_page: break
                if n >= max_per_key_page: break
    return out

NUMCELL = re.compile(r"^[\(\-–]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)\s*(%|km|m|mm|cm|ha|nos|years?)?\s*\)?$", re.I)
def kv_facts(doc, max_cols=4):
    out = []
    for p in doc["pages"]:
        for ti, tb in enumerate(p.get("tables", [])):
            rows = tb["rows"]
            if not rows or max(len(r) for r in rows) > max_cols: continue
            for r in rows:
                if len(r) < 2: continue
                label = next((c for c in r[:2] if c and not NUMCELL.match(c.replace(" ", "")) and 3 <= len(c) <= 90), None)
                if not label: continue
                nums = []
                for c in r:
                    m = NUMCELL.match(c.replace(" ", "")) if c and c != label else None
                    if m:
                        v = to_num(m.group(1))
                        if v is not None: nums.append((v, m.group(2) or ""))
                if len(nums) == 1:
                    key = "kv:" + norm(re.sub(r"\(.*?\)", "", label))
                    if len(key) < 6: continue
                    out.append({"key": key, "label": label.strip(), "value": nums[0][0], "unit": nums[0][1], "klass": "project", "page": p["n"], "plabel": p.get("label"),
                                "quote": " | ".join(r), "table": tb.get("caption") or "", "method": "table-kv", "conf": 0.6})
    return out

def canonical_key(label):
    """Map free text label to a lexicon key where the wording clearly matches."""
    best, bs = None, 0.0
    for k, (lab, kl, u) in LEXMAP.items():
        s = sim(label, lab)
        if s > bs: best, bs = k, s
    return best if bs >= 0.8 else None

def collect_facts(doc, outline):
    facts = lex_facts(doc) + kv_facts(doc)
    from .structure import section_of
    for f in facts:
        s = section_of(outline, f["page"])
        f["section"] = (s["num"] + " " + s["title"]) if s else ""
    # promote table KV facts whose labels map onto the lexicon
    for f in facts:
        if f["method"] == "table-kv":
            ck = canonical_key(f["label"])
            if ck and LEXMAP[ck][2] == f["unit"] or ck and not f["unit"]:
                f["key"], f["klass"], f["method"] = ck, LEXMAP[ck][1], "table-kv→lexicon"
    return facts
