"""Re-solve every ROCAP result whose certified gap exceeds TOL with column generation
(capped_lp_cg), overwrite its saved mechanism and its row in results/snapshot_<ds>.jsonl.
Run after the snapshot sweeps have finished (it rewrites the jsonl files)."""
import os, json, time, sys
import numpy as np
from core import Data
from capped import ball_patterns, capped_lp_cg, worst_cap
from run_snapshot import evaluate, OUT

TOL = 0.005
for ds in sys.argv[1:]:
    fn = os.path.join(OUT, f"snapshot_{ds}.jsonl")
    rows = [json.loads(l) for l in open(fn) if l.strip()]
    todo = [i for i, r in enumerate(rows) if r.get("cert_gap", 0) > TOL]
    if not todo: print(ds, "nothing to do"); continue
    d = Data(ds); pi, D = d.prior_train, d.D
    pats = {}
    for i in todo:
        r = rows[i]; eta, gamma = r["eta"], r["gamma"]
        if eta not in pats: pats[eta] = ball_patterns(D, D, eta, return_reps=True)
        t = time.time()
        M, u, lb, rnd, nv = capped_lp_cg(D, pi, eta, gamma, *pats[eta], K=r["K"])
        new = evaluate(r["mech"], gamma, M, d, dict(eta=eta, gamma=gamma, kappa=r["kappa"], K=r["K"], U_lp=u, LB=lb,
                       cert_gap=(u - lb) / u, secs=r["secs"] + time.time() - t, cg_rounds=rnd + 1, n_vars=nv))
        rows[i] = new
        np.save(os.path.join(OUT, f"M_{ds}_rocap_e{int(eta)}_g{gamma}.npy"), M.astype(np.float32))
        print(ds, r["mech"], gamma, f"gap {100*r['cert_gap']:.2f}% -> {100*new['cert_gap']:.2f}%", flush=True)
    with open(fn, "w") as f:
        for r in rows: f.write(json.dumps(r, default=float) + "\n")
