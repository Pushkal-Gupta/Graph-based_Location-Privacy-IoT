import numpy as np, time
from core import Data
from capped import *
d = Data("geolife"); rng = np.random.default_rng(3)
for n in [60, 120, 240]:
    c = int(rng.choice(d.N, p=d.prior_train)); S = np.argsort(d.D[c])[:n]
    D = d.D[np.ix_(S, S)]; pi = d.prior_train[S] / d.prior_train[S].sum()
    for eta in [0.0, 200.0]:
        k = kappa(D, pi, eta); gamma = min(0.9, 2.5 * k)
        pats, reps = ball_patterns(D, D, eta, return_reps=True)
        _, opt = capped_lp(D, pi, eta, gamma, pats, K=n)
        out = []
        for K in [10, 20, 40]:
            t = time.time()
            M, u, du = capped_lp(D, pi, eta, gamma, pats, K=K, return_dual=True)
            if M is None: out.append(f"K={K}: infeasible"); continue
            ro, rp, nl = du
            nu = np.zeros((n, n)); np.add.at(nu, (ro, reps[rp]), nl)
            lb, *_ = certify_capped(D, pi, eta, gamma, nu, iters=0)
            out.append(f"K={K}: U={u:.1f} LB={lb:.1f} cap={worst_cap(M,pi,D,eta):.3f} ({time.time()-t:.1f}s)")
        print(f"n={n} eta={eta} gamma={gamma:.3f} OPT={opt:.1f} | " + " | ".join(out), flush=True)
