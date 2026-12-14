import time, numpy as np
from core import Data, snapshot_metrics
from mechanisms import graph_exponential
from capped import kappa, cap_partition, capped_mechanism, worst_cap

def remap(M, pi, D):
    J = pi[:, None] * M
    r = (D @ J).argmin(0)                      # best output per release (posterior median)
    R = np.zeros_like(M); R[np.arange(M.shape[1]), r] = 1.0
    return M @ R

d = Data("geolife"); pi = d.prior_train; D = d.D
for eta in [0.0]:
    k = kappa(D, pi, eta); print(f"eta={eta}: global kappa={k:.4f}", flush=True)
    for gamma in [0.1, 0.2]:
        if gamma <= k: continue
        t = time.time()
        regs = cap_partition(D, pi, eta, gamma)
        M, fails = capped_mechanism(D, pi, eta, gamma, regs)
        m = snapshot_metrics(M, pi, D, radii=(int(eta) if eta else 0, 200))
        wc = worst_cap(M, pi, D, eta)
        # GEM with the same worst-case cap: bisection on eps
        lo, hi = 1e-5, 0.2
        for _ in range(25):
            e = np.sqrt(lo * hi); Mg = graph_exponential(D, e)
            if worst_cap(Mg, pi, D, eta) > gamma: hi = e
            else: lo = e
        Mg = graph_exponential(D, lo); mg = snapshot_metrics(Mg, pi, D, radii=(int(eta) if eta else 0, 200))
        Mr = remap(Mg, pi, D); mr = snapshot_metrics(Mr, pi, D, radii=(int(eta) if eta else 0, 200))
        print(f"  gamma={gamma}: regions={len(regs)} (mean {np.mean([len(r) for r in regs]):.1f}) fails={fails} "
              f"| CAP-LP util={m['util']:.0f} cap={wc:.3f} adv={m['adv']:.3f} err={m['err']:.0f} "
              f"| GEM eps={lo:.5f} util={mg['util']:.0f} cap={worst_cap(Mg,pi,D,eta):.3f} "
              f"| GEM-remap util={mr['util']:.0f} cap={worst_cap(Mr,pi,D,eta):.3f}  [{time.time()-t:.0f}s]", flush=True)
