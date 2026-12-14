"""
Disclosure-capped optimal obfuscation on a road graph.

Guarantee ((eta, gamma)-ball cap; a per-release, ball-shaped version of the
rho1-to-rho2 privacy-breach notion of Evfimievski et al., PODS'03, and the
per-output form of reconstruction robustness, Balle et al., S&P'22):

    for every release o and every guess h:   P( d_G(v, h) <= eta | o ) <= gamma

Mechanism = utility-optimal subject to the cap (Bordenabe-style "minimise
quality loss subject to a privacy constraint", but with a Bayesian constraint):

    min_M  sum_v pi_v sum_o M[v,o] d(v,o)
    s.t.   sum_v pi_v M[v,o] (1[d(h,v)<=eta] - gamma) <= 0     for all o, h
           rows of M sum to 1, M >= 0.

Facts used in the paper (proved in the text):
  * feasible iff gamma >= kappa(eta) = max_h pi(B(h,eta))  (the release-ignoring
    mechanism is feasible; average posterior = prior);
  * hard-partition decomposition: if every region R satisfies the cap under the
    region-restricted prior, the whole-graph mechanism satisfies it EXACTLY
    (a release from R has posterior supported on R);
  * mixtures with a hidden index preserve the cap (the posterior is a convex
    combination of component posteriors), and post-processing preserves it.
"""
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix


def kappa(D, pi, eta):
    return float(((D <= eta).astype(float) @ pi).max())


def ball_patterns(dR, D_rows_to_region, eta, return_reps=False):
    """Distinct, non-dominated ball-membership patterns over region nodes, for
    all guesses h in the graph that touch the region. D_rows_to_region: (N, n).
    With return_reps, also return one guess h (graph index) per pattern."""
    B = (D_rows_to_region <= eta)
    touch = np.where(B.any(1))[0]
    B = B[touch]
    if len(B) == 0:
        z = np.zeros((0, dR.shape[0]), bool)
        return (z, np.zeros(0, int)) if return_reps else z
    U, first = np.unique(B, axis=0, return_index=True)
    sizes = U.sum(1)
    keep = []
    for i in range(len(U)):
        sup = U[(U & U[i]).sum(1) == sizes[i]]
        if not np.any(sup.sum(1) > sizes[i]):
            keep.append(i)
    if return_reps:
        return U[keep], touch[first[keep]]
    return U[keep]


def clean_dust(M, pi, tol=1e-9):
    """Remove solver dust: releases whose total probability q_o < tol (they would
    have an ill-defined, possibly cap-violating posterior). Their mass is moved to
    each sender's own most likely release; this perturbs every surviving
    posterior by at most N*tol/q_min (reported by worst_cap)."""
    q = pi @ M
    dead = q < tol
    if not dead.any(): return M
    M = M.copy(); moved = M[:, dead].sum(1); M[:, dead] = 0
    tgt = M.argmax(1); M[np.arange(len(M)), tgt] += moved
    return M


def supports(D, pi, gamma, K, beta=3.0, Kmax=2000):
    """Release support per true node v: its K nearest nodes, enlarged until the support
    carries prior mass >= beta * pi_v / gamma (a hotspot must be blended with enough
    other mass to keep its posterior <= gamma). Returns flat (vv, oo)."""
    n = len(pi); order = np.argsort(D, axis=1)
    vv, oo = [], []
    for v in range(n):
        need = beta * pi[v] / gamma
        cm = np.cumsum(pi[order[v]])
        k = max(K, int(np.searchsorted(cm, need)) + 1)
        k = min(k, Kmax, n)
        vv.append(np.full(k, v)); oo.append(order[v, :k])
    return np.concatenate(vv), np.concatenate(oo)


def capped_lp(dR, pi, eta, gamma, patterns, geo_eps=None, K=120, return_dual=False, method="highs", support=None):
    """Utility-optimal mechanism on one region under the (eta,gamma)-ball cap.

    Variables: M[v,o] for o in the K nearest region nodes of v (support
    restriction), plus q_o = sum_v pi_v M[v,o] (release mass). Cap rows are
    sparse:  sum_{v in B_p} pi_v M[v,o] - gamma q_o <= 0,  one per (o, p) with
    B_p a ball pattern touching the senders of o.  Returns (M, utility[, duals])."""
    n = len(pi)
    if support is not None: vv, oo = support
    else: vv, oo = supports(dR, pi, gamma, K) if K < n else (np.repeat(np.arange(n), n), np.tile(np.arange(n), n))
    nf = len(vv)
    c = np.concatenate([pi[vv] * dR[vv, oo], np.zeros(n)])
    order = np.argsort(oo, kind="stable")
    starts = np.searchsorted(oo[order], np.arange(n + 1))
    pat = patterns
    rows, cols, vals = [], [], []
    r = 0; row_o, row_p = [], []
    for o in range(n):
        js = order[starts[o]:starts[o + 1]]
        if len(js) == 0: continue
        vs = vv[js]
        sub = pat[:, vs]                                    # (P, |js|)
        hit = np.where(sub.any(1))[0]
        for p in hit:
            sel = sub[p]
            jj = js[sel]
            rows.append(np.full(len(jj) + 1, r)); cols.append(np.append(jj, nf + o))
            vals.append(np.append(pi[vv[jj]], -gamma))
            row_o.append(o); row_p.append(p); r += 1
    A_ub = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                      shape=(r, nf + n)).tocsr()
    # equalities: rows of M sum to 1; q_o - sum_v pi_v M[v,o] = 0
    eq_r = np.concatenate([vv, n + oo, n + np.arange(n)])
    eq_c = np.concatenate([np.arange(nf), np.arange(nf), nf + np.arange(n)])
    eq_v = np.concatenate([np.ones(nf), -pi[vv], np.ones(n)])
    A_eq = csr_matrix((eq_v, (eq_r, eq_c)), shape=(2 * n, nf + n))
    b_eq = np.concatenate([np.ones(n), np.zeros(n)])
    res = linprog(c, A_ub=A_ub, b_ub=np.zeros(r), A_eq=A_eq, b_eq=b_eq,
                  bounds=(0, None), method=method)
    if not res.success:
        return (None, np.inf, None) if return_dual else (None, np.inf)
    M = np.zeros((n, n)); M[vv, oo] = np.clip(res.x[:nf], 0, None); M /= M.sum(1, keepdims=True)
    M = clean_dust(M, pi)
    if return_dual:
        nu = -res.ineqlin.marginals                         # >= 0 for the cap rows
        return M, float(res.fun), (np.array(row_o), np.array(row_p), nu)
    return M, float(res.fun)


def cap_partition(D, pi, eta, gamma, slack=0.85, cmin=8, cmax=400, rng=None, order=None):
    """Grow regions greedily from seeds until the region-local kappa is at most
    slack*gamma (so the local cap is feasible with room to spare). Seeds in
    densest-first order (deterministic) or a random order (rng given)."""
    N = len(pi); un = np.ones(N, bool)
    if order is None:
        order = rng.permutation(N) if rng is not None else np.argsort(pi)[::-1]
    Bfull = D <= eta
    regs = []
    for s in order:
        if not un[s]: continue
        nn = np.argsort(D[s]); nn = nn[un[nn]]
        reg = list(nn[:cmin])
        for x in nn[cmin:cmax]:
            pr = pi[reg] / pi[reg].sum()
            kap = (Bfull[np.ix_(reg, reg)].astype(float) @ pr).max()
            if kap <= slack * gamma: break
            reg.append(x)
        reg = np.array(reg); un[reg] = False; regs.append(reg)
    # merge regions whose local kappa still exceeds slack*gamma into the region
    # nearest to them (repeat until all satisfy it or one region remains)
    def kap_of(r):
        pr = pi[r] / pi[r].sum()
        return float((Bfull[np.ix_(r, r)].astype(float) @ pr).max())
    changed = True
    while changed and len(regs) > 1:
        changed = False
        for i, r in enumerate(regs):
            if kap_of(r) > slack * gamma:
                dist = [D[np.ix_(r, q)].min() if j != i else np.inf for j, q in enumerate(regs)]
                j = int(np.argmin(dist))
                regs[j] = np.concatenate([regs[j], r]); regs.pop(i); changed = True
                break
    return regs


def capped_mechanism(D, pi, eta, gamma, regs, geo_eps=None, Ks=(120, 10**9), with_dual=False):
    """Solve the capped LP per region, enlarging the release support K until the
    region LP is feasible (it is always feasible with full support when the
    region-local kappa <= gamma). With with_dual, also return the global dual
    matrix nu[o, h] (>= 0) assembled from the regional LP duals."""
    N = len(pi); M = np.zeros((N, N)); fails = 0
    nu = np.zeros((N, N)) if with_dual else None
    for r in regs:
        mass = pi[r].sum(); pr = pi[r] / mass
        dR = D[np.ix_(r, r)]
        pats, reps = ball_patterns(dR, D[:, r], eta, return_reps=True)
        f = None
        for K in Ks:
            out = capped_lp(dR, pr, eta, gamma, pats, geo_eps, K=K, return_dual=with_dual)
            f = out[0]
            if f is not None or K >= len(r): break
        if f is None:
            fails += 1
            f = np.tile(np.eye(len(r))[int((dR @ pr).argmin())], (len(r), 1))  # release-ignoring
        elif with_dual:
            ro, rp, nl = out[2]
            # local constraint is the global one divided by pi(R): same multiplier
            np.add.at(nu, (r[ro], reps[rp]), nl)
        M[np.ix_(r, r)] = f
    return (M, fails, nu) if with_dual else (M, fails)


def certify_capped(D, pi, eta, gamma, nu0, iters=200, step0=None, verbose=False):
    """Certified LOWER bound on the globally optimal expected distortion under
    the (eta,gamma)-ball cap (weak LP duality). For any nu >= 0:
        LB(nu) = sum_v pi_v min_o [ d(v,o) + sum_h nu_oh (1[d(h,v)<=eta] - gamma) ].
    Starts from nu0 (regional duals) and runs projected supergradient ascent."""
    B = (D <= eta).astype(float)
    def lb(nu):
        T = D.T + nu @ B - gamma * nu.sum(1, keepdims=True)      # [o, v]
        ostar = T.argmin(0)
        return float(pi @ T[ostar, np.arange(len(pi))]), ostar
    nu = np.maximum(nu0, 0.0).copy()
    best, ostar = lb(nu); best_nu = nu.copy(); hist = [best]
    scale = float(np.median(D[D > 0]))
    step0 = step0 if step0 is not None else 0.05 * scale
    N = len(pi)
    for it in range(iters):
        # supergradient wrt nu[o,h]: sum_{v: o*(v)=o} pi_v (B[h,v] - gamma)
        W = np.zeros((N, N)); W[ostar, np.arange(N)] = pi       # [o, v]
        G = W @ B.T - gamma * W.sum(1, keepdims=True)           # [o, h]
        gn = np.linalg.norm(G)
        if gn == 0: break
        nu = np.maximum(nu + (step0 / np.sqrt(it + 1)) * G / gn, 0.0)
        val, ostar = lb(nu); hist.append(val)
        if val > best: best, best_nu = val, nu.copy()
        if verbose and it % 20 == 0:
            print(f"    LB it {it}: {val:.2f} best {best:.2f}", flush=True)
    return best, best_nu, hist


def worst_cap(M, pi, D, eta):
    """max_o max_h P(d(v,h)<=eta | o) for mechanism M under prior pi (exact)."""
    J = pi[:, None] * M
    po = J.sum(0); used = po > 1e-15
    B = (D <= eta).astype(float)
    S = B @ J[:, used]
    return float((S.max(0) / po[used]).max())


def capped_lp_rowgen(D, pi, eta, gamma, patterns, reps, K=40, method="highs-ipm",
                     init_frac=0.02, max_rounds=30, tol=1e-9, verbose=False):
    """Same LP as capped_lp (support = K nearest), solved by row generation: start with
    the cap rows of the heaviest ball patterns, then repeatedly add every violated
    (release, pattern) row. The final LP is exact (no violated cap row remains), so the
    mechanism is feasible for the full problem and its duals give a certificate.
    Returns (M, U, (row_o, row_p, nu))."""
    n = len(pi)
    vv, oo = supports(D, pi, gamma, K); nf = len(vv)
    c = np.concatenate([pi[vv] * D[vv, oo], np.zeros(n)])
    eq_r = np.concatenate([vv, n + oo, n + np.arange(n)])
    eq_c = np.concatenate([np.arange(nf), np.arange(nf), nf + np.arange(n)])
    eq_v = np.concatenate([np.ones(nf), -pi[vv], np.ones(n)])
    A_eq = csr_matrix((eq_v, (eq_r, eq_c)), shape=(2 * n, nf + n))
    b_eq = np.concatenate([np.ones(n), np.zeros(n)])
    patf = patterns.astype(float)                      # (P, n)
    pmass = patf @ pi
    # variable index lookup (v, o) -> j
    order = np.argsort(oo, kind="stable"); starts = np.searchsorted(oo[order], np.arange(n + 1))
    active = set()
    heavy = np.argsort(pmass)[::-1][:max(1, int(init_frac * len(pmass)))]
    for o in range(n):
        js = order[starts[o]:starts[o + 1]]; vs = vv[js]
        for p in heavy:
            if patterns[p, vs].any(): active.add((o, p))
    for rnd in range(max_rounds):
        rows, cols, vals = [], [], []; act = sorted(active)
        for r, (o, p) in enumerate(act):
            js = order[starts[o]:starts[o + 1]]; sel = patterns[p, vv[js]]; jj = js[sel]
            rows.append(np.full(len(jj) + 1, r)); cols.append(np.append(jj, nf + o))
            vals.append(np.append(pi[vv[jj]], -gamma))
        A_ub = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(len(act), nf + n)).tocsr()
        res = linprog(c, A_ub=A_ub, b_ub=np.zeros(len(act)), A_eq=A_eq, b_eq=b_eq,
                      bounds=(0, None), method=method)
        if not res.success:
            return None, np.inf, None
        x = np.clip(res.x[:nf], 0, None)
        M = np.zeros((n, n)); M[vv, oo] = x
        J = pi[:, None] * M; q = J.sum(0)
        V = patf @ J - gamma * q[None, :]              # (P, o) violation
        new = [(o, p) for p, o in zip(*np.where(V > tol * np.maximum(q[None, :], 1e-12)))
               if (o, p) not in active and q[o] > 1e-12]
        if verbose: print(f"    rowgen round {rnd}: rows={len(act)} U={res.fun:.2f} new={len(new)}", flush=True)
        if not new: break
        active.update(new)
    M /= M.sum(1, keepdims=True); M = clean_dust(M, pi)
    nu = -res.ineqlin.marginals
    return M, float(res.fun), (np.array([a[0] for a in act]), np.array([a[1] for a in act]), nu)


def capped_lp_cg(D, pi, eta, gamma, patterns, reps, K=40, method="highs-ds", tol=0.005,
                 add_per_row=5, max_rounds=15, verbose=False, beta=3.0, trace=None):
    """Column generation on the support: solve the restricted LP, evaluate the
    Lagrangian certificate L (Theorem 1) at its duals, and add for every v the
    releases o that minimise the Lagrangian bracket but are outside the support.
    Stops when (U - L)/U <= tol. The returned mechanism is feasible for the full
    LP and (U, L) is a certified bracket on the global optimum.
    Returns (M, U, L, rounds, n_vars)."""
    n = len(pi)
    vv, oo = supports(D, pi, gamma, K, beta=beta)
    B = (D <= eta).astype(float)
    for rnd in range(max_rounds):
        M, u, du = capped_lp(D, pi, eta, gamma, patterns, K=K, return_dual=True, method=method,
                             support=(vv, oo))
        if M is None: return None, np.inf, -np.inf, rnd, len(vv)
        ro, rp, nl = du; nl = np.clip(nl, 0, None)          # nu >= 0 (dual simplex already returns this)
        nu = np.zeros((n, n)); np.add.at(nu, (ro, reps[rp]), nl)
        T = D.T + nu @ B - gamma * nu.sum(1, keepdims=True)          # [o, v]
        lb = float(pi @ T.min(0))
        if verbose: print(f"    cg round {rnd}: vars={len(vv)} U={u:.2f} L={lb:.2f} gap={(u-lb)/u*100:.2f}%", flush=True)
        if trace is not None: trace.append((rnd, len(vv), u, lb))
        if (u - lb) / u <= tol: break
        have = np.zeros((n, n), bool); have[vv, oo] = True
        cand = np.argsort(T, axis=0)[:add_per_row * 3]               # best o per v (columns of T are v)
        nv, no = [], []
        for v in range(n):
            new = [o for o in cand[:, v] if not have[v, o]][:add_per_row]
            nv += [v] * len(new); no += new
        if not nv: break
        vv = np.concatenate([vv, nv]); oo = np.concatenate([oo, no])
    return M, u, lb, rnd, len(vv)
