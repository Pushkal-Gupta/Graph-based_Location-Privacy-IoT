import numpy as np, time
from core import Data
from capped import *
d = Data("geolife")
for n in [800, 1600, 3154]:
    c = int(np.argmax(d.prior_train)); S = np.argsort(d.D[c])[:n]
    D = d.D[np.ix_(S, S)]; pi = d.prior_train[S] / d.prior_train[S].sum()
    for eta in [0.0, 200.0]:
        pats, reps = ball_patterns(D, D, eta, return_reps=True); gamma = max(0.1, 1.5 * kappa(D, pi, eta))
        for meth in ["highs-ipm", "highs-ds"]:
            t = time.time(); M, u, du = capped_lp(D, pi, eta, gamma, pats, K=40, method=meth, return_dual=True)
            if M is None: print(n, eta, meth, "infeasible", f"{time.time()-t:.1f}s", flush=True); continue
            ro, rp, nl = du; nu = np.zeros((n, n)); np.add.at(nu, (ro, reps[rp]), nl)
            lb, *_ = certify_capped(D, pi, eta, gamma, nu, iters=0)
            print(n, eta, meth, f"gamma={gamma:.3f} U={u:.1f} LB={lb:.1f} gap={(u-lb)/u*100:.2f}% cap={worst_cap(M,pi,D,eta):.4f} {time.time()-t:.1f}s", flush=True)
