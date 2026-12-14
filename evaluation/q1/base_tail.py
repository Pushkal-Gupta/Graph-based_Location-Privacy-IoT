"""Baseline share of releases above 2*gamma (design-prior adversary, test-period weights)
at the distortion of ROCAP(eta=200, gamma). Usage: python base_tail.py <ds> <gamma>"""
import sys, os, json
import numpy as np
from core import Data
from mechanisms import graph_exponential
from run_snapshot import remap
from run_traj import match
from optgeo import disclosure
ds, g = sys.argv[1], float(sys.argv[2]); d = Data(ds); D, pi, pe = d.D, d.prior_train, d.prior_test
U = next(json.loads(l)["util_in"] for l in open(f"results/snapshot_{ds}.jsonl") if json.loads(l)["mech"] == "ROCAP-eta200" and abs(json.loads(l)["param"] - g) < 1e-9)
out = dict(ds=ds, gamma=g, U=U)
for name, b in (("GEM", lambda e: graph_exponential(D, e)), ("GEM+remap", lambda e: remap(graph_exponential(D, e), pi, D))):
    e, M = match(b, U, pi, D, 1e-5, 0.5)
    out[name] = disclosure(M, pi, pe, D, 200.0, ts=(2 * g,))[f"tail{2*g}"]
print(out); open(f"results/basetail_{ds}_{g}.json", "w").write(json.dumps(out))
