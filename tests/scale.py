"""Scale test: concatenate the sample DPR to ~3,000 pages and time ingestion + analysis.  python3 tests/scale.py [copies]"""
import sys, os, time, pathlib, resource
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
os.environ["GUARDIAN_STORE"] = str(ROOT / "store_scale"); os.environ["GUARDIAN_MOCK_LLM"] = "1"
from pypdf import PdfWriter, PdfReader
n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
w = PdfWriter(); src = ROOT / "testdata/target/nh753b_dpr.pdf"
for _ in range(n):
    for p in PdfReader(src).pages: w.add_page(p)
big = ROOT / "store_scale_big.pdf"; w.write(big); print("pages", len(w.pages), "MB", round(big.stat().st_size / 1e6, 1), flush=True)
from server.ingest import ingest_file; from server.intel.analyze import analyze_cached
t = time.time(); last = [0]
def prog(a, b):
    if time.time() - last[0] > 20: last[0] = time.time(); print(f"  ingest {a}/{b}  {time.time() - t:.0f}s", flush=True)
d = ingest_file(big, "big.pdf", progress=prog, use_cache=False); t1 = time.time() - t; print("ingest s", round(t1), "pages", d["npages"], flush=True)
t = time.time(); a = analyze_cached(d); print("analyze s", round(time.time() - t), "facts", len(a["facts"]), flush=True)
print("peak RSS MB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
