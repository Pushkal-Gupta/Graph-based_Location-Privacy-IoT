"""Analytics with a mechanism-aware analyst. The mechanism M is public, so an analyst can
estimate the true visit density from released counts by EM (maximum-likelihood
deconvolution):  p_v <- p_v * sum_o M[v,o] c_o / (sum_u p_u M[u,o]),  then normalise.
For ROCAP (eta=200, gamma=0.1) and every baseline matched to its distortion, report density
JSD, top-5% hotspot recall and range-count error, naive vs EM, at node level and over 25
k-means zones. All test-period reports are released once (fixed seed).
Usage: python deconv.py <dataset> ..."""
import sys, os, json
import numpy as np
from scipy.spatial.distance import jensenshannon
from core import Data
from mechanisms import graph_exponential, planar_laplace
from run_snapshot import remap
from run_traj import match, util
from downstream import zones

OUT = os.path.join(os.path.dirname(__file__), "results")


def em(M, c, iters=300):
    p = np.full(M.shape[0], 1.0 / M.shape[0])
    for _ in range(iters):
        q = p @ M
        r = np.divide(c, q, out=np.zeros_like(c), where=q > 0)
        p = p * (M @ r); p /= p.sum()
    return p


def metrics(pt, pe, D, lab, Z, centres):
    jsd = lambda a, b: float(jensenshannon(a, b, base=2) ** 2)
    k = max(1, int(0.05 * len(pt)))
    zt = np.bincount(lab, weights=pt, minlength=Z); ze = np.bincount(lab, weights=pe, minlength=Z)
    inside = D[centres] <= 500.0; qt, qe = inside @ pt, inside @ pe; g = qt > 0
    return dict(jsd_node=jsd(pt, pe), jsd_zone=jsd(zt, ze),
                hot=len(set(np.argsort(pt)[-k:]) & set(np.argsort(pe)[-k:])) / k,
                range500=float(np.median(np.abs(qe[g] - qt[g]) / qt[g])))


for ds in sys.argv[1:]:
    d = Data(ds); pi, D = d.prior_train, d.D
    rng = np.random.default_rng(0)
    x = np.concatenate([np.asarray(s) for s in d.test_seqs])
    ct = np.bincount(x, minlength=d.N).astype(float); pt = ct / ct.sum()
    lab = zones(d.xy, 25); centres = rng.choice(d.N, 500, p=pt)
    Mr = np.load(os.path.join(OUT, f"M_{ds}_rocap_e200_g0.1.npy")).astype(float); Mr /= Mr.sum(1, keepdims=True)
    U = util(Mr, pi, D)
    mechs = {"ROCAP-eta200": Mr,
             "GEM": match(lambda e: graph_exponential(D, e), U, pi, D, 1e-5, 1.0)[1],
             "GEM+remap": match(lambda e: remap(graph_exponential(D, e), pi, D), U, pi, D, 1e-5, 1.0)[1],
             "PL-proj+remap": match(lambda e: remap(planar_laplace(d.xy, e), pi, D), U, pi, D, 1e-5, 1.0, iters=18)[1]}
    f = open(os.path.join(OUT, f"deconv_{ds}.jsonl"), "w")
    for name, M in mechs.items():
        r = np.random.default_rng(1)
        c = np.zeros(d.N)                                               # one release per report
        for v in np.nonzero(ct)[0]:
            c += r.multinomial(int(ct[v]), M[v] / M[v].sum())
        naive = metrics(pt, c / c.sum(), D, lab, 25, centres)
        emm = metrics(pt, em(M, c), D, lab, 25, centres)
        row = dict(dataset=ds, mech=name, U=util(M, pi, D), n_reports=int(len(x)),
                   **{f"naive_{k}": v for k, v in naive.items()}, **{f"em_{k}": v for k, v in emm.items()})
        f.write(json.dumps(row) + "\n"); f.flush()
        print(ds, f"{name:14s}", {k: round(v, 3) for k, v in row.items() if k not in ("dataset", "mech")}, flush=True)
    f.close()
