"""Central configuration. Everything is overridable by environment variables so the demo
machine needs no code changes."""
import os, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
STORE = pathlib.Path(os.environ.get("GUARDIAN_STORE", ROOT / "store"))
for d in ("uploads", "ingest", "profiles", "runs", "cache"):
    (STORE / d).mkdir(parents=True, exist_ok=True)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_FALLBACK_MODELS = [m for m in os.environ.get("GEMINI_FALLBACKS", "gemini-flash-lite-latest,gemini-3.1-flash-lite").split(",") if m]
GEMINI_RPM = int(os.environ.get("GEMINI_RPM", "10"))          # free tier friendly
GEMINI_CALL_BUDGET = int(os.environ.get("GEMINI_CALL_BUDGET", "60"))  # per job
MOCK_LLM = os.environ.get("GUARDIAN_MOCK_LLM", "") == "1"      # offline test double

CV_MAX_PAGES = int(os.environ.get("CV_MAX_PAGES", "400"))      # CV is sampled beyond this
OCR_ENABLED = os.environ.get("OCR_ENABLED", "1") == "1"
WORKERS = int(os.environ.get("GUARDIAN_WORKERS", str(max(1, (os.cpu_count() or 2) - 1))))


def _load_key():
    """Gemini key lives on the server only: env GEMINI_API_KEY, else the first line of gemini_key.txt (project root) / .env."""
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if k: return k
    for p in (ROOT / "gemini_key.txt", ROOT / ".env"):
        try:
            for line in p.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#"): continue
                if "=" in line: line = line.split("=", 1)[1]
                return line.strip().strip('"\'')
        except OSError: pass
    return ""
GEMINI_KEY = _load_key()


def write_atomic(path, text):
    """Write-then-rename so a crash or concurrent reader never sees a half-written run file."""
    import os, threading
    tmp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}.tmp"); tmp.write_text(text); os.replace(tmp, path)
