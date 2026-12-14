"""Prior-shift comparison at equal distortion: an adversary who knows the TEST prior.
For ROCAP (eta=200) and each baseline family, report distortion U (train prior, the matching
quantity) and the test-probability that a release's 200 m posterior exceeds t = 0.1, 0.2, 0.5.
Usage: python shift_compare.py <dataset> ..."""
import sys, os, re, glob, json
import numpy as np
from core import Data
from mechanisms import graph_exponential, planar_laplace
from run_snapshot import remap
OUT = os.path.join(os.path.dirname(__file__), "results")
TS = (0.1, 0.2, 0.5)
for ds in sys.argv[1:]:
    d = Data(ds); pi, pt, D = d.prior_train, d.prior_test, d.D
    B = (D <= 200.0).astype(float)
    f = open(os.path.join(OUT, f"shiftcmp_{ds}.jsonl"), "w")
    def emit(name, param, M):
        J = pt[:, None] * M; q = J.sum(0); u = q > 0
        post = (B @ J[:, u]).max(0) / q[u]; w = q[u]
        row = dict(dataset=ds, mech=name, param=param, U=float((pi[:, None] * M * D).sum()),
                   worst=float(post.max()), **{f"p_over_{t}": float(w[post > t + 1e-9].sum()) for t in TS})
        f.write(json.dumps(row) + "\n"); f.flush()
        print(ds, name, param, {k: round(v, 3) for k, v in row.items() if k not in ("dataset", "mech", "param")}, flush=True)
    for fn in sorted(glob.glob(os.path.join(OUT, f"M_{ds}_rocap_e200_g*.npy"))):
        m = re.search(r"_g([\d.]+)\.npy$", fn)
        if not m: continue
        M = np.load(fn).astype(float); M /= M.sum(1, keepdims=True); emit("ROCAP-eta200", float(m.group(1)), M)
    for eps in (0.0005, 0.001, 0.002, 0.003, 0.004, 0.006, 0.008):
        Mg = graph_exponential(D, eps); emit("GEM", eps, Mg); emit("GEM+remap", eps, remap(Mg, pi, D))
    if d.xy is not None:
        for eps in (0.001, 0.002, 0.003, 0.004, 0.006, 0.008):
            emit("PL-proj+remap", eps, remap(planar_laplace(d.xy, eps), pi, D))
    f.close()
