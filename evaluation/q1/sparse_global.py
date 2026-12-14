"""
Sparse global LP: the full optimal-mechanism LP with (i) release support of
each true node v restricted to its K nearest nodes S_v and (ii) the adversary's
guesses for each release o restricted to its Kh nearest nodes H_o.

  * (i) is a restriction (lower value) and (ii) a relaxation (higher value), so
    the LP value itself is neither bound; but
  * its primal f is a valid whole-graph mechanism -> exact evaluation gives a
    certified LOWER bound on OPT (and a better mechanism than local MIRAGE);
  * its dual (alpha, lambda) is plugged into the exact dual function g of
    certificate.py -> certified UPPER bound on OPT.
"""
import time
import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.optimize import linprog


def sparse_global_lp(D, pi, dmax, K=60, Kh=40, verbose=True, time_limit=3600):
    N = len(pi)
    t0 = time.time()
    nn = np.argsort(D, axis=1)
    S = nn[:, :K]                                    # S[v] = allowed releases of v
    H = nn[:, :Kh]                                   # H[o] = adversary guesses for o
    nf = N * K
    var_v = np.repeat(np.arange(N), K); var_o = S.ravel()      # f variable j <-> (v, o)
    # inverse map: for each o, the variables j with var_o[j] == o
    order = np.argsort(var_o, kind="stable")
    starts = np.searchsorted(var_o[order], np.arange(N + 1))
    rows, cols, vals = [], [], []
    r = 0
    for o in range(N):
        js = order[starts[o]:starts[o + 1]]           # variables releasing o
        vs = var_v[js]
        hs = H[o]
        # rows r..r+Kh-1 :  y_o - sum_j pi_v d(h, v) f_j <= 0
        R = np.repeat(np.arange(r, r + len(hs)), len(js))
        Cc = np.tile(js, len(hs))
        V = -(pi[vs][None, :] * D[np.ix_(hs, vs)]).ravel()
        rows.append(R); cols.append(Cc); vals.append(V)
        rows.append(np.arange(r, r + len(hs))); cols.append(np.full(len(hs), nf + o)); vals.append(np.ones(len(hs)))
        r += len(hs)
    n_adv = r
    # utility row
    rows.append(np.full(nf, n_adv)); cols.append(np.arange(nf)); vals.append(pi[var_v] * D[var_v, var_o])
    A_ub = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                      shape=(n_adv + 1, nf + N)).tocsr()
    b_ub = np.zeros(n_adv + 1); b_ub[-1] = dmax
    A_eq = csr_matrix((np.ones(nf), (var_v, np.arange(nf))), shape=(N, nf + N))
    c = np.zeros(nf + N); c[nf:] = -1.0
    bounds = [(0, None)] * nf + [(None, None)] * N
    if verbose:
        print(f"    sparse LP: {nf+N:,} vars, {n_adv+1+N:,} rows, {A_ub.nnz:,} nnz "
              f"(built {time.time()-t0:.0f}s)", flush=True)
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=np.ones(N), bounds=bounds,
                  method="highs", options={"time_limit": time_limit, "presolve": True})
    if verbose:
        print(f"    sparse LP status={res.status} ({res.message[:60]}) value={-res.fun if res.fun is not None else None} "
              f"in {time.time()-t0:.0f}s", flush=True)
    if res.x is None:
        return None
    M = np.zeros((N, N))
    M[var_v, var_o] = np.clip(res.x[:nf], 0, None)
    M /= M.sum(1, keepdims=True)
    # duals: HiGHS marginals for a minimisation are <= 0 on <= rows
    mu = -res.ineqlin.marginals
    alpha = np.zeros((N, N))
    adv = mu[:n_adv].reshape(N, Kh)
    alpha[np.repeat(np.arange(N), Kh), H.ravel()] = adv.ravel()
    s = alpha.sum(1, keepdims=True)
    alpha = np.where(s > 1e-12, alpha / np.maximum(s, 1e-300), np.eye(N))
    lam = float(mu[n_adv])
    return dict(M=M, alpha=alpha, lam=lam, lp_value=float(-res.fun), seconds=time.time() - t0)
