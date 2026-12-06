import threading, uuid, time, traceback
JOBS = {}
def start(kind, fn):
    jid = uuid.uuid4().hex[:10]
    J = {"id": jid, "kind": kind, "stage": "queued", "pct": 0.0, "msg": "", "log": [], "result": None, "error": None, "t0": time.time(), "done": False}
    JOBS[jid] = J
    def prog(stage, pct, msg=""):
        J["stage"], J["pct"], J["msg"] = stage, round(float(pct), 3), msg
        if not J["log"] or J["log"][-1]["stage"] != stage: J["log"].append({"stage": stage, "t": round(time.time() - J["t0"], 1)})
    def run():
        try: J["result"] = fn(prog)
        except Exception as e:
            J["error"] = f"{type(e).__name__}: {e}"; traceback.print_exc()
        J["done"] = True; J["pct"] = 1.0 if not J["error"] else J["pct"]
    threading.Thread(target=run, daemon=True).start()
    return J
