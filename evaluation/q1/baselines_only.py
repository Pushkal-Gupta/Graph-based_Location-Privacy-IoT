"""Append the cloaking and coin baselines (which failed in the first Porto sweep)."""
import sys, json, os
from core import Data
from mechanisms import kcloak
from run_snapshot import evaluate, coin, OUT
ds = sys.argv[1]; d = Data(ds); pi = d.prior_train
with open(os.path.join(OUT, f"snapshot_{ds}.jsonl"), "a") as f:
    for k in (5, 10, 20, 50, 100):
        r = evaluate("kcloak", k, kcloak(d.xy, pi, k, 10_000)[0], d); f.write(json.dumps(r, default=float) + "\n")
        print("kcloak", k, round(r["util_test"]), round(r["cap200_in"], 3), flush=True)
    for p in (0.25, 0.5, 0.75, 0.9):
        r = evaluate("coin", p, coin(d.D, pi, p), d); f.write(json.dumps(r, default=float) + "\n")
        print("coin", p, round(r["util_test"]), round(r["cap200_in"], 3), flush=True)
