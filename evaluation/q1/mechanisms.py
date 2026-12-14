"""
Whole-graph obfuscation mechanisms as dense row-stochastic matrices M[v, o].

Every mechanism is a concrete, named algorithm (R2: "DP" and "k-anonymity" are
notions, not mechanisms):

  planar_laplace(eps)      Andres et al. CCS'13: planar Laplace noise, then
                           projection to the nearest road node (post-processing).
  graph_exponential(eps)   Exponential mechanism over the road graph metric,
                           M(o|v) ∝ exp(-eps d_G(v,o)/2); satisfies eps-GeoGI
                           (Takagi et al., IEICE'23), up to their output
                           post-processing.
  kcloak(k)                Casper-style spatial k-cloaking (Mokbel et al.
                           VLDB'06): adaptive quadtree cells merged until they
                           hold >= k expected users; release the cell's
                           representative node (deterministic generalisation).
  mirage(dmax, part)       Per-region Bayes-optimal LP (Shokri et al. CCS'12 on
                           the road metric), hard partition.
  rp_mirage(dmax, parts)   NEW: uniform mixture over K independently drawn
                           random partitions; a fresh partition per report.
"""
import numpy as np
from scipy.optimize import linprog
from scipy.spatial import cKDTree


# ----------------------------------------------------------------------------
# Baselines
# ----------------------------------------------------------------------------
def graph_exponential(D, eps):
    L = -0.5 * eps * D
    L -= L.max(1, keepdims=True)
    W = np.exp(L)
    return W / W.sum(1, keepdims=True)


def planar_laplace(xy, eps, samples=4000, seed=0):
    """Monte-Carlo estimate of P(nearest node = o | v) under planar Laplace
    noise with density ∝ exp(-eps ||z - x_v||). Radius ~ Gamma(2, 1/eps)."""
    rng = np.random.default_rng(seed)
    N = len(xy); tree = cKDTree(xy)
    M = np.zeros((N, N))
    for v in range(N):
        r = rng.gamma(2.0, 1.0 / eps, samples)
        th = rng.uniform(0, 2 * np.pi, samples)
        pts = xy[v] + np.c_[r * np.cos(th), r * np.sin(th)]
        _, o = tree.query(pts)
        M[v] = np.bincount(o, minlength=N) / samples
    return M


def kcloak(xy, prior, k_users, n_users, min_cell=50.0):
    """Casper-style adaptive quadtree cloaking. A cell is split while every
    child would still contain >= k expected users (prior mass * n_users).
    Each node is released as the node nearest its leaf cell's prior-weighted
    centroid. Returns (M, cell_of_node)."""
    N = len(xy)
    lo, hi = xy.min(0), xy.max(0)
    leaves = []

    def rec(ids, a, b):
        mass = prior[ids].sum() * n_users
        if (b - a).max() / 2 < min_cell:
            leaves.append(ids); return
        mid = (a + b) / 2
        quads = []
        for qx in (0, 1):
            for qy in (0, 1):
                sel = ids[((xy[ids, 0] >= mid[0]) == bool(qx)) & ((xy[ids, 1] >= mid[1]) == bool(qy))]
                na = np.array([mid[0] if qx else a[0], mid[1] if qy else a[1]])
                nb = np.array([b[0] if qx else mid[0], b[1] if qy else mid[1]])
                quads.append((sel, na, nb))
        nonempty = [q for q in quads if len(q[0])]
        if all(prior[q[0]].sum() * n_users >= k_users for q in nonempty) and len(nonempty) > 1:
            for q in nonempty: rec(*q)
        else:
            leaves.append(ids)
    rec(np.arange(N), lo, hi + 1e-6)
    M = np.zeros((N, N)); cell = np.zeros(N, int)
    for ci, ids in enumerate(leaves):
        w = prior[ids] / prior[ids].sum()
        cen = (w[:, None] * xy[ids]).sum(0)
        rep = ids[np.argmin(((xy[ids] - cen) ** 2).sum(1))]
        M[ids, rep] = 1.0; cell[ids] = ci
    return M, cell


# ----------------------------------------------------------------------------
# MIRAGE: per-region optimal LP (vectorised construction)
# ----------------------------------------------------------------------------
def region_lp(dR, pi, dmax, geo_eps=None):
    """max sum_o y_o  s.t. y_o <= sum_v pi_v f[v,o] d(h,v) for all o,h;
    sum_v pi_v sum_o f[v,o] d(v,o) <= dmax;  rows of f sum to 1;  f >= 0.
    Returns (f, value). Variables ordered f[v,o] (v-major) then y_o."""
    n = len(pi); nf = n * n
    c = np.zeros(nf + n); c[nf:] = -1.0
    # adversary rows: index (o, h)
    A = np.zeros((n * n, nf + n))
    for o in range(n):
        rows = slice(o * n, (o + 1) * n)
        A[rows, nf + o] = 1.0
        A[rows, o:nf:n] = -(pi[None, :] * dR)        # [h, v] -> coef of f[v,o]
    util = np.zeros(nf + n); util[:nf] = (pi[:, None] * dR).ravel()
    A_ub = [A, util[None, :]]; b_ub = [np.zeros(n * n), [dmax]]
    if geo_eps is not None:
        G = []
        for v in range(n):
            for w in range(n):
                if v == w: continue
                blk = np.zeros((n, nf + n))
                blk[np.arange(n), v * n + np.arange(n)] = 1.0
                blk[np.arange(n), w * n + np.arange(n)] = -np.exp(geo_eps * dR[v, w])
                G.append(blk)
        A_ub.append(np.vstack(G)); b_ub.append(np.zeros(len(G) * n))
    A_eq = np.zeros((n, nf + n))
    for v in range(n): A_eq[v, v * n:(v + 1) * n] = 1.0
    res = linprog(c, A_ub=np.vstack(A_ub), b_ub=np.concatenate(b_ub), A_eq=A_eq,
                  b_eq=np.ones(n), bounds=(0, None), method="highs")
    if not res.success:
        return np.eye(n), 0.0
    f = np.clip(res.x[:nf].reshape(n, n), 0, None)
    f /= f.sum(1, keepdims=True)
    return f, -res.fun


def partition(D, prior, C, rng=None, mode="densest"):
    """Greedy partition into regions of <= C nodes. mode='densest' is the TMC
    version (deterministic, densest seed first). mode='random' draws seeds in a
    uniformly random order - one random partition."""
    N = len(prior); un = np.ones(N, bool)
    if mode == "densest":
        order = np.argsort(prior)[::-1]
    else:
        order = rng.permutation(N)                    # uniformly random seed order
    regs = []
    for s in order:
        if not un[s]: continue
        nn = np.argsort(D[s]); reg = nn[un[nn]][:C]
        un[reg] = False; regs.append(reg)
        if not un.any(): break
    return regs


def mirage_from_partition(D, prior, regs, dmax, geo_eps=None, dmax_per_region=None):
    N = len(prior); M = np.zeros((N, N)); vals = []
    for i, r in enumerate(regs):
        pv = prior[r] / prior[r].sum()
        dm = dmax if dmax_per_region is None else dmax_per_region[i]
        f, val = region_lp(D[np.ix_(r, r)], pv, dm, geo_eps)
        M[np.ix_(r, r)] = f; vals.append(val)
    return M, vals


def rp_mirage(D, prior, C, dmax, K, seed=0, include_densest=False):
    """Uniform mixture of K MIRAGE mechanisms built on independent random
    partitions; a fresh partition index k ~ U{1..K} is drawn per report and
    never released, so the adversary must use the mixture M = mean_k M_k."""
    rng = np.random.default_rng(seed)
    Ms = []
    for k in range(K):
        mode = "densest" if (include_densest and k == 0) else "random"
        regs = partition(D, prior, C, rng, mode)
        Mk, _ = mirage_from_partition(D, prior, regs, dmax)
        Ms.append(Mk)
    return np.mean(Ms, 0), Ms
