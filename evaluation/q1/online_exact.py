"""Online ROCAP with an exact per-step guarantee (Proposition 6), adaptive baselines and
mismatched adversaries.

Per report t the filtering adversary's predictive prior is p_t = T^T a_{t-1}. For speed the
release set is the smallest set S holding 1-delta of p_t (at most smax vertices); a location
outside S uses the row of its nearest vertex in S. Unlike the earlier implementation, the LP
accounts for those locations exactly: sender x in S carries weight P_x = sum_{v->x} p_v and
ball weight W_x(h) = sum_{v->x} p_v 1[d(v,h)<=eta], so the cap row for (o,h) is
    sum_x M(o|x) (W_x(h) - g P_x) <= 0,
which is linear in M and is the cap under the full p_t (rows generated until no guess h in V
violates it). The cap level is g_t = max(gamma, kappa(p_t)), with kappa computed on the full
graph; by Proposition 2 nothing smaller is achievable at that step. The truncation therefore
costs distortion, not privacy.

Baselines at the same mean distortion: static GEM and GEM+remap (design prior), and adaptive
GEM+remap, which remaps each GEM release to the median of the filtering posterior under p_t
(i.e. it uses the same history-dependent prior as online ROCAP).

Mismatch: the releases of every mechanism are also attacked by (i) a filtering adversary whose
transition model mixes a different distance kernel (lambda=0.25) and (ii) a second-order
filtering adversary. The device's mechanism assumes the first-order lambda=0.05 model.
Usage: python online_exact.py <dataset> [n_trips] [gamma] [max_len]"""
import sys, os, json, time
import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from core import Data
from traj_attacks import forward_backward, bayes_err, attacker_T, sample_release, SecondOrder
from mechanisms import graph_exponential
from run_snapshot import remap
from run_traj import match

ds = sys.argv[1]; ntr = int(sys.argv[2]) if len(sys.argv) > 2 else 20
gamma = float(sys.argv[3]) if len(sys.argv) > 3 else 0.2; L = int(sys.argv[4]) if len(sys.argv) > 4 else 30
eta, delta, smax, Kn = 200.0, 0.01, 300, 40
d = Data(ds); D, pi = d.D, d.prior_train; N = len(pi)
T = attacker_T(d); Talt = attacker_T(d, lam=0.25)
B = (D <= eta).astype(np.float64)
rng0 = np.random.default_rng(1)
seqs = [np.asarray(s)[:L] for s in d.test_seqs]
seqs = [seqs[i] for i in rng0.choice(len(seqs), size=min(ntr, len(seqs)), replace=False)]
OUT = os.path.join(os.path.dirname(__file__), "results")
SO = SecondOrder(d.train_seqs, d.T, N)
p0_so = SO.init_dist(pi, d.T)


def release_set(p):
    order = np.argsort(-p)
    k = min(int(np.searchsorted(np.cumsum(p[order]), 1 - delta)) + 1, smax, N)
    S = order[:k]
    surr = np.argmin(D[:, S], axis=1)
    surr[S] = np.arange(k)
    return S, surr


def step_lp(p, S, surr, g):
    """Distortion-optimal M on S under the exact cap for the full prior p. Returns M (k x k)."""
    k = len(S)
    H1 = sparse.csr_matrix((p, (np.arange(N), surr)), shape=(N, k))      # v -> x, weighted by p_v
    P = np.asarray(H1.sum(0)).ravel()
    W = np.asarray((H1.T @ B.T).T)                                         # (N guesses, k senders)
    C = np.asarray(H1.T @ D[:, S])                                         # (k, k) expected distortion
    DS = D[np.ix_(S, S)]
    for full in (False, True):
        if full or k <= Kn:
            vv, oo = np.repeat(np.arange(k), k), np.tile(np.arange(k), k)
        else:
            nn = np.argsort(DS, axis=1)[:, :Kn]
            med = int(C.sum(0).argmin())                                    # prior median: keeps the constant mechanism feasible
            nn = np.where((nn == med).any(1)[:, None], nn, np.concatenate([nn[:, :-1], np.full((k, 1), med)], 1))
            vv, oo = np.repeat(np.arange(k), Kn), nn.ravel()
        nf = len(vv); c = C[vv, oo]
        A_eq = sparse.csr_matrix((np.ones(nf), (vv, np.arange(nf))), shape=(k, nf)); b_eq = np.ones(k)
        byo = {}
        for j, o in enumerate(oo): byo.setdefault(int(o), []).append(j)
        byo = {o: np.array(js) for o, js in byo.items()}
        G0 = np.zeros((N, k))                                              # seed: worst guesses for a uniform mix of each output's senders
        for o, js in byo.items():
            xs = vv[js]; G0[:, o] = (W[:, xs] - g * P[xs]).sum(1)
        rows = [(int(o), int(h)) for o in byo for h in np.argsort(-G0[:, o])[:4]]
        ok = False
        for it in range(60):
            if rows:
                ro = np.array([r[0] for r in rows]); rh = np.array([r[1] for r in rows])
                # coefficient for var j=(x,o) in row (o',h): [o==o'] (W[h,x]-g P_x)
                ri, cj, va = [], [], []
                for r, (o, h) in enumerate(rows):
                    js = byo.get(o, np.zeros(0, int))
                    if len(js) == 0: continue
                    xs = vv[js]; a = W[h, xs] - g * P[xs]
                    ri.append(np.full(len(js), r)); cj.append(js); va.append(a)
                A_ub = sparse.csr_matrix((np.concatenate(va), (np.concatenate(ri), np.concatenate(cj))), shape=(len(rows), nf))
                res = linprog(c, A_ub=A_ub, b_ub=np.zeros(len(rows)), A_eq=A_eq, b_eq=b_eq, bounds=(0, None), method="highs-ds")
            else:
                res = linprog(c, A_eq=A_eq, b_eq=b_eq, bounds=(0, None), method="highs-ds")
            if not res.success: break
            M = np.zeros((k, k)); M[vv, oo] = np.clip(res.x, 0, None); M /= M.sum(1, keepdims=True)
            num = W @ M; den = P @ M                                       # (N, k), (k,)
            V = num - g * den[None, :]
            live = den > 1e-12
            viol = np.where(live & (V.max(0) > 1e-9))[0]
            if len(viol) == 0: ok = True; break
            have = set(rows)
            for o in viol:
                for h in np.argsort(-V[:, o])[:8]:
                    if V[h, o] > 1e-9 and (int(o), int(h)) not in have: rows.append((int(o), int(h)))
        if ok: return M
    M = np.zeros((k, k)); M[:, int(C.sum(0).argmin())] = 1.0                 # constant: posterior = p, cap holds
    return M


def online_trip(s, rng):
    a = None; E = []; rec = []
    for t, v in enumerate(s):
        p = pi if t == 0 else T.T @ a
        S, surr = release_set(p)
        kap = float((B @ p).max()); g = max(gamma, kap + 1e-6)
        M = step_lp(p, S, surr, g)
        ol = rng.choice(len(S), p=M[surr[v]]); o = S[ol]
        e = M[surr, ol]; E.append(e)
        a = p * e; a /= a.sum()
        ball = B @ a
        rec.append(dict(dist=float(D[v, o]), g=g, kap=kap, k=len(S), ball=float(ball.max()), succ=float(B[ball.argmax(), v])))
    return rec, np.array(E)


def adaptive_trip(s, eps, rng, G=None):
    G = graph_exponential(D, eps) if G is None else G
    a = None; E = []; dist = []
    for t, v in enumerate(s):
        p = pi if t == 0 else T.T @ a
        S, _ = release_set(p); pS = p[S]
        r = (D[np.ix_(S, S)] @ (pS[:, None] * G[S, :])).argmin(0)           # remap target (index in S) per GEM output
        o = rng.choice(N, p=G[v]); ro = r[o]
        e = G[:, r == ro].sum(1); E.append(e)
        a = p * e; a /= a.sum(); dist.append(D[v, S[ro]])
    return np.array(dist), np.array(E)


def attack(E, s):
    """Filtering posteriors of the design adversary, the lambda-mismatched one and the
    second-order one; returns per-step max ball mass and filtering/smoothing errors."""
    A = forward_backward(T, pi, E, smooth=False)
    As = forward_backward(T, pi, E, smooth=True)
    Aa = forward_backward(Talt, pi, E, smooth=False)
    out = dict(ball=(A @ B.T).max(1), succ=B[(A @ B.T).argmax(1), s], ball_alt=(Aa @ B.T).max(1),
               filt=bayes_err(A, D, s)[0], smooth=bayes_err(As, D, s)[0])
    if len(s) >= 2:
        flag = []
        Ps = forward_backward(SO.T2, p0_so, E[1:, SO.dst], smooth=False, collapse=flag)
        if not flag or not flag[0]:
            A2 = np.zeros((len(s), N)); A2[0] = A[0]
            for t in range(1, len(s)): np.add.at(A2[t], SO.dst, Ps[t - 1])
            out["ball_so"] = (A2 @ B.T).max(1)
    out.setdefault("ball_so", np.full(len(s), np.nan))
    return out


def summarise(name, dists, atts, extra=None):
    cat = lambda key: np.concatenate([x[key] for x in atts])
    per_trip = np.array([np.mean(x["ball"] > 2 * gamma) for x in atts])
    row = dict(ds=ds, mech=name, gamma=gamma, n_trips=len(atts), U=float(np.mean(np.concatenate(dists))),
               ball_mean=float(cat("ball").mean()), over_2g=float((cat("ball") > 2 * gamma).mean()),
               over_2g_alt=float((cat("ball_alt") > 2 * gamma).mean()),
               over_2g_so=float(np.nanmean(cat("ball_so") > 2 * gamma)), so_ok=float(np.mean(~np.isnan(cat("ball_so")))),
               succ200=float(cat("succ").mean()), filter=float(cat("filt").mean()), smooth=float(cat("smooth").mean()),
               per_trip_over2g=per_trip.tolist())
    if extra: row.update(extra)
    return row


t0 = time.time(); f = open(os.path.join(OUT, f"onlinex_{ds}.jsonl"), "a")
rng = np.random.default_rng(7)
R = []
for i, s in enumerate(seqs):
    R.append(online_trip(s, rng)); print(f"trip {i} len {len(s)} {time.time()-t0:.0f}s", flush=True)
recs = [r for tr in R for r in tr[0]]
atts = [attack(E, s) for (_, E), s in zip(R, seqs)]
U = float(np.mean([r["dist"] for r in recs]))
gs = np.array([r["g"] for r in recs]); balls = np.array([r["ball"] for r in recs])
row = summarise("ROCAP-online-exact", [np.array([r["dist"] for r in tr[0]]) for tr in R], atts,
                dict(frac_g_eq_gamma=float(np.mean(gs <= gamma + 1e-5)), g_median=float(np.median(gs)),
                     g_p90=float(np.quantile(gs, 0.9)), max_viol=float((balls - gs).max()),
                     over_g=float(np.mean(balls > gs + 1e-6)), k_mean=float(np.mean([r["k"] for r in recs])),
                     secs=time.time() - t0))
row["per_trip_U"] = [float(np.mean([r["dist"] for r in tr[0]])) for tr in R]
print({k: v for k, v in row.items() if not k.startswith("per_")}, flush=True); f.write(json.dumps(row) + "\n"); f.flush()

allv = np.concatenate(seqs); w = np.bincount(allv, minlength=N).astype(float); w /= w.sum()
for name, build in (("GEM", lambda e: graph_exponential(D, e)), ("GEM+remap", lambda e: remap(graph_exponential(D, e), pi, D))):
    e, M = match(build, U, w, D, 1e-5, 0.5)
    rr = np.random.default_rng(11); dists, at = [], []
    for s in seqs:
        o = sample_release(M, s, rr); dists.append(D[s, o]); at.append(attack(M[:, o].T, s))
    row = summarise(name, dists, at, dict(param=e)); print({k: v for k, v in row.items() if not k.startswith("per_")}, flush=True)
    f.write(json.dumps(row) + "\n"); f.flush()

# adaptive GEM+remap, matched by bisection on eps (common random numbers)
def run_adaptive(eps, sub=None):
    G = graph_exponential(D, eps); rr = np.random.default_rng(13); out = []
    for s in (seqs if sub is None else seqs[:sub]):
        out.append(adaptive_trip(s, eps, rr, G))
    return out
lo, hi = 1e-5, 0.5
for _ in range(12):
    mid = np.sqrt(lo * hi); u = np.mean(np.concatenate([x[0] for x in run_adaptive(mid, sub=20)]))
    if u > U: lo = mid
    else: hi = mid
eps = np.sqrt(lo * hi); res = run_adaptive(eps)
at = [attack(E, s) for (_, E), s in zip(res, seqs)]
row = summarise("GEM+adaptive-remap", [x[0] for x in res], at, dict(param=eps, secs=time.time() - t0))
print({k: v for k, v in row.items() if not k.startswith("per_")}, flush=True); f.write(json.dumps(row) + "\n"); f.close()
