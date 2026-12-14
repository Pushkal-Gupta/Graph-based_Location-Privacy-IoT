"""Identification-type attacks (R2/R3: 'DP hides identification, not distance').

poi_inference   For each test user, the sensitive POI is their most visited node in the
                test period. The adversary pools the per-report posteriors of all of that
                user's releases (prior x likelihood) and outputs the argmax of the pooled
                posterior. Success = estimate within r metres (graph distance). Reported
                with the prior-only success (guess the global prior mode) for advantage.

reidentify      Linking attack: user profiles p_u = visit distribution of user u in the
                TRAINING period (Laplace-smoothed toward the prior). A released test trip
                o_1..o_L is attributed to argmax_u sum_t log sum_v p_u(v) M[v,o_t].
                Top-1 / top-5 accuracy vs the 1/U random baseline.
"""
import numpy as np
from traj_attacks import sample_release


def poi_inference(M, data, rng, radii=(200, 500), min_reports=20, max_reports=2000):
    D, pi = data.D, data.prior_train
    by_user = {}
    for s, u in zip(data.test_seqs, data.test_users):
        by_user.setdefault(u, []).append(np.asarray(s))
    h_prior = int(pi.argmax())
    hits = {r: [] for r in radii}; hits0 = {r: [] for r in radii}
    logM = np.log(M + 1e-300)
    for u, ss in by_user.items():
        x = np.concatenate(ss)
        if len(x) < min_reports: continue
        poi = np.bincount(x).argmax()
        if len(x) > max_reports: x = rng.choice(x, max_reports, replace=False)
        o = sample_release(M, x, rng)
        # pooled posterior: sum_t P(v | o_t)
        P = pi[:, None] * M[:, o]
        P /= P.sum(0, keepdims=True) + 1e-300
        est = int(P.sum(1).argmax())
        for r in radii:
            hits[r].append(D[est, poi] <= r); hits0[r].append(D[h_prior, poi] <= r)
    return {f"poi_succ{r}": float(np.mean(hits[r])) for r in radii} | \
           {f"poi_succ0_{r}": float(np.mean(hits0[r])) for r in radii} | {"poi_users": len(hits[radii[0]])}


def reidentify(M, data, rng, alpha=0.05, max_trips=3000, min_train=50):
    pi = data.prior_train; N = data.N
    prof = {}
    for s, u in zip(data.train_seqs, data.train_users):
        prof.setdefault(u, []).append(np.asarray(s))
    users = [u for u, ss in prof.items() if sum(len(s) for s in ss) >= min_train]
    uidx = {u: i for i, u in enumerate(users)}
    P = np.stack([np.bincount(np.concatenate(prof[u]), minlength=N) for u in users]).astype(float)
    P = (1 - alpha) * P / P.sum(1, keepdims=True) + alpha * pi        # (U, N)
    test = [(np.asarray(s), uidx[u]) for s, u in zip(data.test_seqs, data.test_users) if u in uidx]
    if len(test) > max_trips:
        test = [test[i] for i in rng.choice(len(test), max_trips, replace=False)]
    top1 = top5 = 0
    for s, ui in test:
        o = sample_release(M, s, rng)
        L = np.log(P @ M[:, o] + 1e-300).sum(1)                        # (U,)
        rank = (L > L[ui]).sum()
        top1 += rank == 0; top5 += rank < 5
    n = len(test)
    return {"reid_top1": top1 / n, "reid_top5": top5 / n, "reid_rand": 1 / len(users),
            "reid_users": len(users), "reid_trips": n}
