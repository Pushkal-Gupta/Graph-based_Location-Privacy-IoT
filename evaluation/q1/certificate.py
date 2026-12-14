"""
C1 - A certified upper bound on the GLOBAL optimal privacy at city scale.

Global primal (Shokri et al. CCS'12 on the road metric; N = |V| ~ 3e3, so it has
N^2 ~ 1e7 mechanism variables and N^2 adversary constraints with N terms each,
i.e. ~3e10 non-zeros: never materialised):

    OPT(Dmax) = max_{f,y} sum_o y_o
        s.t.  y_o <= sum_v pi_v f(o|v) d(h,v)        for all o, h     [alpha_oh >= 0]
              sum_v pi_v sum_o f(o|v) d(v,o) <= Dmax                  [lambda >= 0]
              sum_o f(o|v) = 1,  f >= 0                                [mu_v free]

LP duality gives, for ANY row-stochastic alpha (one distribution over adversary
guesses per observation) and any lambda >= 0,

    OPT(Dmax) <= g(alpha, lambda) = lambda Dmax
                 + sum_v pi_v max_o [ sum_h alpha_oh d(h,v) - lambda d(v,o) ].   (*)

(*) is evaluated exactly in O(N^3) dense BLAS time (one N x N product), so every
iterate of the optimiser below is a valid certificate. Two special cases give
closed-form bounds:
    alpha_o = delta_o, lambda = 1      ->  OPT <= Dmax            (Priv <= Util)
    alpha_o = delta_{h0}, lambda = 0   ->  OPT <= E_prior          (prior-only error)
so g interpolates between and improves on both.

We minimise g by entropic mirror descent on alpha (exponentiated gradient over
each row's simplex) on a log-sum-exp smoothing of the max, and exact 1-D
minimisation over lambda (g is convex piecewise-linear in lambda for fixed alpha).
"""
import numpy as np


def g_exact(alpha, lam, D, pi, dmax, DA=None):
    """Exact dual objective (*). DA = D @ alpha.T may be passed to save work."""
    if DA is None:
        DA = D @ alpha.T                              # [v, o] = sum_h d(v,h) alpha_oh
    A = DA - lam * D
    return lam * dmax + float(pi @ A.max(1))


def best_lambda(DA, D, pi, dmax, lam_hi=4.0, iters=60):
    """Minimise the convex function lam -> g over [0, lam_hi] by golden section."""
    f = lambda l: l * dmax + float(pi @ (DA - l * D).max(1))
    a, b = 0.0, lam_hi; gr = (np.sqrt(5) - 1) / 2
    c, d = b - gr * (b - a), a + gr * (b - a); fc, fd = f(c), f(d)
    for _ in range(iters):
        if fc < fd: b, d, fd = d, c, fc; c = b - gr * (b - a); fc = f(c)
        else: a, c, fc = c, d, fd; d = a + gr * (b - a); fd = f(d)
    cands = [(f(0.0), 0.0), (fc, c), (fd, d)]
    return min(cands)


def certify(D, pi, dmax, alpha0=None, iters=150, eta=None, tau_frac=0.02,
            verbose=False, seed=0):
    """Return (best_upper_bound, lambda, alpha, history)."""
    N = len(pi)
    h0 = int((D @ pi).argmin())
    cands = [np.eye(N), np.tile(np.eye(N)[h0], (N, 1))]   # guess-the-release; prior-only
    if alpha0 is not None:
        cands.append(alpha0.copy())
    best, alpha = None, None
    for a in cands:
        a = np.maximum(a, 1e-12); a /= a.sum(1, keepdims=True)
        v, l = best_lambda(D @ a.T, D, pi, dmax)
        if best is None or v < best:
            best, alpha, lam = v, a, l
    scale = float(np.median(D))
    eta = eta if eta is not None else 2.0 / scale
    DA = D @ alpha.T
    best_alpha = alpha.copy(); hist = [best]
    for it in range(iters):
        tau = tau_frac * scale
        A = DA - lam * D
        A = A - A.max(1, keepdims=True)
        P = np.exp(A / tau); P /= P.sum(1, keepdims=True)  # soft argmax over o
        W = pi[:, None] * P                                # [v, o]
        G = W.T @ D                                        # [o, h] gradient wrt alpha
        G -= G.min(1, keepdims=True)
        step = eta / np.sqrt(it + 1)
        alpha = alpha * np.exp(-step * G)
        alpha = np.maximum(alpha, 1e-300); alpha /= alpha.sum(1, keepdims=True)
        DA = D @ alpha.T
        val, lam = best_lambda(DA, D, pi, dmax)
        hist.append(val)
        if val < best:
            best, best_alpha = val, alpha.copy()
        if verbose and (it % 10 == 0 or it == iters - 1):
            print(f"    dual it {it:3d}: bound {val:9.2f}  best {best:9.2f}  lambda {lam:.3f}")
    return best, lam, best_alpha, hist


def alpha_from_bayes(h_star, N, spread=None, D=None):
    """Initial alpha: point mass (or a narrow kernel) at the Bayes guess h*(o)."""
    alpha = np.zeros((N, N)); alpha[np.arange(N), h_star] = 1.0
    if spread is not None and D is not None:
        K = np.exp(-D[h_star] / spread); alpha = 0.5 * alpha + 0.5 * K / K.sum(1, keepdims=True)
    return alpha
