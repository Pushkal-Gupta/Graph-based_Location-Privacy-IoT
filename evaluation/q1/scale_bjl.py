"""Scalability: one ROCAP solve (eta=200, gamma=0.1) on the full 11k-node Beijing graph."""
import time, json, os
import numpy as np
from core import Data
from capped import kappa, ball_patterns, capped_lp_cg, worst_cap
d = Data("tdrive_large"); pi, D = d.prior_train, d.D
for eta, gamma in ((0.0, 0.1), (200.0, 0.1)):
    t0 = time.time(); pats, reps = ball_patterns(D, D, eta, return_reps=True); k0 = kappa(D, pi, eta)
    M, U, L, rnd, nv = capped_lp_cg(D, pi, eta, gamma, pats, reps, K=40)
    secs = time.time() - t0
    row = dict(dataset="tdrive_large", N=int(len(pi)), eta=eta, gamma=gamma, kappa=k0, U=U, LB=L, gap=(U - L) / U,
               cap=worst_cap(M, pi, D, eta), secs=secs, n_vars=nv, rounds=rnd + 1)
    print(row, flush=True)
    with open("results/scale_bjl.jsonl", "a") as f: f.write(json.dumps(row, default=float) + "\n")
