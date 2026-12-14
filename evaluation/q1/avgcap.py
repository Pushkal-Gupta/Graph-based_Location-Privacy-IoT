"""Average-case counterpart of ROCAP on subgraphs (full |V|^2 LP, both solved exactly).
AVG(s): min E[d] s.t. expected eta-ball success of the Bayes-optimal guess <= s, i.e.
  z_o >= sum_{v in B(h,eta)} pi_v M(o|v) for all o and maximal balls h,  sum_o z_o <= s.
We set s to ROCAP's own expected success, so both mechanisms leak the same on average;
the comparison isolates what max-case design costs in distortion and buys in worst case.
Usage: python avgcap.py <dataset> [n]"""
import sys, os, json, time
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from core import Data
from optgeo import subgraph, solve, util, disclosure, OUT
from capped import kappa

ds = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 150; eta = 200.0
d = Data(ds); D, pt, pe, edges = subgraph(d, ds, n); n = len(pt); nv = n * n
B = (D <= eta); balls = np.unique(B, axis=0); Bf = B.astype(float)


def succ(M, pa, pw):
    J = pa[:, None] * M; S = Bf @ J; h = S.argmax(0)
    return float(((pw[:, None] * M) * Bf[:, h]).sum())


def avg_lp(s):
    R, C, V = [], [], []; r = 0
    for o in range(n):
        for bl in balls:
            vs = np.where(bl)[0]
            R.append(np.full(len(vs) + 1, r)); C.append(np.append(vs * n + o, nv + o)); V.append(np.append(pt[vs], -1.0)); r += 1
    R.append(np.full(n, r)); C.append(nv + np.arange(n)); V.append(np.ones(n)); r += 1
    A = coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(r, nv + n)).tocsr()
    b = np.zeros(r); b[-1] = s
    Aeq = coo_matrix((np.ones(nv), (np.repeat(np.arange(n), n), np.arange(nv))), shape=(n, nv + n)).tocsr()
    c = np.concatenate([(pt[:, None] * D).ravel(), np.zeros(n)])
    res = linprog(c, A_ub=A, b_ub=b, A_eq=Aeq, b_eq=np.ones(n), bounds=(0, None), method="highs-ds")
    M = np.clip(res.x[:nv].reshape(n, n), 0, None); M /= M.sum(1, keepdims=True); return M


out = open(os.path.join(OUT, f"avgcap_{ds}.jsonl"), "a"); k = kappa(D, pt, eta)
for g in sorted({round(max(0.1, 1.5 * k), 2), round(max(0.2, 3 * k), 2)}):
    Mr, _ = solve(D, pt, edges, eta, g, None)
    s = succ(Mr, pt, pt); Ma = avg_lp(s)
    for name, M in (("ROCAP", Mr), ("AVG", Ma)):
        row = dict(ds=ds, n=n, gamma=g, kappa=k, mech=name, s=s, util=util(M, pt, D), succ_design=succ(M, pt, pt), succ_test=succ(M, pt, pe),
                   train=disclosure(M, pt, pt, D, eta, (2 * g,)), test=disclosure(M, pt, pe, D, eta, (2 * g,)))
        print(name, g, f"U={row['util']:.0f} succ={row['succ_design']:.3f} worst={row['train']['worst']:.2f} >2g={row['train'][f'tail{2*g}']:.2f}/{row['test'][f'tail{2*g}']:.2f}", flush=True)
        out.write(json.dumps(row) + "\n"); out.flush()
