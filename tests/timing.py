import sys, os, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["GUARDIAN_STORE"] = "/home/claude/dpr_guardian/store_t"
from server.ingest import ingest_file
for f in sys.argv[1:]:
    t = time.time(); d = ingest_file(f, os.path.basename(f)); print(os.path.basename(f), d["npages"], "pages %.1fs" % (time.time() - t), flush=True)
