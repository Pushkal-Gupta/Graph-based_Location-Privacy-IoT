"""Clean wall-clock timing of the certified ROCAP solve for every row of the certification table:
one capped_lp_cg call from scratch (support restriction + row/column generation + certificate),
single process, no other heavy jobs. Writes results/retime_<ds>.jsonl.
Usage: python retime.py <dataset>"""
import sys, os, json, time
from core import Data
from capped import ball_patterns, capped_lp_cg, kappa
ds = sys.argv[1]; d = Data(ds); pi, D = d.prior_train, d.D
etas = (0.0,) if ds == "nyc" else (0.0, 200.0)
f = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", f"retime_{ds}.jsonl"), "w")
for eta in etas:
    t = time.time(); pats, reps = ball_patterns(D, D, eta, return_reps=True); tp = time.time() - t
    for gamma in (0.05, 0.1, 0.2):
        t = time.time(); M, u, lb, rnd, nv = capped_lp_cg(D, pi, eta, gamma, pats, reps, K=40); s = time.time() - t
        row = dict(dataset=ds, eta=eta, gamma=gamma, U_lp=u, LB=lb, cert_gap=(u - lb) / u, secs=s, secs_patterns=tp, cg_rounds=rnd + 1, n_vars=nv)
        print(row, flush=True); f.write(json.dumps(row) + "\n"); f.flush()
f.close()
