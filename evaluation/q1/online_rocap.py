"""Online ROCAP against a filtering adversary.
The filtering adversary's prior for report t is its one-step predictive distribution
p_t = T^T a_{t-1}, which depends only on the public releases, so the user's device can
compute it too. At each report we solve the cap LP on p_t (restricted to the smallest set
S_t holding 1-delta of its mass, at most smax vertices; a true location outside S_t
reports through its nearest vertex in S_t), at cap max(gamma, kappa_t): by Proposition 2
no mechanism can do better at that step. We record the exact filtering posterior, its
worst 200 m ball mass, and the errors of the filtering and smoothing adversaries, and
compare with GEM and GEM+remap matched to the same mean distortion on the same trips.
Usage: python online_rocap.py <dataset> [n_trips] [gamma] [max_len]"""
import sys, os, json, time
import numpy as np
from core import Data
from capped import ball_patterns, capped_lp, kappa
from traj_attacks import forward_backward, bayes_err, attacker_T, sample_release
from mechanisms import graph_exponential
from run_snapshot import remap
from run_traj import match, util

ds = sys.argv[1]; ntr = int(sys.argv[2]) if len(sys.argv) > 2 else 20
gamma = float(sys.argv[3]) if len(sys.argv) > 3 else 0.2; L = int(sys.argv[4]) if len(sys.argv) > 4 else 30
eta, delta, smax = 200.0, 0.01, 300
d = Data(ds); D, pi = d.D, d.prior_train; N = len(pi); T = attacker_T(d); B = (D <= eta).astype(float)
rng = np.random.default_rng(1)
seqs = [np.asarray(s)[:L] for s in d.test_seqs]
seqs = [seqs[i] for i in rng.choice(len(seqs), size=min(ntr, len(seqs)), replace=False)]
OUT = os.path.join(os.path.dirname(__file__), "results")


def online_trip(s):
    a = None; E = []; rec = []
    for t, v in enumerate(s):
        p = pi if t == 0 else T.T @ a
        order = np.argsort(-p); k = min(int(np.searchsorted(np.cumsum(p[order]), 1 - delta)) + 1, smax, N)
        S = order[:k]; pS = p[S] / p[S].sum(); DS = D[np.ix_(S, S)]
        kap = kappa(DS, pS, eta); g = max(gamma, kap + 1e-6)
        pats = ball_patterns(DS, DS, eta, return_reps=True)[0]
        M, u = capped_lp(DS, pS, eta, g, pats, K=min(40, k), method="highs-ds")
        if M is None:                                  # numerical failure: release the prior median of S
            M = np.zeros((k, k)); M[:, int((DS @ pS).argmin())] = 1.0
        surr = np.argmin(D[:, S], axis=1); pos = {x: i for i, x in enumerate(S)}
        for x in S: surr[x] = pos[x]
        ol = rng.choice(k, p=M[surr[v]] / M[surr[v]].sum()); o = S[ol]
        e = M[surr, ol]; E.append(e)
        a = p * e; a /= a.sum()
        rec.append(dict(dist=float(D[v, o]), g=float(g), kap=float(kap), cov=bool(v in pos), k=int(k),
                        ball=float((B @ a).max()), succ=float(B[(B @ a).argmax(), v])))
    E = np.array(E)
    rec_f = bayes_err(forward_backward(T, pi, E, smooth=False), D, s)[0]
    rec_s = bayes_err(forward_backward(T, pi, E, smooth=True), D, s)[0]
    return rec, rec_f, rec_s


def static_eval(M, s):
    o = sample_release(M, s, rng); E = M[:, o].T
    A = forward_backward(T, pi, E, smooth=False)
    ball = (A @ B.T).max(1); succ = B[(A @ B.T).argmax(1), s]
    return D[s, o], ball, succ, bayes_err(A, D, s)[0], bayes_err(forward_backward(T, pi, E, smooth=True), D, s)[0]


t0 = time.time(); R = []
for i, s in enumerate(seqs):
    R.append(online_trip(s)); print(f"trip {i} len {len(s)} {time.time()-t0:.0f}s", flush=True)
recs = [r for tr in R for r in tr[0]]
U = float(np.mean([r["dist"] for r in recs]))
row = dict(ds=ds, mech="ROCAP-online", gamma=gamma, eta=eta, delta=delta, n_trips=len(seqs), steps=len(recs), U=U,
           ball_mean=float(np.mean([r["ball"] for r in recs])), over_g=float(np.mean([r["ball"] > r["g"] + 1e-6 for r in recs])),
           over_2g=float(np.mean([r["ball"] > 2 * gamma for r in recs])), frac_kappa=float(np.mean([r["kap"] > gamma for r in recs])),
           cover=float(np.mean([r["cov"] for r in recs])), succ200=float(np.mean([r["succ"] for r in recs])),
           filter=float(np.mean(np.concatenate([tr[1] for tr in R]))), smooth=float(np.mean(np.concatenate([tr[2] for tr in R]))),
           secs=time.time() - t0)
print(row, flush=True)
f = open(os.path.join(OUT, f"online_{ds}.jsonl"), "a"); f.write(json.dumps(row) + "\n")
# matched static baselines; distortion matched on the trips' own steps (mean over steps)
allv = np.concatenate(seqs); w = np.bincount(allv, minlength=N).astype(float); w /= w.sum()
for name, build in (("GEM", lambda e: graph_exponential(D, e)), ("GEM+remap", lambda e: remap(graph_exponential(D, e), pi, D))):
    e, M = match(build, U, w, D, 1e-5, 0.5)
    out = [static_eval(M, s) for s in seqs]
    cat = lambda j: np.concatenate([x[j] for x in out])
    row = dict(ds=ds, mech=name, gamma=gamma, param=e, n_trips=len(seqs), U=float(cat(0).mean()), ball_mean=float(cat(1).mean()),
               over_2g=float((cat(1) > 2 * gamma).mean()), succ200=float(cat(2).mean()), filter=float(cat(3).mean()), smooth=float(cat(4).mean()))
    print(row, flush=True); f.write(json.dumps(row) + "\n"); f.flush()
