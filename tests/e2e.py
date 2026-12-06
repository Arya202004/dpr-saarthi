import sys, time, json, collections, shutil, pathlib, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ.setdefault("GUARDIAN_STORE", "/home/claude/dpr_guardian/store_test")
from server import config
from server.profile import build_profile
from server.verify.engine import verify
ref = sys.argv[1]; targets = sys.argv[2:]
def prog(stage, pct, msg=""): print(f"  [{pct*100:3.0f}%] {stage}: {msg}", flush=True)
t = time.time()
# keep uploads for source lookup
ref_p = pathlib.Path(ref)
from server.ingest import file_id
up = config.STORE / "uploads" / file_id(ref); up.mkdir(parents=True, exist_ok=True); shutil.copy(ref, up / ref_p.name)
prof = build_profile(up / ref_p.name, ref_p.name, progress=lambda s, p, m: None if int(p * 100) % 15 else prog(s, p, m))
print("profile in %.1fs" % (time.time() - t), json.dumps(prof["stats"]))
print("reference health:", [(f["severity"], f["title"][:70]) for f in prof["health"]][:12])
t = time.time()
run = verify(prof, targets, progress=lambda s, p, m: None if int(p * 100) % 20 else prog(s, p, m))
print("verify in %.1fs" % (time.time() - t), run["stats"])
for f in run["findings"][:40]: print(f["id"], f["severity"], f["category"], "|", f["title"][:110], "| conf", f["confidence"])
