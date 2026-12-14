"""Tail-disclosure profile under the TEST prior: for each mechanism, the probability that
a release has worst-case 200 m posterior ball mass above t (t = 0.1, 0.2, 0.5), and the
same at eta=0. Complements the worst case (a single bad release with probability 1e-6
sets the worst case) and the average (radius success). Also evaluates robust ROCAP
(Proposition 5) when results/M_<ds>_rocap_e200_g*_rho*.npy exist.
Usage: python tail_profile.py <dataset>"""
import sys, os, glob, re, json
import numpy as np
from core import Data
from mechanisms import graph_exponential, planar_laplace
from run_snapshot import remap, OUT

TS = (0.1, 0.2, 0.5)


def profile(M, pi_adv, pe, D, eta):
    J_adv = pi_adv[:, None] * M; q_adv = J_adv.sum(0)
    J_true = pe[:, None] * M; q_true = J_true.sum(0)
    used = q_adv > 0
    B = (D <= eta).astype(float)
    post = (B @ J_adv[:, used]).max(0) / q_adv[used]          # adversary's posterior ball mass
    w = q_true[used]
    return {f"tail{int(eta)}_{t}": float(w[post > t + 1e-9].sum()) for t in TS} | \
           {f"util_test": float((J_true * D).sum())}


def main(ds):
    d = Data(ds); pi, pt, D = d.prior_train, d.prior_test, d.D
    out = open(os.path.join(OUT, f"tail_{ds}.jsonl"), "w")
    def emit(name, param, M):
        row = dict(dataset=ds, mech=name, param=param)
        for eta in (0.0, 200.0): row.update(profile(M, pi, pt, D, eta))
        out.write(json.dumps(row) + "\n"); out.flush()
        print(name, param, {k: round(v, 4) for k, v in row.items() if k.startswith(("tail", "util"))}, flush=True)
    for fn in sorted(glob.glob(os.path.join(OUT, f"M_{ds}_rocap_e*_g*.npy"))):
        m = re.search(r"_e(\d+)_g([\d.]+)(?:_rho([\d.]+))?\.npy", fn)
        M = np.load(fn).astype(float); M /= M.sum(1, keepdims=True)
        name = f"ROCAP-eta{m.group(1)}" + (f"-rho{m.group(3)}" if m.group(3) else "")
        emit(name, float(m.group(2)), M)
    for eps in (0.0005, 0.001, 0.002, 0.004, 0.008, 0.016):
        Mg = graph_exponential(D, eps); emit("GEM", eps, Mg); emit("GEM+remap", eps, remap(Mg, pi, D))
    if d.xy is not None:
        for eps in (0.001, 0.002, 0.004, 0.008, 0.016):
            emit("PL-proj+remap", eps, remap(planar_laplace(d.xy, eps), pi, D))
    out.close()


if __name__ == "__main__":
    main(sys.argv[1])
