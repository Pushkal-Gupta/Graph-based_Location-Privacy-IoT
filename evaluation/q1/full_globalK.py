import numpy as np, time, sys, json
from core import Data, snapshot_metrics
from capped import *
name = sys.argv[1]; d = Data(name); pi = d.prior_train; D = d.D; N = len(pi)
res = []
for eta in [0.0, 200.0]:
    pats, reps = ball_patterns(D, D, eta, return_reps=True)
    k = kappa(D, pi, eta)
    for gamma in [0.05, 0.1, 0.2]:
        if gamma <= k: continue
        for K in [40, 80]:
            t = time.time()
            M, u, du = capped_lp(D, pi, eta, gamma, pats, K=K, return_dual=True)
            if M is None: print(name, eta, gamma, K, "infeasible", flush=True); continue
            ts = time.time() - t
            ro, rp, nl = du; nu = np.zeros((N, N)); np.add.at(nu, (ro, reps[rp]), nl)
            lb, *_ = certify_capped(D, pi, eta, gamma, nu, iters=0)
            m = snapshot_metrics(M, pi, D, radii=(200,))
            r = dict(city=name, eta=eta, gamma=gamma, kappa=k, K=K, util=u, LB=lb,
                     gap=(u - lb) / u, cap=worst_cap(M, pi, D, eta), adv=m["adv"], err=m["err"], secs=ts)
            print(json.dumps(r), flush=True); res.append(r)
            np.save(f"cache/capM_{name}_e{int(eta)}_g{gamma}_K{K}.npy", M.astype(np.float32))
