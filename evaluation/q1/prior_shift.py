"""Prior shift: for each saved ROCAP (eta=200) mechanism, evaluate the posterior of an adversary
who knows the TEST-period prior. Reports the worst case, the probability (under test) that a
release's 200 m posterior exceeds 1.5x / 2x / 4x gamma, and the mean radius-200 success.
Usage: python prior_shift.py <dataset> ..."""
import sys, os, re, glob, json
import numpy as np
from core import Data
OUT = os.path.join(os.path.dirname(__file__), "results")
for ds in sys.argv[1:]:
    d = Data(ds); pt, D = d.prior_test, d.D
    B = (D <= 200.0).astype(float)
    f = open(os.path.join(OUT, f"shift_{ds}.jsonl"), "w")
    for fn in sorted(glob.glob(os.path.join(OUT, f"M_{ds}_rocap_e200_g*.npy"))):
        m = re.search(r"_g([\d.]+)(?:_rho([\d.]+))?\.npy$", fn)
        g = float(m.group(1)); rho = float(m.group(2)) if m.group(2) else 1.0
        M = np.load(fn).astype(float); M /= M.sum(1, keepdims=True)
        J = pt[:, None] * M; q = J.sum(0); u = q > 0
        post = (B @ J[:, u]).max(0) / q[u]; w = q[u]
        row = dict(dataset=ds, gamma=g, rho=rho, worst=float(post.max()), mean_post=float((w * post).sum()),
                   **{f"p_over_{k}x": float(w[post > k * g + 1e-9].sum()) for k in (1.5, 2, 4)})
        f.write(json.dumps(row) + "\n")
        print(ds, f"gamma={g} rho={rho}", {k: round(v, 4) for k, v in row.items() if k not in ("dataset", "gamma", "rho")}, flush=True)
    f.close()
