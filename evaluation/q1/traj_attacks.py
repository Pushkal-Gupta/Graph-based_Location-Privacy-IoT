"""Trajectory adversaries against a per-report mechanism M (rows: true node, cols: release).

All adversaries know M, the training prior pi and a Markov mobility model learnt on the
TRAINING split. Each returns, for every time step, a posterior over the true node; the
location estimate is the Bayes estimate under shortest-path loss (posterior graph median).

  filter    causal forward recursion            P(x_t | o_1..o_t)
  smooth    forward-backward                     P(x_t | o_1..o_T)
  viterbi   MAP path (joint), scored per step
  smooth2   forward-backward on a second-order chain over directed edge states (x_{t-1},x_t)

Also: Markov-order test (held-out log-likelihood of 1st vs 2nd order).
"""
import numpy as np
from scipy import sparse

EPS = 1e-300


def sample_release(M, seq, rng):
    cdf = np.cumsum(M[seq], axis=1)
    u = rng.random((len(seq), 1))
    return (cdf < u).sum(1).clip(max=M.shape[1] - 1)


def forward_backward(T, pi, E, smooth=True, collapse=None):
    """T (N,N) row-stochastic (dense or sparse), pi (N,), E (L,N) emission likelihoods.
    Returns (L,N) filtering or smoothing posteriors."""
    L, N = E.shape
    a = np.empty((L, N)); c = np.empty(L)
    x = pi * E[0]; c[0] = x.sum() + EPS; a[0] = x / c[0]
    for t in range(1, L):
        x = (T.T @ a[t - 1]) * E[t]; c[t] = x.sum() + EPS; a[t] = x / c[t]
    if collapse is not None:
        collapse.append(bool((c <= 2 * EPS).any()))
    if not smooth:
        return a
    b = np.ones(N); post = np.empty((L, N)); post[-1] = a[-1]
    for t in range(L - 2, -1, -1):
        b = T @ (E[t + 1] * b); b /= b.sum() + EPS
        p = a[t] * b; post[t] = p / (p.sum() + EPS)
    return post


def viterbi(logT, logpi, logE):
    """logT dense (N,N). Returns MAP state path."""
    L, N = logE.shape
    d = logpi + logE[0]; bp = np.empty((L, N), dtype=np.int32)
    for t in range(1, L):
        s = d[:, None] + logT
        bp[t] = s.argmax(0); d = s.max(0) + logE[t]
    path = np.empty(L, dtype=int); path[-1] = int(d.argmax())
    for t in range(L - 1, 0, -1):
        path[t - 1] = bp[t, path[t]]
    return path


def bayes_err(post, D, true):
    """Expected-loss-optimal estimate per row and its realised error."""
    h = (post @ D).argmin(1)
    return D[h, true], h


class SecondOrder:
    """Second-order chain on directed 'edge' states (u,v) with u->v observed in training
    (plus self-loops (v,v)), with backoff to first order for unseen contexts."""

    def __init__(self, train_seqs, T1, N, backoff=0.3):
        pairs = {}
        trip = {}
        for s in train_seqs:
            s = np.asarray(s)
            for a, b in zip(s[:-1], s[1:]):
                pairs[(a, b)] = pairs.get((a, b), 0) + 1
            for a, b, c in zip(s[:-2], s[1:-1], s[2:]):
                trip[(a, b, c)] = trip.get((a, b, c), 0) + 1
        for v in range(N):
            pairs.setdefault((v, v), 1)
        self.states = list(pairs.keys())
        self.sid = {p: i for i, p in enumerate(self.states)}
        self.src = np.array([p[0] for p in self.states]); self.dst = np.array([p[1] for p in self.states])
        S = len(self.states); self.S = S; self.N = N
        # transitions (u,v)->(v,w): mix of trigram counts and first-order T1[v,w] restricted to states (v,w)
        out_by_v = [[] for _ in range(N)]
        for i, (u, v) in enumerate(self.states):
            out_by_v[u].append(i)
        rows, cols, vals = [], [], []
        T1d = T1.toarray() if sparse.issparse(T1) else T1
        tri_ctx = {}
        for (a, b, c), n in trip.items():
            tri_ctx.setdefault((a, b), {})[c] = n
        for i, (u, v) in enumerate(self.states):
            nxt = out_by_v[v]
            ws = self.dst[nxt]
            p1 = T1d[v, ws]; p1 = p1 / p1.sum() if p1.sum() > 0 else np.full(len(ws), 1 / len(ws))
            ctx = tri_ctx.get((u, v))
            if ctx:
                cnt = np.array([ctx.get(w, 0) for w in ws], float)
                tot = cnt.sum()
                p = (1 - backoff) * cnt / tot + backoff * p1 if tot > 0 else p1
            else:
                p = p1
            rows += [i] * len(nxt); cols += nxt; vals += list(p)
        self.T2 = sparse.csr_matrix((vals, (rows, cols)), shape=(S, S))

    def init_dist(self, pi, T1):
        """P(x_0=u, x_1=v) approximated by pi_u * T1[u,v] on the state set."""
        T1d = T1.toarray() if sparse.issparse(T1) else T1
        p = pi[self.src] * T1d[self.src, self.dst]
        return p / p.sum()

    def smooth(self, p0, E):
        """E (L,N) node likelihoods; state likelihood = E[:, dst]. Returns node posteriors (L,N)
        for steps 1..L-1 (step 0 marginal taken from src)."""
        Es = E[:, self.dst]
        flag = []
        post_s = forward_backward(self.T2, p0, Es[1:], smooth=True, collapse=flag)   # states at steps 1..L-1
        if flag[0]:
            return None          # observations impossible under the 2nd-order model
        L = E.shape[0]; out = np.zeros((L, self.N))
        for t in range(1, L):
            np.add.at(out[t], self.dst, post_s[t - 1])
        np.add.at(out[0], self.src, post_s[0])
        return out

    def loglik(self, seqs, pi, T1):
        T1d = T1.toarray() if sparse.issparse(T1) else T1
        ll, n = 0.0, 0
        for s in seqs:
            for a, b, c in zip(s[:-2], s[1:-1], s[2:]):
                i, j = self.sid.get((a, b)), self.sid.get((b, c))
                p = self.T2[i, j] if (i is not None and j is not None) else 0.0
                p = p if p > 0 else 0.1 * T1d[b, c] + 1e-12
                ll += np.log(p); n += 1
        return ll / max(n, 1)


def first_order_loglik(seqs, T1):
    T1d = T1.toarray() if sparse.issparse(T1) else T1
    ll, n = 0.0, 0
    for s in seqs:
        for b, c in zip(s[1:-1], s[2:]):
            ll += np.log(T1d[b, c] + 1e-12); n += 1
    return ll / max(n, 1)


_TATT = {}


def attacker_T(data, lam=0.05):
    """Attacker's transition model: the empirical T mixed with a distance kernel
    exp(-d/l) (l = mean observed non-self step), so that moves never seen in training
    keep non-zero probability. Without it, sparse taxi traces make smoothing collapse."""
    key = (id(data), lam)
    if key not in _TATT:
        T = data.T.toarray() if hasattr(data.T, "toarray") else np.asarray(data.T, float)
        steps = [data.D[a, b] for s in data.train_seqs[:20000] for a, b in zip(s[:-1], s[1:]) if a != b]
        ell = float(np.mean(steps)) if steps else 500.0
        K = np.exp(-data.D / ell); K /= K.sum(1, keepdims=True)
        _TATT[key] = (1 - lam) * T + lam * K
    return _TATT[key]


def evaluate_trajectories(M, data, seqs, rng, attacks=("filter", "smooth", "viterbi"),
                          so=None, max_len=60, viterbi_trips=60):
    """Mean adversary error per attack over all steps of the given test trips, plus the
    prior-only (no-release) error for each step's true node, for advantage."""
    D, pi, T = data.D, data.prior_train, attacker_T(data)
    logT = np.log(T + 1e-300); logpi = np.log(pi + 1e-300)
    err0_global = float(pi @ D[(D @ pi).argmin()])   # placeholder; per-step prior error below
    res = {a: [] for a in attacks}; util = []; prior_err = []
    h0 = int((D @ pi).argmin()); n_fallback = 0
    for i, s in enumerate(seqs):
        s = np.asarray(s)[:max_len]
        o = sample_release(M, s, rng)
        E = M[:, o].T                                   # (L,N) likelihoods
        util.append(D[s, o]); prior_err.append(D[h0, s])
        if "filter" in attacks:
            res["filter"].append(bayes_err(forward_backward(T, pi, E, smooth=False), D, s)[0])
        if "smooth" in attacks:
            res["smooth"].append(bayes_err(forward_backward(T, pi, E, smooth=True), D, s)[0])
        if "viterbi" in attacks and i < viterbi_trips:
            res["viterbi"].append(D[viterbi(logT, logpi, np.log(E + 1e-300)), s])
        if "smooth2" in attacks and so is not None:
            P2 = so.smooth(so.init_dist(pi, T), E)
            if P2 is None:       # model failure detected via zero likelihood: attacker falls back to 1st order
                P2 = forward_backward(T, pi, E, smooth=True); n_fallback += 1
            res["smooth2"].append(bayes_err(P2, D, s)[0])
    out = {a: float(np.concatenate(v).mean()) for a, v in res.items()}
    out["util"] = float(np.concatenate(util).mean()); out["prior_err"] = float(np.concatenate(prior_err).mean())
    out["smooth2_fallback"] = n_fallback / max(len(seqs), 1)
    return out
