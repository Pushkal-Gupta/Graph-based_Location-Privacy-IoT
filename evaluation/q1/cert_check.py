"""Independent check of Theorem 1 on subgraphs where the full |V|^2 LP is solvable.
For each subgraph, (eta, gamma) and a deliberately small support K, report the exact
optimum U* of the unrestricted LP, the restricted value U_S and certificate L of every
column-generation round, and verify L <= U* <= U_S.
Usage: python cert_check.py <dataset> [n]"""
import sys, os, json, time
import numpy as np
from core import Data
from optgeo import subgraph, solve, util, OUT
from capped import ball_patterns, capped_lp_cg, worst_cap, kappa

ds = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 150
d = Data(ds)
D, pt, pe, edges = subgraph(d, ds, n)
out = open(os.path.join(OUT, f"certcheck_{ds}_{n}.jsonl"), "a")
for eta in (0, 200):
    k = kappa(D, pt, eta); pats = ball_patterns(D, D, eta, return_reps=True)
    for gamma in sorted({round(max(0.05, 1.5 * k), 3), round(max(0.1, 3 * k), 3)}):
        t = time.time(); M, st = solve(D, pt, edges, eta, gamma, None); tf = time.time() - t
        if M is None: print(ds, eta, gamma, "full infeasible", st); continue
        Ustar = util(M, pt, D)
        for K in (5, 10, 20):
            tr = []; t = time.time()
            Mr, u, lb, rnd, nv = capped_lp_cg(D, pt, eta, gamma, *pats, K=K, tol=1e-4, trace=tr)
            row = dict(ds=ds, n=len(pt), eta=eta, gamma=gamma, kappa=k, K=K, Ustar=Ustar,
                       full_secs=tf, cg_secs=time.time() - t, worst_full=worst_cap(M, pt, D, eta),
                       worst_rest=worst_cap(Mr, pt, D, eta) if Mr is not None else None,
                       rounds=[dict(r=a, nvars=b, U=c, L=e) for a, b, c, e in tr])
            ok = all(r["L"] <= Ustar * (1 + 1e-6) + 1e-6 and Ustar <= r["U"] * (1 + 1e-6) + 1e-6 for r in row["rounds"])
            row["bracket_ok"] = bool(ok)
            print(ds, eta, gamma, K, f"U*={Ustar:.2f}", [(round(r['U'],2), round(r['L'],2)) for r in row['rounds']], "ok" if ok else "VIOLATED", flush=True)
            out.write(json.dumps(row) + "\n"); out.flush()
