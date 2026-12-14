"""Home (most-visited location) inference with a likelihood-based adversary, plus bootstrap CIs.

The pooled-posterior adversary of identity_attacks.poi_inference sums per-release posteriors,
which the cap bounds term by term. Here the adversary instead fits the user's own location
distribution theta by maximum likelihood over all of the user's releases (EM for a mixture
with known components M[:, o]), i.e. it multiplies likelihoods across reports, and guesses
argmax theta. Both adversaries are reported with 95% bootstrap CIs over users, for ROCAP and
for every baseline matched to the same distortion.
Usage: python home_attack.py <dataset> [eta] [gamma]
"""
import sys, os, json
import numpy as np
from core import Data
from mechanisms import graph_exponential, planar_laplace
from run_snapshot import remap, coin
from run_traj import match, util, OUT
from traj_attacks import sample_release


def em_theta(M, o, pi, iters=60):
    L = M[:, o]                                   # (N, T) likelihoods
    th = pi.copy()
    for _ in range(iters):
        den = th @ L + 1e-300                     # (T,)
        th = th * (L / den).mean(1)
        th /= th.sum()
    return th


def users_reports(d, min_reports=20, max_reports=2000, rng=None):
    by = {}
    for s, u in zip(d.test_seqs, d.test_users):
        by.setdefault(u, []).append(np.asarray(s))
    out = []
    for u, ss in by.items():
        x = np.concatenate(ss)
        if len(x) < min_reports: continue
        home = np.bincount(x).argmax()
        if len(x) > max_reports: x = rng.choice(x, max_reports, replace=False)
        out.append((home, x))
    return out


def ci(h, rng, B=2000):
    h = np.asarray(h, float)
    bs = h[rng.integers(0, len(h), (B, len(h)))].mean(1)
    return float(h.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def main(ds, eta="200", gamma="0.1", seed=0):
    d = Data(ds); pi, D = d.prior_train, d.D
    fn = os.path.join(OUT, f"M_{ds}_rocap_e{eta}_g{gamma}.npy")
    Mr = np.load(fn).astype(float); Mr /= Mr.sum(1, keepdims=True)
    U = util(Mr, pi, D)
    mechs = {"ROCAP": Mr,
             "GEM": match(lambda e: graph_exponential(D, e), U, pi, D, 1e-5, 1.0)[1],
             "GEM+remap": match(lambda e: remap(graph_exponential(D, e), pi, D), U, pi, D, 1e-5, 1.0)[1]}
    if d.xy is not None:
        mechs["PL-proj+remap"] = match(lambda e: remap(planar_laplace(d.xy, e), pi, D), U, pi, D, 1e-5, 1.0, iters=18)[1]
    mechs["coin"] = match(lambda p: coin(D, pi, p), U, pi, D, 1e-4, 1.0, decreasing=False)[1]
    users = users_reports(d, rng=np.random.default_rng(seed))
    h_prior = int(pi.argmax())
    f = open(os.path.join(OUT, f"home_{ds}.jsonl"), "a")
    for name, M in mechs.items():
        r = np.random.default_rng(seed + 1)
        pooled = {200: [], 500: []}; em = {200: [], 500: []}; base = {200: [], 500: []}
        for home, x in users:
            o = sample_release(M, x, r)
            P = pi[:, None] * M[:, o]; P /= P.sum(0, keepdims=True) + 1e-300
            e1 = int(P.sum(1).argmax()); e2 = int(em_theta(M, o, pi).argmax())
            for rad in (200, 500):
                pooled[rad].append(D[e1, home] <= rad); em[rad].append(D[e2, home] <= rad)
                base[rad].append(D[h_prior, home] <= rad)
        br = np.random.default_rng(seed + 2)
        row = dict(dataset=ds, matched_to=f"eta{eta}_g{gamma}", mech=name, util=util(M, pi, D), users=len(users))
        for rad in (200, 500):
            row[f"pooled{rad}"] = ci(pooled[rad], br); row[f"em{rad}"] = ci(em[rad], br)
            row[f"prior{rad}"] = float(np.mean(base[rad]))
        f.write(json.dumps(row) + "\n"); f.flush()
        print(name, {k: v for k, v in row.items() if k.startswith(("pooled", "em", "prior"))}, flush=True)
    f.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
