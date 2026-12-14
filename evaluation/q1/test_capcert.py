"""Validate certify_capped against the exact global capped LP on subgraphs."""
import numpy as np
from core import Data
from capped import cap_partition, capped_mechanism, capped_lp, ball_patterns, certify_capped, worst_cap, kappa
d = Data("geolife"); rng = np.random.default_rng(3)
for n in [60, 120]:
    c = int(rng.choice(d.N, p=d.prior_train)); S = np.argsort(d.D[c])[:n]
    D = d.D[np.ix_(S, S)]; pi = d.prior_train[S] / d.prior_train[S].sum()
    for eta in [0.0, 200.0]:
        k = kappa(D, pi, eta)
        for gamma in [min(0.9, 2.5 * k), min(0.95, 4 * k)]:
            pats = ball_patterns(D, D, eta)
            _, opt = capped_lp(D, pi, eta, gamma, pats, K=n)
            regs = cap_partition(D, pi, eta, gamma, cmin=6, cmax=n)
            M, fails, nu = capped_mechanism(D, pi, eta, gamma, regs, with_dual=True)
            u_loc = float((pi[:, None] * M * D).sum())
            lb0, *_ = certify_capped(D, pi, eta, gamma, nu, iters=0)
            lb, *_ = certify_capped(D, pi, eta, gamma, nu, iters=300)
            ok = lb <= opt + 1e-6 and u_loc >= opt - 1e-6 and worst_cap(M, pi, D, eta) <= gamma + 1e-6
            print(f"n={n} eta={eta} gamma={gamma:.3f} (kappa {k:.3f}) regions={len(regs)}: "
                  f"OPT={opt:.1f} local={u_loc:.1f} LB0={lb0:.1f} LB={lb:.1f} "
                  f"certified gap={(u_loc-lb)/u_loc*100:.1f}% true gap={(u_loc-opt)/u_loc*100:.1f}% {'OK' if ok else 'VIOLATION'}", flush=True)
