"""python -m server.llm.selftest  – checks the server-side Gemini key end to end (text, JSON schema, vision, grounding guard)."""
import sys, io
from .. import config
from .gemini import Gemini, llm_read_drawing, llm_exec_summary, grounded

def main():
    if not config.GEMINI_KEY and not config.MOCK_LLM:
        print("No Gemini key found (set GEMINI_API_KEY or put it in gemini_key.txt)."); return 1
    g = Gemini(api_key=config.GEMINI_KEY or None)
    print("model:", g.model); r = g.ping(); print("ping:", r)
    if not r.get("ok"): print("-> The key was rejected or the network is blocked. AI features stay off; everything else still works."); return 2
    try:
        import numpy as np, cv2
        img = np.full((300, 900, 3), 255, np.uint8); cv2.putText(img, "BOX CULVERT AT CH. 203+250  SPAN 2.0 m", (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        ok, buf = cv2.imencode(".png", img); print("vision read:", llm_read_drawing(g, buf.tobytes()))
    except Exception as e: print("vision test skipped:", e)
    facts = "DPR verification result: Valid with revisions required (0 Critical, 14 Major). Cross-validation: 6 discrepancies."
    print("summary:", llm_exec_summary(g, facts)); print("grounding guard rejects invented numbers:", not grounded("There are 99 problems", facts))
    print("calls:", g.calls, "errors:", g.errors[-3:]); return 0

if __name__ == "__main__": sys.exit(main())
