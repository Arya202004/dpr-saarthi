"""Gemini client (REST, no SDK) tuned for free-tier keys: token-bucket rate limit, per-job call budget,
disk cache keyed by prompt hash, automatic fallback models, and a grounding guard that rejects any generated
number that is not present in the supplied evidence.  GUARDIAN_MOCK_LLM=1 swaps in a deterministic offline double."""
import json, time, hashlib, re, base64, threading, requests
from .. import config

class LLMUnavailable(Exception): pass

class Gemini:
    def __init__(self, api_key=None, model=None, budget=None, rpm=None):
        self.key = api_key; self.model = model or config.GEMINI_MODEL
        self.budget = budget if budget is not None else config.GEMINI_CALL_BUDGET
        self.calls = 0; self.cached = 0; self.errors = []; self.rpm = rpm or config.GEMINI_RPM
        self._t = []; self._lock = threading.Lock()
        self.enabled = bool(api_key) or config.MOCK_LLM
        self.cache_file = config.STORE / "cache" / "llm_cache.json"
        try: self.cache = json.loads(self.cache_file.read_text())
        except Exception: self.cache = {}

    def _wait(self):
        with self._lock:
            now = time.time(); self._t = [t for t in self._t if now - t < 60]
            if len(self._t) >= self.rpm: time.sleep(max(0, 60 - (now - self._t[0])) + 0.2)
            self._t.append(time.time())

    def _save(self):
        try: self.cache_file.write_text(json.dumps(self.cache)[:30_000_000])
        except Exception: pass

    def generate_json(self, task, prompt, schema=None, images=None, system=None, mock=None):
        """Returns parsed JSON or None.  Never raises into the pipeline: callers must work without it."""
        if not self.enabled: return None
        if config.MOCK_LLM: return mock() if mock else None
        ck = hashlib.sha256((self.model + task + prompt + str(len(images or []))).encode()).hexdigest()
        if ck in self.cache: self.cached += 1; return self.cache[ck]
        if self.calls >= self.budget: self.errors.append("call budget exhausted"); return None
        parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(i).decode()}} for i in (images or [])]
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        if schema: body["generationConfig"]["responseSchema"] = schema
        if system: body["systemInstruction"] = {"parts": [{"text": system}]}
        tried = [self.model] + [m for m in config.GEMINI_FALLBACK_MODELS if m != self.model]
        for rnd in (0, 1):
            if rnd == 1:
                tried = self._discover(tried)          # configured models all unavailable: ask the API which flash models this key can use
                if not tried: break
            out = self._try_models(tried, body, ck)
            if out is not None: return out
        return None

    def _discover(self, skip):
        try:
            r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100", headers={"x-goog-api-key": self.key}, timeout=30)
            names = [m["name"].split("/")[-1] for m in r.json().get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception as e:
            self.errors.append(f"model list: {str(e)[:60]}"); return []
        pref = [n for n in names if "flash" in n and not any(x in n for x in ("image", "tts", "live", "audio", "thinking", "exp", "preview")) and n not in skip]
        return sorted(pref, reverse=True)[:3]

    def _try_models(self, tried, body, ck):
        for model in tried:
            for attempt in range(3):
                self._wait(); self.calls += 1
                try:
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
                                      json=body, timeout=90)
                except Exception as e:
                    self.errors.append(f"network: {str(e)[:80]}"); time.sleep(2); continue
                if r.status_code == 200:
                    try:
                        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                        out = json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip())
                        self.cache[ck] = out; self._save(); self.model = model
                        return out
                    except Exception as e:
                        self.errors.append(f"bad response: {str(e)[:60]}"); break
                if r.status_code == 429:
                    m = re.search(r'"retryDelay":\s*"(\d+)s"', r.text); time.sleep(min(30, int(m.group(1)) if m else 8)); continue
                if r.status_code == 400 and "api key" in r.text.lower(): self.errors.append("API key rejected"); raise LLMUnavailable("API key not valid - check gemini_key.txt")
                if r.status_code in (404, 400) and "model" in r.text.lower(): self.errors.append(f"model {model}: HTTP {r.status_code}"); break   # try fallback model
                if r.status_code in (401, 403): self.errors.append("API key rejected"); raise LLMUnavailable("API key rejected (check key / quota)")
                if r.status_code >= 500: time.sleep(3); continue
                self.errors.append(f"HTTP {r.status_code}: {r.text[:100]}"); break
        return None

    def ping(self):
        if config.MOCK_LLM: return {"ok": True, "model": "mock"}
        try:
            r = self.generate_json("ping", 'Reply with {"ok": true}', schema={"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}})
            return {"ok": bool(r and r.get("ok")), "model": self.model, "error": (self.errors[-1] if self.errors and not r else None)}
        except LLMUnavailable as e:
            return {"ok": False, "model": self.model, "error": str(e)}

NUMTOK = re.compile(r"\d[\d,]*\.?\d*")
def numbers(text): return {n.replace(",", "").rstrip(".") for n in NUMTOK.findall(text or "")}
def grounded(generated, evidence_text):
    """Every number in generated text must occur in the evidence text (hallucination guard)."""
    ev = numbers(evidence_text)
    return all(n in ev or str(int(float(n))) in ev for n in numbers(generated) if n)

# ---------------------------------------------------------------- tasks
FACT_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"parameter": {"type": "STRING"}, "value": {"type": "NUMBER"}, "unit": {"type": "STRING"},
               "quote": {"type": "STRING"}}, "required": ["parameter", "value", "quote"]}}

def llm_extract_facts(g, pages, doc):
    """Open-ended parameter extraction on pages the lexicon is blind to. Every fact must quote the page text verbatim."""
    out = []
    for i in range(0, len(pages), 4):
        chunk = pages[i:i + 4]
        body = "\n\n".join(f"[PAGE {p['n']}]\n{p.get('body', p['text'])[:3500]}" for p in chunk)
        prompt = ("Extract design parameters, standards limits and quantities from these pages of a National Highway DPR. "
                  "Return only values explicitly written in the text. 'quote' must be copied verbatim (max 160 chars) from the page. Do not infer.\n\n" + body)
        r = g.generate_json("facts", prompt, FACT_SCHEMA, mock=lambda: [])
        for it in (r or []):
            q = (it.get("quote") or "").strip()
            for p in chunk:
                if q and re.sub(r"\s+", " ", q)[:60].lower() in re.sub(r"\s+", " ", p["text"]).lower():
                    out.append({"key": "llm:" + re.sub(r"[^a-z0-9]+", "_", it["parameter"].lower())[:50], "label": it["parameter"], "value": float(it["value"]), "unit": it.get("unit", ""),
                                "klass": "project", "page": p["n"], "plabel": p.get("label"), "quote": q, "method": "gemini", "conf": 0.7, "section": ""})
                    break
    return out

RULE_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"id": {"type": "STRING"}, "parameter": {"type": "STRING"}, "op": {"type": "STRING"}, "value": {"type": "NUMBER"},
               "unit": {"type": "STRING"}}, "required": ["id", "parameter", "op", "value"]}}
def llm_normalize_rules(g, rules):
    cand = [r for r in rules if r["kind"] == "numeric"][:40]
    if not cand: return 0
    prompt = ("For each requirement sentence below return the controlled parameter name, comparison operator (>=, <=, ==) and the numeric threshold exactly as written. "
              "If the sentence is not a numeric requirement return nothing for it.\n" + "\n".join(f"{r['id']}: {r['text'][:260]}" for r in cand))
    res = g.generate_json("rules", prompt, RULE_SCHEMA, mock=lambda: [])
    n = 0
    byid = {r["id"]: r for r in rules}
    for it in (res or []):
        r = byid.get(it.get("id"))
        if r and it.get("op") in (">=", "<=", "==") and str(int(it["value"]) if float(it["value"]).is_integer() else it["value"]) in r["text"].replace(",", ""):
            r["op"], r["value"], r["subject"] = it["op"], float(it["value"]), it.get("parameter", r["subject"]); r["llm_checked"] = True; n += 1
    return n

EXPL_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"id": {"type": "STRING"}, "observation": {"type": "STRING"}, "action": {"type": "STRING"}}, "required": ["id", "observation", "action"]}}
def llm_explain(g, findings):
    done = 0
    for i in range(0, len(findings), 12):
        batch = findings[i:i + 12]
        payload = [{"id": f["id"], "title": f["title"], "facts": f["description"], "evidence": [e["quote"] for e in f["evidence"]][:3], "severity": f["severity"]} for f in batch]
        prompt = ("You are drafting review observations for an NHAI DPR appraisal officer. For each item write (a) a precise, neutral 'observation' (max 2 sentences) and (b) a concrete 'action' for the consultant "
                  "(max 1 sentence). Use ONLY facts and numbers present in the item; do not cite codes or clauses unless they appear in the item. Do not assert compliance or non-compliance beyond the facts.\n"
                  + json.dumps(payload))
        res = g.generate_json("explain", prompt, EXPL_SCHEMA, mock=lambda: [{"id": p["id"], "observation": p["facts"], "action": ""} for p in payload])
        by = {f["id"]: f for f in batch}
        for it in (res or []):
            f = by.get(it.get("id"))
            if not f: continue
            src = f["description"] + " " + f["title"] + " " + " ".join(e["quote"] for e in f["evidence"])
            if grounded(it.get("observation", ""), src) and grounded(it.get("action", ""), src):
                f["ai_observation"] = it["observation"][:420]
                if it.get("action"): f["ai_action"] = it["action"][:260]
                done += 1
    return done

PAGE_SCHEMA = {"type": "OBJECT", "properties": {"type": {"type": "STRING"}, "description": {"type": "STRING"}, "has_title_block": {"type": "BOOLEAN"}}, "required": ["type"]}
def llm_classify_page(g, png, page_no):
    prompt = ("Classify this page of a highway DPR. type must be one of: location_map, typical_cross_section, alignment_plan, longitudinal_profile, structure_GAD, "
              "chart, photograph, table_image, scanned_text, signature_page, other. description: one short factual sentence of what is visibly drawn. Do not guess text you cannot read.")
    return g.generate_json("page", prompt, PAGE_SCHEMA, images=[png], mock=lambda: {"type": "other", "description": "mock", "has_title_block": False})


DWG_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"text": {"type": "STRING"}, "kind": {"type": "STRING"}}, "required": ["text"]}}
def llm_read_drawing(g, png):
    """Vision read of one drawing sheet: legible annotations only (labels, chainages, dimensions, title block). Output is treated as unverified downstream."""
    prompt = ("This is one sheet of a National Highway DPR drawing. Transcribe only the annotations that are legible: structure labels with their chainage (e.g. 'BOX CULVERT AT CH. 203+250'), "
              "dimension values with units, sheet title, scale, and the chainage range of the sheet. One item per annotation, 'kind' one of structure, chainage_range, dimension, title, note. "
              "Do not infer, estimate or complete anything you cannot read. Maximum 40 items.")
    r = g.generate_json("dwg_read", prompt, DWG_SCHEMA, images=[png], mock=lambda: [])
    return [{"text": re.sub(r"\s+", " ", str(i.get("text", "")))[:160], "kind": i.get("kind", "note")} for i in (r or []) if isinstance(i, dict) and i.get("text")][:40]

SUM_SCHEMA = {"type": "OBJECT", "properties": {"summary": {"type": "STRING"}}, "required": ["summary"]}
def llm_exec_summary(g, facts_text):
    """Short executive summary of a review report. Every number in it must occur in the supplied facts, otherwise it is discarded."""
    prompt = ("Write a neutral executive summary (4-6 sentences, plain text) of this DPR review for an NHAI appraisal officer. Use ONLY the facts below; do not add numbers, codes, clauses or recommendations "
              "that are not in them; do not state that the DPR is approved or rejected.\n\n" + facts_text)
    r = g.generate_json("exec_summary", prompt, SUM_SCHEMA, mock=lambda: None)
    t = (r or {}).get("summary", "").strip() if isinstance(r, dict) else ""
    return t if t and grounded(t, facts_text) else None
