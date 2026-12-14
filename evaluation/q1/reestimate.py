"""Periodic prior re-estimation under drift.

The evaluation period is cut into three consecutive chunks with equal numbers of records.
For chunk j, ROCAP (eta=200 m, gamma) is designed on
  static     : the training prior (what the paper's main results use);
  expanding  : all records before chunk j (training period plus earlier evaluation chunks);
  recent     : the most recent records before chunk j, as many as one chunk holds;
and every mechanism is evaluated against an adversary who knows chunk j's own prior. We report
the probability-weighted share of releases whose 200 m posterior exceeds 2*gamma (and gamma),
the worst case, and the distortion under chunk j.
Usage: python reestimate.py <dataset> [gamma]"""
import sys, os, json, time
import numpy as np
import pandas as pd
from core import Data, PROC, DATASETS
from capped import ball_patterns, capped_lp_cg, kappa

ds = sys.argv[1]; gamma = float(sys.argv[2]) if len(sys.argv) > 2 else 0.1
eta = 200.0
d = Data(ds); D, N = d.D, d.N
cfg = DATASETS[ds]
df = pd.read_csv(os.path.join(PROC, cfg["csv"]), dtype={"user_id": str, "location_id": str})
df["v"] = df["location_id"].map(d.idx); df = df.dropna(subset=["v"]); df["v"] = df["v"].astype(np.int32)
df = df.sort_values(["date", "time"]).reset_index(drop=True)
split = d.split_date[:10]
tr = df[df["date"] < split]; te = df[df["date"] >= split].reset_index(drop=True)
hist = lambda vs: (lambda c: c / c.sum())(np.bincount(vs, minlength=N).astype(float) + 1e-9)
n = len(te); cuts = [0, n // 3, 2 * n // 3, n]
B = (D <= eta).astype(float)
pats, reps = ball_patterns(D, D, eta, return_reps=True)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
f = open(os.path.join(OUT, f"reest_{ds}_{gamma}.jsonl"), "w")


def evaluate(M, pe):
    J = pe[:, None] * M; q = J.sum(0); u = q > 0
    post = (B @ J[:, u]).max(0) / q[u]; w = q[u]
    return dict(util=float((J * D).sum()), worst=float(post.max()),
                p_over_1x=float(w[post > gamma + 1e-9].sum()), p_over_2x=float(w[post > 2 * gamma + 1e-9].sum()))


cache = {}
for j in range(3):
    chunk = te.iloc[cuts[j]:cuts[j + 1]]; pe = hist(chunk["v"].to_numpy())
    before = pd.concat([tr, te.iloc[:cuts[j]]])
    designs = dict(static=hist(tr["v"].to_numpy()), expanding=hist(before["v"].to_numpy()),
                   recent=hist(before["v"].to_numpy()[-len(chunk):]))
    for name, pd_ in designs.items():
        key = (name, j) if not (name == "static") else ("static", 0)
        t0 = time.time()
        if key not in cache:
            M, u, lb, rnd, nv = capped_lp_cg(D, pd_, eta, max(gamma, kappa(D, pd_, eta) * 1.0001), pats, reps, K=40)
            cache[key] = M
        M = cache[key]
        row = dict(dataset=ds, gamma=gamma, chunk=j, chunk_dates=[str(chunk["date"].iloc[0]), str(chunk["date"].iloc[-1])],
                   policy=name, n_design=int(len(tr) if name == "static" else (len(before) if name == "expanding" else len(chunk))),
                   kappa_design=float(kappa(D, pd_, eta)), kappa_chunk=float(kappa(D, pe, eta)),
                   secs=time.time() - t0, **evaluate(M, pe))
        print(row, flush=True); f.write(json.dumps(row) + "\n"); f.flush()
f.close()
