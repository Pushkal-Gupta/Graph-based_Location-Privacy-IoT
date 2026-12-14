"""Design ROCAP on a differentially private prior and measure what the cap becomes
under the true design prior and under the test prior.
User-level DP: each training user contributes the normalised histogram of its training
reports (L1 sensitivity 1 under add/remove of a user), Laplace(1/eps) noise per vertex,
negatives clipped to zero, floor 1e-9, renormalised (post-processing).
Also reports the empirical prior-ratio spread rho between design and test priors.
Usage: python dp_prior.py <dataset> [eta] [gammas...]"""
import sys, os, json, time
import numpy as np
from core import Data
from capped import ball_patterns, capped_lp_cg, worst_cap, kappa
from optgeo import disclosure, util, OUT

ds = sys.argv[1]; eta = float(sys.argv[2]) if len(sys.argv) > 2 else 200.0
gammas = [float(g) for g in sys.argv[3:]] or [0.2, 0.1]
d = Data(ds); D, pt, pe = d.D, d.prior_train, d.prior_test; n = len(pt)
out = open(os.path.join(OUT, f"dpprior_{ds}.jsonl"), "a")


def rho_cover(p_design, p_true, X):
    """smallest rho with p_true-mass X of vertices having r=p_true/p_design within a ratio rho^2."""
    r = np.log(p_true / p_design); o = np.argsort(r); w = np.cumsum(p_true[o]) / p_true.sum()
    lo = r[o][np.searchsorted(w, (1 - X) / 2)]; hi = r[o][min(np.searchsorted(w, (1 + X) / 2), n - 1)]
    return float(np.exp((hi - lo) / 2))


for X in (0.5, 0.9, 0.99):
    print(ds, f"rho covering {X:.0%} of test mass (train->test): {rho_cover(pt, pe, X):.2f}", flush=True)
out.write(json.dumps(dict(ds=ds, kind="rho", **{f"rho{int(X*100)}": rho_cover(pt, pe, X) for X in (0.5, 0.9, 0.99)})) + "\n")

users = {}
for s, u in zip(d.train_seqs, d.train_users):
    users.setdefault(u, []).append(s)
H = np.zeros(n)
for u, ss in users.items():
    h = np.bincount(np.concatenate(ss), minlength=n).astype(float); H += h / h.sum()
pats = ball_patterns(D, D, eta, return_reps=True)
rng = np.random.default_rng(0)
for eps, lam in [(None, 0.0), (None, 0.02), (10.0, 0.0), (10.0, 0.02), (1.0, 0.02)]:
    Hn = H if eps is None else np.clip(H + rng.laplace(scale=1.0 / eps, size=n), 0, None)
    pd = Hn + 1e-9; pd /= pd.sum(); pd = (1 - lam) * pd + lam / n
    for gamma in gammas:
        kd = kappa(D, pd, eta)
        if gamma < kd:
            print(ds, eps, gamma, f"infeasible on design prior (kappa={kd:.3f})"); continue
        t = time.time()
        M, u, lb, rnd, nv = capped_lp_cg(D, pd, eta, gamma, *pats, K=40)
        if M is None: print(ds, eps, gamma, "solve failed"); continue
        ts = (gamma, 2 * gamma)
        row = dict(ds=ds, kind="dp", eps=eps, lam=lam, n_users=len(users), eta=eta, gamma=gamma, kappa_design=kd,
                   kappa_true=kappa(D, pt, eta), U_true=util(M, pt, D), gap=(u - lb) / u, secs=time.time() - t,
                   l1_prior=float(np.abs(pd - pt).sum()), rho90=rho_cover(pd, pt, 0.9),
                   design=disclosure(M, pd, pd, D, eta, ts), true=disclosure(M, pt, pt, D, eta, ts),
                   test=disclosure(M, pt, pe, D, eta, ts))
        print(ds, eps, lam, gamma, f"U={row['U_true']:.0f} worst(true)={row['true']['worst']:.3f} tail2g(true)={row['true'][f'tail{2*gamma}']:.3f} tail2g(test)={row['test'][f'tail{2*gamma}']:.3f} L1={row['l1_prior']:.2f}", flush=True)
        out.write(json.dumps(row) + "\n"); out.flush()
