"""Model-robust online ROCAP (Proposition 7) against a finite class of filtering adversaries.

Each adversary model m in the class (here: the first-order design model with kernel weight
lambda=0.05, the same chain with lambda=0.25, and a second-order chain) yields a one-step
predictive prior p^m_t over the current vertex, computable from the public releases alone.
The step LP keeps one set of cap rows per model,
    sum_x M(o|x) (W^m_x(h) - g^m_t P^m_x) <= 0   for all o, h, m,
with locations outside the release set S folded in exactly (as in online_exact.py) and
g^m_t = max(gamma, kappa(p^m_t)). The constant mechanism satisfies every row, so the LP is
always feasible; by Proposition 2 no mechanism can guarantee less than kappa(p^m_t) against
model m at that step. Because a Bayesian adversary that averages over the class has a filtering
posterior that is a convex combination of the per-model posteriors, it is capped at
max_m g^m_t as well. Distortion is minimised under the design model's predictive prior,
with the exact folded objective C_x(o) = sum_{v->x} p_v d(v,o).

The second-order adversary is filtered exactly over pair states (u,v) (first release included).
If a release has zero likelihood under its model it falls back to the first-order pair
predictive a_{t-1}(u) T(u,v); the number of such fallbacks is reported.

Rows written to results/onlinerob_<ds>.jsonl: ROCAP-online-robust, ROCAP-online (single
model, ablation), GEM, GEM+remap, GEM+adaptive-remap (all baselines matched to the robust
mechanism's distortion). Attacks: design, lambda=0.25, second-order (all in the class), and an
out-of-class second-order adversary with a different backoff (0.1 instead of 0.3).
Usage: python online_robust.py <dataset> [n_trips] [gamma] [max_len] [workers]"""
import sys, os, json, time
import multiprocessing as mp
import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from core import Data
from traj_attacks import forward_backward, bayes_err, attacker_T, sample_release, SecondOrder
from mechanisms import graph_exponential
from run_snapshot import remap
from run_traj import match

ds = sys.argv[1]; ntr = int(sys.argv[2]) if len(sys.argv) > 2 else 40
gamma = float(sys.argv[3]) if len(sys.argv) > 3 else 0.2; L = int(sys.argv[4]) if len(sys.argv) > 4 else 30
WORKERS = int(sys.argv[5]) if len(sys.argv) > 5 else 3
eta, delta, smax, Kn = 200.0, 0.01, 300, 40
d = Data(ds); D, pi = d.D, d.prior_train; N = len(pi)
T = attacker_T(d); Talt = attacker_T(d, lam=0.25)
T1emp = d.T.toarray() if sparse.issparse(d.T) else np.asarray(d.T, float)
B = (D <= eta).astype(np.float64)
rng0 = np.random.default_rng(1)
seqs = [np.asarray(s)[:L] for s in d.test_seqs]
seqs = [seqs[i] for i in rng0.choice(len(seqs), size=min(ntr, len(seqs)), replace=False)]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
SO = SecondOrder(d.train_seqs, d.T, N)                       # in the class (backoff 0.3)
SOx = SecondOrder(d.train_seqs, d.T, N, backoff=0.1)         # out of class
TINY = 1e-300


class SOFilter:
    """Exact online filter of a second-order adversary over pair states."""
    def __init__(self, so):
        self.so = so; self.b = None; self.a0 = None; self.t = 0; self.fallbacks = 0
        self.Ts = sparse.csr_matrix(T)  # first-order attacker chain for the fallback

    def predict_pairs(self, a1_prev):
        so = self.so
        if self.t == 0: return None
        if self.t == 1:
            q = self.a0[so.src] * T1emp[so.src, so.dst]
            if q.sum() <= TINY: q = self.a0[so.src] * T[so.src, so.dst]
            return q / q.sum()
        return so.T2.T @ self.b

    def predictive(self, a1_prev):
        """Vertex marginal of the one-step predictive distribution (pi at t=0)."""
        if self.t == 0: return pi.copy()
        q = self.predict_pairs(a1_prev); self._q = q
        return np.bincount(self.so.dst, weights=q, minlength=N)

    def update(self, e, a1_prev):
        so = self.so
        if self.t == 0:
            x = pi * e; self.a0 = x / x.sum(); post = self.a0
        else:
            q = self._q; x = q * e[so.dst]
            if x.sum() <= 1e-15:
                self.fallbacks += 1
                q = a1_prev[so.src] * T[so.src, so.dst]; x = q * e[so.dst]
                if x.sum() <= 1e-15:
                    x = np.ones(so.S) * e[so.dst]
            self.b = x / x.sum(); post = np.bincount(so.dst, weights=self.b, minlength=N)
        self.t += 1
        return post


def release_set(p):
    order = np.argsort(-p)
    k = min(int(np.searchsorted(np.cumsum(p[order]), 1 - delta)) + 1, smax, N)
    S = order[:k]
    surr = np.argmin(D[:, S], axis=1)
    surr[S] = np.arange(k)
    return S, surr


def step_lp(models, pobj, S, surr):
    """models: list of (p_m, g_m). Distortion-optimal M on S under the exact folded cap of
    every model. Returns (M, fell_back)."""
    k = len(S); idx = np.arange(N)
    Hobj = sparse.csr_matrix((pobj, (idx, surr)), shape=(N, k))
    C = np.asarray(Hobj.T @ D[:, S])                                       # C[x,o] = sum_{v->x} p_v d(v,o)
    PW = []
    for p, g in models:
        H = sparse.csr_matrix((p, (idx, surr)), shape=(N, k))
        PW.append((np.asarray(H.sum(0)).ravel(), np.asarray((H.T @ B.T).T), g))
    DS = D[np.ix_(S, S)]; med = int(C.sum(0).argmin())
    for full in (False, True):
        if full or k <= Kn:
            vv, oo = np.repeat(np.arange(k), k), np.tile(np.arange(k), k)
        else:
            nn = np.argsort(DS, axis=1)[:, :Kn]
            nn = np.where((nn == med).any(1)[:, None], nn, np.concatenate([nn[:, :-1], np.full((k, 1), med)], 1))
            vv, oo = np.repeat(np.arange(k), Kn), nn.ravel()
        nf = len(vv); c = C[vv, oo]
        A_eq = sparse.csr_matrix((np.ones(nf), (vv, np.arange(nf))), shape=(k, nf)); b_eq = np.ones(k)
        byo = {}
        for j, o in enumerate(oo): byo.setdefault(int(o), []).append(j)
        byo = {o: np.array(js) for o, js in byo.items()}
        rows = []
        for m, (P, W, g) in enumerate(PW):
            G0 = np.zeros((N, k))
            for o, js in byo.items():
                xs = vv[js]; G0[:, o] = (W[:, xs] - g * P[xs]).sum(1)
            rows += [(m, int(o), int(h)) for o in byo for h in np.argsort(-G0[:, o])[:4]]
        ok = False; ban = set()
        for it in range(120):
            ri, cj, va = [], [], []
            for r, (m, o, h) in enumerate(rows):
                js = byo.get(o)
                if js is None: continue
                P, W, g = PW[m]; xs = vv[js]
                ri.append(np.full(len(js), r)); cj.append(js); va.append(W[h, xs] - g * P[xs])
            A_ub = sparse.csr_matrix((np.concatenate(va), (np.concatenate(ri), np.concatenate(cj))), shape=(len(rows), nf))
            bnd = [(0, 0) if int(o) in ban else (0, None) for o in oo] if ban else (0, None)
            res = linprog(c, A_ub=A_ub, b_ub=np.zeros(len(rows)), A_eq=A_eq, b_eq=b_eq, bounds=bnd, method="highs-ds")
            if not res.success: break
            M = np.zeros((k, k)); M[vv, oo] = np.clip(res.x, 0, None)
            M[M < 1e-10] = 0.0; M /= M.sum(1, keepdims=True)                 # drop numerically-zero release probabilities
            have = set(rows); clean = True
            for m, (P, W, g) in enumerate(PW):
                q = P @ M; V = W @ M - g * q[None, :]
                live = q > 0
                # relative check: the normalised posterior ball mass must not exceed g by more than 1e-7
                bad = np.where(live & (V.max(0) > 1e-7 * np.maximum(q, 1e-300)))[0]
                for o in bad:
                    clean = False; added = False
                    for h in np.argsort(-V[:, o])[:8]:
                        if V[h, o] > 1e-9 and (m, int(o), int(h)) not in have: rows.append((m, int(o), int(h))); added = True
                    if not added and int(o) != med: ban.add(int(o))      # violation within LP tolerance: remove this release
            if clean: ok = True; break
        if ok: return M, False
    M = np.zeros((k, k)); M[:, med] = 1.0                                   # constant: every posterior = its prior
    return M, True


def online_trip(args):
    s, seed, robust = args
    rng = np.random.default_rng(seed)
    a1 = a2 = None; so = SOFilter(SO); E = []; rec = []
    for t, v in enumerate(s):
        p1 = pi if t == 0 else T.T @ a1
        p2 = pi if t == 0 else Talt.T @ a2
        p3 = so.predictive(a1)
        kap = [float((B @ p).max()) for p in (p1, p2, p3)]
        gs = [max(gamma, k_ + 1e-6) for k_ in kap]
        models = [(p1, gs[0]), (p2, gs[1]), (p3, gs[2])] if robust else [(p1, gs[0])]
        S, surr = release_set(np.mean([m[0] for m in models], 0))
        t0 = time.time(); M, fb = step_lp(models, p1, S, surr); dt = time.time() - t0
        ol = rng.choice(len(S), p=M[surr[v]]); o = S[ol]
        e = M[surr, ol]; E.append(e)
        a1n = p1 * e; a1n /= a1n.sum()
        a2n = p2 * e; a2n /= a2n.sum()
        a3 = so.update(e, a1 if a1 is not None else pi)
        a1, a2 = a1n, a2n
        balls = [float((B @ a).max()) for a in (a1, a2, a3)]
        rec.append(dict(dist=float(D[v, o]), g=gs, kap=kap, ball_dev=balls, k=len(S), secs=dt, fb=fb))
    return rec, np.array(E)


def adaptive_trip(s, G, rng):
    a = None; E = []; dist = []
    for t, v in enumerate(s):
        p = pi if t == 0 else T.T @ a
        S, _ = release_set(p); pS = p[S]
        r = (D[np.ix_(S, S)] @ (pS[:, None] * G[S, :])).argmin(0)
        o = rng.choice(N, p=G[v]); ro = r[o]
        e = G[:, r == ro].sum(1); E.append(e)
        a = p * e; a /= a.sum(); dist.append(D[v, S[ro]])
    return np.array(dist), np.array(E)


def so_attack(so_model, E, A):
    f = SOFilter(so_model); out = np.zeros((len(E), N))
    for t in range(len(E)):
        f.predictive(A[t - 1] if t else pi)
        out[t] = f.update(E[t], A[t - 1] if t else pi)
    return out, f.fallbacks


def attack(E, s):
    A = forward_backward(T, pi, E, smooth=False)
    As = forward_backward(T, pi, E, smooth=True)
    Aa = forward_backward(Talt, pi, E, smooth=False)
    A3, fb3 = so_attack(SO, E, A)
    Ax, fbx = so_attack(SOx, E, A)
    bl = lambda X: (X @ B.T).max(1)
    return dict(ball=bl(A), succ=B[(A @ B.T).argmax(1), s], ball_alt=bl(Aa), ball_so=bl(A3), ball_sox=bl(Ax),
                so_fb=fb3, sox_fb=fbx, filt=bayes_err(A, D, s)[0], smooth=bayes_err(As, D, s)[0])


def summarise(name, dists, atts, extra=None):
    cat = lambda key: np.concatenate([x[key] for x in atts])
    nrep = sum(len(x["ball"]) for x in atts)
    row = dict(ds=ds, mech=name, gamma=gamma, n_trips=len(atts), n_reports=nrep, U=float(np.mean(np.concatenate(dists))),
               ball_mean=float(cat("ball").mean()), over_2g=float((cat("ball") > 2 * gamma).mean()),
               over_2g_alt=float((cat("ball_alt") > 2 * gamma).mean()),
               over_2g_so=float((cat("ball_so") > 2 * gamma).mean()), over_2g_sox=float((cat("ball_sox") > 2 * gamma).mean()),
               so_fallback=float(sum(x["so_fb"] for x in atts) / nrep), sox_fallback=float(sum(x["sox_fb"] for x in atts) / nrep),
               succ200=float(cat("succ").mean()), filter=float(cat("filt").mean()), smooth=float(cat("smooth").mean()),
               per_trip_over2g=[float(np.mean(x["ball"] > 2 * gamma)) for x in atts],
               per_trip_over2g_so=[float(np.mean(x["ball_so"] > 2 * gamma)) for x in atts],
               per_trip_smooth=[float(np.mean(x["smooth"])) for x in atts])
    if extra: row.update(extra)
    return row


def online_row(name, R):
    recs = [r for tr in R for r in tr[0]]
    atts = [attack(E, s) for (_, E), s in zip(R, seqs)]
    G = np.array([r["g"] for r in recs]); Bd = np.array([r["ball_dev"] for r in recs]); sec = np.array([r["secs"] for r in recs])
    nm = G.shape[1]
    extra = dict(frac_g_eq_gamma=float(np.mean(G[:, 0] <= gamma + 1e-5)), g_median=float(np.median(G[:, 0])),
                 g_p90=float(np.quantile(G[:, 0], 0.9)),
                 frac_all_eq_gamma=float(np.mean((G <= gamma + 1e-5).all(1))),
                 g_max_p90=float(np.quantile(G.max(1), 0.9)),
                 max_viol=[float((Bd[:, m] - G[:, m]).max()) for m in range(3)] if nm == 3 else [float((Bd[:, 0] - G[:, 0]).max())],
                 fallback_lp=float(np.mean([r["fb"] for r in recs])),
                 k_mean=float(np.mean([r["k"] for r in recs])), secs_median=float(np.median(sec)), secs_p95=float(np.quantile(sec, 0.95)),
                 secs_max=float(sec.max()))
    row = summarise(name, [np.array([r["dist"] for r in tr[0]]) for tr in R], atts, extra)
    row["per_trip_U"] = [float(np.mean([r["dist"] for r in tr[0]])) for tr in R]
    return row


if __name__ == "__main__":
    t0 = time.time(); f = open(os.path.join(OUT, f"onlinerob_{ds}_{gamma}.jsonl"), "w")
    ctx = mp.get_context("fork")
    def emit(row):
        print({k: v for k, v in row.items() if not k.startswith("per_")}, flush=True); f.write(json.dumps(row) + "\n"); f.flush()
    with ctx.Pool(WORKERS) as pool:
        Rr = pool.map(online_trip, [(s, 1000 + i, True) for i, s in enumerate(seqs)])
        print(f"robust done {time.time()-t0:.0f}s", flush=True)
        Rs = pool.map(online_trip, [(s, 1000 + i, False) for i, s in enumerate(seqs)])
        print(f"single done {time.time()-t0:.0f}s", flush=True)
    rob = online_row("ROCAP-online-robust", Rr); rob["secs"] = time.time() - t0; emit(rob)
    emit(online_row("ROCAP-online", Rs))
    U = rob["U"]
    allv = np.concatenate(seqs); w = np.bincount(allv, minlength=N).astype(float); w /= w.sum()
    for name, build in (("GEM", lambda e: graph_exponential(D, e)), ("GEM+remap", lambda e: remap(graph_exponential(D, e), pi, D))):
        e, M = match(build, U, w, D, 1e-5, 0.5)
        rr = np.random.default_rng(11); dists, at = [], []
        for s in seqs:
            o = sample_release(M, s, rr); dists.append(D[s, o]); at.append(attack(M[:, o].T, s))
        emit(summarise(name, dists, at, dict(param=e)))

    def run_adaptive(eps, sub=None):
        G = graph_exponential(D, eps); rr = np.random.default_rng(13)
        return [adaptive_trip(s, G, rr) for s in (seqs if sub is None else seqs[:sub])]
    lo, hi = 1e-5, 0.5
    for _ in range(14):
        mid = np.sqrt(lo * hi); u = np.mean(np.concatenate([x[0] for x in run_adaptive(mid)]))
        if u > U: lo = mid
        else: hi = mid
    eps = np.sqrt(lo * hi); res = run_adaptive(eps)
    at = [attack(E, s) for (_, E), s in zip(res, seqs)]
    emit(summarise("GEM+adaptive-remap", [x[0] for x in res], at, dict(param=eps, secs=time.time() - t0)))
    f.close()
