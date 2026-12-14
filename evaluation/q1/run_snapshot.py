"""Main snapshot experiment: privacy-utility frontiers of ROCAP and named baselines on the
whole graph, exact metrics, mechanism designed on the TRAIN prior, evaluated on the TEST
prior (temporal shift) and also on the train prior (in-model).

Usage: python run_snapshot.py <dataset> [K]
Writes results/snapshot_<dataset>.jsonl (one line per mechanism x parameter).
"""
import sys, os, json, time
import numpy as np
from core import Data, snapshot_metrics
from mechanisms import graph_exponential, planar_laplace, kcloak
from capped import kappa, ball_patterns, capped_lp, capped_lp_cg, certify_capped, worst_cap

OUT = os.path.join(os.path.dirname(__file__), "results"); os.makedirs(OUT, exist_ok=True)
ETAS = tuple(float(x) for x in os.environ.get("ROCAP_ETAS", "0,200").split(","))


def remap(M, pi, D):
    """Bayesian remapping (Chatzikokolakis et al. PoPETs'17): replace each release by the
    posterior graph-median; optimal post-processing for expected distortion."""
    J = pi[:, None] * M
    r = (D @ J).argmin(0)
    R = np.zeros_like(M); R[np.arange(M.shape[1]), r] = 1.0
    return M @ R


def coin(D, pi, p):
    """Oya et al. CCS'17 coin mechanism: true node w.p. 1-p, prior median w.p. p."""
    h0 = int((D @ pi).argmin()); N = len(pi)
    M = (1 - p) * np.eye(N); M[:, h0] += p
    return M


def evaluate(name, param, M, d, extra=None):
    pi, pt, D = d.prior_train, d.prior_test, d.D
    row = dict(dataset=d.name, mech=name, param=param)
    for tag, pe in (("in", pi), ("test", pt)):
        m = snapshot_metrics(M, pi, D, radii=(0, 200, 500), prior_eval=pe)
        m.pop("h_star")
        row.update({f"{k}_{tag}": v for k, v in m.items()})
    for eta in ETAS:
        row[f"cap{int(eta)}_in"] = worst_cap(M, pi, D, eta)
        row[f"cap{int(eta)}_test"] = worst_cap(M, pt, D, eta)
    if extra: row.update(extra)
    return row


def main(dsname, K=40):
    d = Data(dsname); pi, D, N = d.prior_train, d.D, d.N
    f = open(os.path.join(OUT, f"snapshot_{dsname}.jsonl"), "a")
    def emit(row):
        f.write(json.dumps(row, default=float) + "\n"); f.flush()
        print(row["mech"], row["param"], f"U={row['util_test']:.0f} err={row['err_test']:.0f} "
              f"adv={row['adv_test']:.3f} cap0={row['cap0_in']:.3f} cap200={row['cap200_in']:.3f}", flush=True)

    # ROCAP: global support-restricted capped LP, two radii, gamma grid
    for eta in ETAS:
        pats, reps = ball_patterns(D, D, eta, return_reps=True)
        k0 = kappa(D, pi, eta)
        for gamma in [g for g in tuple(float(x) for x in os.environ.get("ROCAP_GAMMAS", "0.02,0.03,0.05,0.075,0.1,0.15,0.2,0.3,0.5").split(",")) if g >= max(0.05, 1.5 * k0)]:
            t = time.time()
            M, u, lb, rnd, nv = capped_lp_cg(D, pi, eta, gamma, pats, reps, K=K)
            if M is None:
                print("ROCAP infeasible", eta, gamma, flush=True); continue
            secs = time.time() - t
            emit(evaluate(f"ROCAP-eta{int(eta)}", gamma, M, d,
                          dict(eta=eta, gamma=gamma, kappa=k0, K=K, U_lp=u, LB=lb,
                               cert_gap=(u - lb) / u, secs=secs, cg_rounds=rnd + 1, n_vars=nv)))
            np.save(os.path.join(OUT, f"M_{dsname}_rocap_e{int(eta)}_g{gamma}.npy"), M.astype(np.float32))
    # Baselines
    for eps in (0.0005, 0.001, 0.002, 0.004, 0.008, 0.016):
        Mg = graph_exponential(D, eps)
        emit(evaluate("GEM", eps, Mg, d))
        emit(evaluate("GEM+remap", eps, remap(Mg, pi, D), d))
    if d.xy is not None:
        for eps in (0.001, 0.002, 0.004, 0.008, 0.016):
            Mp = planar_laplace(d.xy, eps)
            emit(evaluate("PL-proj", eps, Mp, d))
            emit(evaluate("PL-proj+remap", eps, remap(Mp, pi, D), d))
        n_users = 10_000
        for k in (5, 10, 20, 50, 100):
            emit(evaluate("kcloak", k, kcloak(d.xy, pi, k, n_users)[0], d))
    for p in (0.25, 0.5, 0.75, 0.9):
        emit(evaluate("coin", p, coin(D, pi, p), d))
    f.close()


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40)
