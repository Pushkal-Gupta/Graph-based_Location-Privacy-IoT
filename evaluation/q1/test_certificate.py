"""Validate the dual certificate against the exact global LP on small subgraphs."""
import numpy as np
from core import Data, snapshot_metrics
from mechanisms import region_lp, partition, mirage_from_partition
from certificate import certify
from sparse_global import sparse_global_lp

d = Data("geolife")
rng = np.random.default_rng(1)
for n in [40, 80]:
    c = int(rng.choice(d.N, p=d.prior_train))
    S = np.argsort(d.D[c])[:n]
    D = d.D[np.ix_(S, S)]; pi = d.prior_train[S] / d.prior_train[S].sum()
    for dmax in [150, 400, 900]:
        f, opt = region_lp(D, pi, dmax)
        ml = snapshot_metrics(mirage_from_partition(D, pi, partition(D, pi, 12), dmax)[0], pi, D)
        sg = sparse_global_lp(D, pi, dmax, K=n // 2, Kh=n // 3, verbose=False)
        msg = snapshot_metrics(sg["M"], pi, D)
        ub, lam, _, _ = certify(D, pi, dmax, alpha0=sg["alpha"], iters=100)
        print(f"n={n} dmax={dmax}: OPT={opt:.1f} | local={ml['err']:.1f} sparseG={msg['err']:.1f} "
              f"(util {msg['util']:.0f}) | UB={ub:.1f} [{(ub-opt)/opt*100:.2f}% above OPT] "
              f"{'OK' if ub >= opt - 1e-6 and msg['err'] <= opt + 1e-6 else 'VIOLATION'}", flush=True)
