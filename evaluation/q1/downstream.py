"""Downstream smart-city utility of an obfuscated report stream (R1).

Given test trips (node sequences) and a mechanism M, release every report and compare
analytics computed on the released stream with the same analytics on the true stream:

  density   node-visit density: Jensen-Shannon divergence; recall of the top-5% hotspots
  od        origin-destination matrix over Z k-means zones: relative L1 error, Spearman rho
  triplen   trip path length (sum of consecutive shortest-path distances): MAPE
  range     random range-count queries (all nodes within r of a centre): median rel. error
"""
import numpy as np
from scipy.stats import spearmanr
from scipy.spatial.distance import jensenshannon
from scipy.cluster.vq import kmeans2

from traj_attacks import sample_release


def zones(xy, Z, seed=0):
    _, lab = kmeans2(xy, Z, seed=seed, minit="++")
    return lab


def downstream_utility(M, data, seqs, rng, Z=25, n_range=500, radii=(500, 1000)):
    D, N = data.D, data.N
    rel = [sample_release(M, np.asarray(s), rng) for s in seqs]
    tru = [np.asarray(s) for s in seqs]
    out = {}
    # density
    ct = np.bincount(np.concatenate(tru), minlength=N).astype(float)
    cr = np.bincount(np.concatenate(rel), minlength=N).astype(float)
    out["density_jsd"] = float(jensenshannon(ct / ct.sum(), cr / cr.sum(), base=2) ** 2)
    k = max(1, int(0.05 * N))
    top_t, top_r = set(np.argsort(ct)[-k:]), set(np.argsort(cr)[-k:])
    out["hotspot_recall"] = len(top_t & top_r) / k
    # OD
    lab = zones(data.xy, Z)
    odt = np.zeros((Z, Z)); odr = np.zeros((Z, Z))
    for t, r in zip(tru, rel):
        odt[lab[t[0]], lab[t[-1]]] += 1; odr[lab[r[0]], lab[r[-1]]] += 1
    out["od_l1"] = float(np.abs(odt - odr).sum() / odt.sum())
    out["od_spearman"] = float(spearmanr(odt.ravel(), odr.ravel()).statistic)
    # trip length
    lt = np.array([D[t[:-1], t[1:]].sum() for t in tru])
    lr = np.array([D[r[:-1], r[1:]].sum() for r in rel])
    ok = lt > 0
    out["triplen_mape"] = float(np.median(np.abs(lr[ok] - lt[ok]) / lt[ok]))
    # range counts
    centres = rng.choice(N, n_range, p=ct / ct.sum())
    for r in radii:
        inside = D[centres] <= r                         # (Q, N)
        qt = inside @ ct; qr = inside @ cr
        good = qt > 0
        out[f"range{r}_mre"] = float(np.median(np.abs(qr[good] - qt[good]) / qt[good]))
    return out
