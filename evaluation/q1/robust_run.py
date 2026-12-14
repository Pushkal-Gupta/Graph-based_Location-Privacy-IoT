"""Robust ROCAP (Proposition 5): solve the cap at gamma' = gamma / (gamma + rho^2 (1-gamma)),
which guarantees the gamma cap for any prior within multiplicative factor rho. Reports the
distortion price and the realised worst case / tail under the TEST prior.
Usage: python robust_run.py <dataset>"""
import sys, os, json, time
import numpy as np
from core import Data
from capped import kappa, ball_patterns, capped_lp_cg, worst_cap
from run_snapshot import evaluate, OUT

ds = sys.argv[1]; d = Data(ds); pi, pt, D = d.prior_train, d.prior_test, d.D
eta = 200.0; pats, reps = ball_patterns(D, D, eta, return_reps=True); k0 = kappa(D, pi, eta)
f = open(os.path.join(OUT, f"robust_{ds}.jsonl"), "a")
for gamma in (0.1, 0.2):
    for rho in (1.25, 1.5, 2.0):
        gp = gamma / (gamma + rho ** 2 * (1 - gamma))
        if gp <= 1.05 * k0:
            print(ds, gamma, rho, f"gamma'={gp:.4f} <= kappa {k0:.4f}: infeasible", flush=True); continue
        t = time.time()
        M, u, lb, rnd, nv = capped_lp_cg(D, pi, eta, gp, pats, reps, K=40)
        if M is None: print(ds, gamma, rho, "solver failed", flush=True); continue
        row = evaluate(f"ROCAP-robust", gamma, M, d, dict(eta=eta, gamma=gamma, rho=rho, gamma_design=gp,
                       U_lp=u, LB=lb, cert_gap=(u - lb) / u, secs=time.time() - t))
        f.write(json.dumps(row, default=float) + "\n"); f.flush()
        np.save(os.path.join(OUT, f"M_{ds}_rocap_e200_g{gamma}_rho{rho}.npy"), M.astype(np.float32))
        print(ds, f"gamma={gamma} rho={rho} gamma'={gp:.4f}: U={u:.0f} cap200 train={row['cap200_in']:.3f} "
              f"test={row['cap200_test']:.3f} succ200_test={row['succ_200_test']:.3f}", flush=True)
f.close()
