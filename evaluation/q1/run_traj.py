"""Matched-utility comparison against sequence and identification adversaries.

For every saved ROCAP mechanism (results/M_<ds>_rocap_e<eta>_g<gamma>.npy) we build each
baseline at the SAME expected distortion (bisection on its parameter, distortion measured
on the training prior) and evaluate on held-out test trips:
  trajectory adversaries  filter / smooth / viterbi / smooth2 (2nd-order)
  identification          POI inference, trip re-identification
  downstream utility      density, OD, trip length, range counts
Usage: python run_traj.py <dataset> [n_trips]
"""
import sys, os, glob, json, re, time
import numpy as np
from core import Data
from mechanisms import graph_exponential, planar_laplace
from run_snapshot import remap, coin
from traj_attacks import evaluate_trajectories, SecondOrder, first_order_loglik, attacker_T
from identity_attacks import poi_inference, reidentify
from downstream import downstream_utility
from capped import worst_cap

OUT = os.path.join(os.path.dirname(__file__), "results")


def util(M, pi, D):
    return float((pi[:, None] * M * D).sum())


def match(build, target, pi, D, lo, hi, iters=30, decreasing=True):
    """Find a parameter whose mechanism has distortion ~= target (geometric bisection).
    decreasing=True: distortion falls as the parameter grows (eps-like)."""
    for _ in range(iters):
        mid = np.sqrt(lo * hi); u = util(build(mid), pi, D)
        if (u > target) == decreasing: lo = mid
        else: hi = mid
    p = np.sqrt(lo * hi); return p, build(p)


def main(ds, n_trips=400, seed=0):
    d = Data(ds); pi, D = d.prior_train, d.D
    rng = np.random.default_rng(seed)
    trips = [d.test_seqs[i] for i in rng.choice(len(d.test_seqs), min(n_trips, len(d.test_seqs)), replace=False)]
    so = SecondOrder(d.train_seqs, attacker_T(d), d.N)
    f = open(os.path.join(OUT, f"traj_{ds}.jsonl"), "a")
    f.write(json.dumps(dict(dataset=ds, markov_ll1=first_order_loglik(d.test_seqs[:3000], d.T),
                            markov_ll2=so.loglik(d.test_seqs[:3000], pi, d.T))) + "\n")
    keep = {("200", "0.05"), ("200", "0.1"), ("200", "0.2"), ("0", "0.1")}
    if os.environ.get("TRAJ_KEEP"):   # e.g. "200:0.1,0:0.1"
        keep = {tuple(x.split(":")) for x in os.environ["TRAJ_KEEP"].split(",")}
    files = sorted(fn for fn in glob.glob(os.path.join(OUT, f"M_{ds}_rocap_e*_g*.npy"))
                   if (m_ := re.search(r"_e(\d+)_g([\d.]+)\.npy$", fn)) and m_.groups() in keep)
    for fn in files:
        eta, gamma = re.search(r"_e(\d+)_g([\d.]+)\.npy", fn).groups()
        Mr = np.load(fn).astype(float); Mr /= Mr.sum(1, keepdims=True)
        U = util(Mr, pi, D)
        mechs = {f"ROCAP-eta{eta}": (float(gamma), Mr)}
        mechs["GEM"] = match(lambda e: graph_exponential(D, e), U, pi, D, 1e-5, 1.0)
        mechs["GEM+remap"] = match(lambda e: remap(graph_exponential(D, e), pi, D), U, pi, D, 1e-5, 1.0)
        if d.xy is not None:
            mechs["PL-proj+remap"] = match(lambda e: remap(planar_laplace(d.xy, e), pi, D), U, pi, D, 1e-5, 1.0, iters=18)
        mechs["coin"] = match(lambda p: coin(D, pi, p), U, pi, D, 1e-4, 1.0, decreasing=False)
        for name, (param, M) in mechs.items():
            t = time.time(); r = np.random.default_rng(seed + 1)
            row = dict(dataset=ds, matched_to=f"eta{eta}_g{gamma}", mech=name, param=param,
                       util=util(M, pi, D), cap0=worst_cap(M, pi, D, 0.0), cap200=worst_cap(M, pi, D, 200.0))
            row.update(evaluate_trajectories(M, d, trips, r, attacks=("filter", "smooth", "viterbi", "smooth2"), so=so))
            row.update(poi_inference(M, d, r)); row.update(reidentify(M, d, r, max_trips=1000))
            row.update(downstream_utility(M, d, trips, r))
            row["util_traj"] = row["util"]; row["util"] = util(M, pi, D)   # util = matched train-prior distortion
            row["secs"] = time.time() - t
            f.write(json.dumps(row, default=float) + "\n"); f.flush()
            print(f"{name:14s} matched {eta}/{gamma}: U={row['util']:.0f} Utrips={row['util_traj']:.0f} filt={row['filter']:.0f} "
                  f"smooth={row['smooth']:.0f} s2={row['smooth2']:.0f} poi200={row['poi_succ200']:.2f} "
                  f"reid={row['reid_top1']:.3f} cap0={row['cap0']:.2f}", flush=True)
    f.close()


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 400)
