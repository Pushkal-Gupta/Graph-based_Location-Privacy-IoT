"""Optimal GeoGI LP baseline (Bordenabe et al. CCS'14 on the road graph) and cap+GeoGI.

On a central connected subgraph of n intersections (shortest paths recomputed inside the
induced road graph, so edge constraints imply GeoGI for every pair by chaining) we solve,
with full support (n^2 variables):
  OPT-GeoGI(eps):   min E[d]  s.t. M(o|a) <= e^{eps w_ab} M(o|b) on every edge, both ways
  ROCAP(gamma):     min E[d]  s.t. (eta, gamma) cap
  CAP+GeoGI(gamma, eps): both constraint sets
GEM(eps) is the closed-form graph exponential mechanism. For every ROCAP(gamma) we match
GEM, GEM+remap and OPT-GeoGI to the same distortion by bisection on eps, and report
worst-case and probability-weighted disclosure, radius success and advantage under the
train (design) and test priors. CAP+GeoGI is solved at the eps matched by OPT-GeoGI to show
the distortion price of holding both guarantees.
Usage: python optgeo.py <dataset> [n] [eta]
"""
import sys, os, json, time
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra, connected_components
from core import Data, PROC, snapshot_metrics
from mechanisms import graph_exponential
from run_snapshot import remap

OUT = os.path.join(os.path.dirname(__file__), "results")
EDGES = {"geolife": "real_graph_edges.json", "tdrive": "real_graph_edges.json", "porto": "porto_graph_edges.json"}


def subgraph(d, ds, n):
    c = int(d.prior_train.argmax())
    cand = np.argsort(d.D[c])[: int(n * 1.3)]
    pos = {v: i for i, v in enumerate(cand)}
    E = json.load(open(os.path.join(PROC, EDGES[ds])))
    ed = {}
    for e in E:
        s, t = str(e["source"]), str(e["target"])
        if s in d.idx and t in d.idx and d.idx[s] in pos and d.idx[t] in pos and d.idx[s] != d.idx[t]:
            a, b = sorted((pos[d.idx[s]], pos[d.idx[t]]))
            ed[(a, b)] = min(ed.get((a, b), np.inf), float(e["distance"]))
    m = len(cand)
    A = coo_matrix(([w for w in ed.values()] * 2, ([a for a, b in ed] + [b for a, b in ed], [b for a, b in ed] + [a for a, b in ed])), shape=(m, m)).tocsr()
    _, lab = connected_components(A, directed=False)
    big = np.bincount(lab).argmax()
    keep = np.where(lab == big)[0][:n]
    kpos = {v: i for i, v in enumerate(keep)}
    edges = [(kpos[a], kpos[b], w) for (a, b), w in ed.items() if a in kpos and b in kpos]
    k = len(keep)
    A = coo_matrix(([w for *_, w in edges] * 2, ([a for a, b, _ in edges] + [b for a, b, _ in edges],
                                                  [b for a, b, _ in edges] + [a for a, b, _ in edges])), shape=(k, k)).tocsr()
    Ds = dijkstra(A, directed=False)
    assert np.isfinite(Ds).all()
    nodes = cand[keep]
    pt = d.prior_train[nodes] + 1e-12; pe = d.prior_test[nodes] + 1e-12
    return Ds, pt / pt.sum(), pe / pe.sum(), edges


def solve(D, pi, edges, eta=None, gamma=None, eps=None):
    n = len(pi); nv = n * n; idx = lambda v, o: v * n + o
    R, C, V = [], [], []; r = 0
    if eps is not None:
        for a, b, w in edges:
            if eps * w > 15: continue          # constraint vacuous at this scale
            f = np.exp(eps * w)
            for (x, y) in ((a, b), (b, a)):
                R += [np.arange(r, r + n)] * 2; C += [idx(x, np.arange(n)), idx(y, np.arange(n))]
                V += [np.ones(n), -f * np.ones(n)]; r += n
    use_q = gamma is not None
    if use_q:
        B = (D <= eta)
        balls = np.unique(B, axis=0)
        for o in range(n):
            for bl in balls:
                vs = np.where(bl)[0]
                R.append(np.full(len(vs) + 1, r)); C.append(np.append(idx(vs, o), nv + o))
                V.append(np.append(pi[vs], -gamma)); r += 1
    nt = nv + (n if use_q else 0)
    A_ub = coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(r, nt)).tocsr() if r else None
    er = [np.repeat(np.arange(n), n)]; ec = [np.arange(nv)]; ev = [np.ones(nv)]; beq = [np.ones(n)]
    if use_q:
        er += [n + np.tile(np.arange(n), n), n + np.arange(n)]
        ec += [np.arange(nv), nv + np.arange(n)]
        ev += [-np.repeat(pi, n), np.ones(n)]; beq.append(np.zeros(n))
    A_eq = coo_matrix((np.concatenate(ev), (np.concatenate(er), np.concatenate(ec))), shape=(n * (2 if use_q else 1), nt)).tocsr()
    c = np.concatenate([(pi[:, None] * D).ravel(), np.zeros(nt - nv)])
    res = linprog(c, A_ub=A_ub, b_ub=np.zeros(r) if r else None, A_eq=A_eq, b_eq=np.concatenate(beq),
                  bounds=(0, None), method="highs-ds")
    if not res.success: return None, res.status
    M = np.clip(res.x[:nv].reshape(n, n), 0, None); M /= M.sum(1, keepdims=True)
    return M, res.status


def util(M, pi, D): return float((pi[:, None] * M * D).sum())


def post_ball(M, pi, D, eta):
    J = pi[:, None] * M; q = J.sum(0); B = (D <= eta).astype(float)
    P = (B @ J) / np.maximum(q, 1e-300)                      # (h, o)
    return P.max(0), q


def disclosure(M, pi_adv, pi_true, D, eta, ts=(0.1, 0.2, 0.5)):
    """worst-case cap (releases with q>1e-9) and probability-weighted tail P_o~q_true[max_h P_adv(B|o) > t]."""
    mx, q = post_ball(M, pi_adv, D, eta)
    qt = (pi_true[:, None] * M).sum(0)
    out = {"worst": float(mx[q > 1e-9].max())}
    for t in ts: out[f"tail{t}"] = float(qt[mx > t + 1e-9].sum())
    return out


def realised_eps(M, D, floor=1e-12):
    Z = M < 1e-10
    if (Z.any(0) & (~Z).any(0)).any(): return float("inf")     # some release impossible from some inputs only
    L = np.log(np.maximum(M, floor)); n = len(M); e = 0.0
    for v in range(n):
        dd = D[v][:, None]; mask = dd[:, 0] > 0
        e = max(e, float(((L[v][None, :] - L[mask]) / dd[mask]).max()))
    return e


def match(build, target, pi, D, lo=1e-5, hi=1.0, iters=22):
    for _ in range(iters):
        mid = np.sqrt(lo * hi); M = build(mid)
        if M is None: hi = mid; continue
        if util(M, pi, D) > target: lo = mid
        else: hi = mid
    p = np.sqrt(lo * hi); return p, build(p)


def main(ds, n=300, eta=200.0):
    n = int(n); eta = float(eta)
    d = Data(ds)
    D, pt, pe, edges = subgraph(d, ds, n)
    n = len(pt)
    kap = float(max((D <= eta).astype(float) @ pt))
    print(f"{ds}: n={n} |E|={len(edges)} kappa={kap:.3f}", flush=True)
    f = open(os.path.join(OUT, f"optgeo_{ds}.jsonl"), "a")
    gammas = [g for g in (0.1, 0.2, 0.3, 0.4) if g > kap * 1.05][:3]
    for g in gammas:
        t = time.time()
        Mr, st = solve(D, pt, edges, eta=eta, gamma=g)
        U = util(Mr, pt, D)
        mechs = {"ROCAP": (g, Mr)}
        mechs["GEM"] = match(lambda e: graph_exponential(D, e), U, pt, D)
        mechs["GEM+remap"] = match(lambda e: remap(graph_exponential(D, e), pt, D), U, pt, D)
        mechs["OPT-GeoGI"] = match(lambda e: solve(D, pt, edges, eps=e)[0], U, pt, D, lo=1e-4, hi=0.03, iters=16)
        e_opt = mechs["OPT-GeoGI"][0]
        Mcg, _ = solve(D, pt, edges, eta=eta, gamma=g, eps=e_opt)
        mechs["CAP+GeoGI"] = (e_opt, Mcg)
        for name, (param, M) in mechs.items():
            if M is None:
                f.write(json.dumps(dict(dataset=ds, n=n, gamma=g, mech=name, param=param, infeasible=True)) + "\n"); continue
            row = dict(dataset=ds, n=n, kappa=kap, eta=eta, gamma=g, mech=name, param=float(param), util=util(M, pt, D))
            row.update({f"train_{k}": v for k, v in disclosure(M, pt, pt, D, eta).items()})
            row.update({f"test_{k}": v for k, v in disclosure(M, pe, pe, D, eta).items()})
            sm = snapshot_metrics(M, pt, D, radii=(200,), prior_eval=pe)
            row.update(succ200=sm["succ_200"], succ0_200=sm["succ0_200"], adv=sm["adv"], vuln=sm["vuln"])
            row["geoi_eps"] = realised_eps(M, D)
            f.write(json.dumps(row) + "\n"); f.flush()
            print(f"  g={g} {name:10s} p={param:.4g} U={row['util']:.0f} worst={row['train_worst']:.2f} "
                  f"tail0.2={row['train_tail0.2']:.2f} testtail0.2={row['test_tail0.2']:.2f} succ200={row['succ200']:.3f} "
                  f"adv={row['adv']:.3f} eps_real={row['geoi_eps']:.3g}", flush=True)
        print(f"  gamma {g} done in {time.time()-t:.0f}s", flush=True)
    f.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
