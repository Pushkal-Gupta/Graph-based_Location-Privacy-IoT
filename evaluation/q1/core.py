"""
Q1-revision evaluation core: data loading with a train/test split, dense
whole-graph mechanisms, and exact whole-graph privacy metrics.

Design decisions (answering the TMC reviews):
  * Every mechanism is a dense row-stochastic N x N matrix M[v, o] = P(o | v)
    over the WHOLE graph, and every metric is computed exactly against an
    adversary who reasons over the whole graph. (The TMC version scored
    mechanisms inside MIRAGE's own regions, which favours MIRAGE.)
  * The prior/mobility model are estimated on a TRAINING period and the
    metrics weight by the TEST-period occupancy (prior shift is real).
  * Privacy is reported as a suite (R2, R3): expected error, prior-relative
    advantage, radius-r reconstruction success/advantage, Bayes vulnerability
    / min-entropy leakage (identification), and the realised metric-DP level.
"""
import os, json, time
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

_HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.abspath(os.path.join(_HERE, "..", ".."))
PROC = os.path.join(BASE, "data", "processed_data")
CACHE = os.path.join(_HERE, "cache"); os.makedirs(CACHE, exist_ok=True)
OUT = os.path.join(_HERE, "results"); os.makedirs(OUT, exist_ok=True)

DATASETS = {
    "geolife": dict(csv="device_locations_real.csv", nodes="real_graph_nodes.json",
                    edges="real_graph_edges.json", utm="real_graph_nodes_utm.npy", city="Beijing"),
    "tdrive": dict(csv="device_locations_tdrive.csv", nodes="real_graph_nodes.json",
                   edges="real_graph_edges.json", utm="real_graph_nodes_utm.npy", city="Beijing"),
    "tdrive_large": dict(csv="device_locations_tdrive_large.csv", nodes="bjl_graph_nodes.json",
                         edges="bjl_graph_edges.json", utm="bjl_graph_nodes_utm.npy", city="Beijing (full)"),
    "nyc": dict(csv="device_locations_nyc.csv", nodes="nyc_graph_nodes.json",
                edges="nyc_graph_edges.json", utm="nyc_graph_nodes_utm.npy", city="New York"),
    "porto": dict(csv="device_locations_porto.csv", nodes="porto_graph_nodes.json",
                  edges="porto_graph_edges.json", utm="porto_graph_nodes_utm.npy", city="Porto"),
}


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
class Data:
    """Graph + train/test priors + mobility + test trajectories for one dataset."""

    def __init__(self, name, train_frac=0.7, window_s=60, max_rows=None):
        cfg = DATASETS[name]
        self.name, self.city = name, cfg["city"]
        with open(os.path.join(PROC, cfg["nodes"])) as f:
            nodes = json.load(f)
        self.node_ids = [str(n["id"]) for n in nodes]
        self.idx = {n: i for i, n in enumerate(self.node_ids)}
        self.N = len(self.node_ids)
        utm_p = os.path.join(PROC, cfg["utm"])
        self.xy = np.load(utm_p) if os.path.exists(utm_p) else None
        self.D = self._distances(cfg)
        self._load_mobility(cfg, train_frac, window_s, max_rows)

    def _distances(self, cfg):
        p = os.path.join(CACHE, f"D_{cfg['nodes'].split('_')[0]}.npy")
        if os.path.exists(p):
            return np.load(p)
        with open(os.path.join(PROC, cfg["edges"])) as f:
            edges = json.load(f)
        r, c, w = [], [], []
        for e in edges:
            s, t = str(e["source"]), str(e["target"])
            if s in self.idx and t in self.idx:
                i, j = self.idx[s], self.idx[t]
                r += [i, j]; c += [j, i]; w += [float(e["distance"])] * 2
        D = dijkstra(csr_matrix((w, (r, c)), shape=(self.N, self.N)), directed=False)
        fin = np.isfinite(D)
        D[~fin] = D[fin].max() * 2.0           # disconnected pieces: far apart
        np.save(p, D)
        return D

    def _load_mobility(self, cfg, train_frac, window_s, max_rows):
        p = os.path.join(CACHE, f"mob_{self.name}_w{window_s}.npz")
        if os.path.exists(p):
            z = np.load(p, allow_pickle=True)
            self.prior_train, self.prior_test = z["prior_train"], z["prior_test"]
            self.T = z["T"]; self.split_date = str(z["split_date"])
            self.test_seqs = list(z["test_seqs"]); self.test_users = list(z["test_users"])
            self.train_seqs = list(z["train_seqs"]); self.train_users = list(z["train_users"])
            self.seq_times = list(z["seq_times"])
            return
        t0 = time.time()
        df = pd.read_csv(os.path.join(PROC, cfg["csv"]), dtype={"user_id": str, "location_id": str},
                         nrows=max_rows)
        df["v"] = df["location_id"].map(self.idx)
        df = df.dropna(subset=["v"]); df["v"] = df["v"].astype(np.int32)
        df["ts"] = pd.to_datetime(df["date"] + " " + df["time"]).astype("int64") // 10**9
        # split at the date by which train_frac of all RECORDS have occurred
        dc = df["date"].value_counts().sort_index()
        split = dc.index[int(np.searchsorted(dc.cumsum().to_numpy(), train_frac * len(df)))]
        tr = df[df["date"] < split]; te = df[df["date"] >= split]
        prior_tr = np.bincount(tr["v"], minlength=self.N).astype(float) + 1e-9
        prior_te = np.bincount(te["v"], minlength=self.N).astype(float) + 1e-9
        prior_tr /= prior_tr.sum(); prior_te /= prior_te.sum()

        def to_seqs(part):
            part = part.sort_values(["user_id", "ts"])
            part = part.assign(b=part["ts"] // window_s)
            part = part.drop_duplicates(["user_id", "b"], keep="last")
            seqs, users, times = [], [], []
            for u, g in part.groupby("user_id", sort=False):
                v = g["v"].to_numpy(); b = g["b"].to_numpy()
                # split into trips at gaps > 10 windows
                cut = np.where(np.diff(b) > 10)[0] + 1
                for vs, bs in zip(np.split(v, cut), np.split(b, cut)):
                    if len(vs) >= 8:
                        seqs.append(vs.astype(np.int32)); users.append(u); times.append(bs * window_s)
            return seqs, users, times

        tr_seqs, tr_users, _ = to_seqs(tr)
        te_seqs, te_users, te_times = to_seqs(te)
        # first-order transition counts on training trips (Laplace on graph neighbours only)
        cnt = np.zeros((self.N, self.N))
        for s in tr_seqs:
            np.add.at(cnt, (s[:-1], s[1:]), 1.0)
        self.prior_train, self.prior_test, self.split_date = prior_tr, prior_te, str(split)
        self.T = self.smooth_T(cnt)
        self.train_seqs, self.train_users = tr_seqs, tr_users
        self.test_seqs, self.test_users, self.seq_times = te_seqs, te_users, te_times
        np.savez_compressed(p, prior_train=prior_tr, prior_test=prior_te, T=self.T,
                            split_date=split, test_seqs=np.array(te_seqs, dtype=object),
                            test_users=np.array(te_users), train_seqs=np.array(tr_seqs, dtype=object),
                            train_users=np.array(tr_users), seq_times=np.array(te_times, dtype=object))
        print(f"[{self.name}] mobility built in {time.time()-t0:.0f}s: split {split}, "
              f"{len(tr_seqs)} train / {len(te_seqs)} test trips")

    def smooth_T(self, cnt, alpha=0.1, reach_m=1500.0):
        """Row-normalised transitions with smoothing restricted to nodes within
        reach_m (a vehicle cannot teleport across the city in one step)."""
        K = (self.D <= reach_m).astype(float) * alpha
        T = cnt + K
        return T / T.sum(1, keepdims=True)


# ----------------------------------------------------------------------------
# Exact whole-graph snapshot metrics
# ----------------------------------------------------------------------------
def snapshot_metrics(M, prior, D, radii=(100, 200, 500), prior_eval=None, mask=None):
    """Exact metrics of mechanism M (N x N, rows sum to 1) against the optimal
    Bayesian adversary who knows M and `prior` (the adversary's prior). Errors
    are weighted by `prior_eval` (defaults to `prior`); when they differ, the
    adversary is misspecified (prior shift).

    Returns dict with:
      util       expected distortion E[d(v,o)]
      err        expected error of the min-expected-distance (Bayes) estimator
      err0       error of the best estimator that ignores o (prior only)
      adv        prior-relative advantage (err0 - err) / err0  in [0,1]
      succ_r     P[d(v, h_r(o)) <= r] for the success-maximising estimator h_r
      succ0_r    same without o;   radv_r = succ_r - succ0_r
      vuln, vuln0  Bayes vulnerability (prob. of guessing the exact node)
      mel        min-entropy leakage log2(vuln / vuln0)   [bits]
    """
    pe = prior if prior_eval is None else prior_eval
    J_adv = prior[:, None] * M                      # adversary's joint (v, o)
    J_true = pe[:, None] * M                        # true joint
    out = {}
    out["util"] = float((J_true * D).sum())
    # Bayes estimate per observation: argmin_h sum_v J_adv[v,o] d(h,v)
    C = D @ J_adv                                   # (h, o)
    h_star = C.argmin(0)
    out["err"] = float((J_true * D[:, h_star]).sum())   # D[v, h*(o)]
    h0 = int((D @ prior).argmin())
    out["err0"] = float(pe @ D[:, h0])
    out["adv"] = (out["err0"] - out["err"]) / out["err0"] if out["err0"] > 0 else 0.0
    for r in radii:
        B = (D <= r).astype(float)
        S = B @ J_adv                               # (h, o) prob mass within r
        hr = S.argmax(0)
        out[f"succ_{r}"] = float((J_true * B[:, hr]).sum())
        h0r = int((B @ prior).argmax())
        out[f"succ0_{r}"] = float(pe @ B[:, h0r])
        out[f"radv_{r}"] = out[f"succ_{r}"] - out[f"succ0_{r}"]
    vmax = J_adv.argmax(0)
    out["vuln"] = float(J_true[vmax, np.arange(M.shape[1])].sum())
    out["vuln0"] = float(pe[int(prior.argmax())])
    out["mel"] = float(np.log2(max(out["vuln"], 1e-300) / out["vuln0"]))
    out["h_star"] = h_star
    return out


def realised_geoind_eps(M, D, pairs_within=None, floor=1e-12):
    """Smallest eps such that M(o|v) <= exp(eps d(v,v')) M(o|v') for all v, v', o
    (restricted to pairs with d <= pairs_within, if given). inf if some output
    has zero probability for one input and positive for another."""
    N = M.shape[0]
    L = np.log(np.maximum(M, floor))
    eps = 0.0
    for v in range(N):
        dv = D[v]
        sel = np.arange(N) if pairs_within is None else np.where((dv <= pairs_within) & (dv > 0))[0]
        sel = sel[sel != v]
        if len(sel) == 0: continue
        diff = (L[v][None, :] - L[sel]).max(1)
        if np.any((M[v][None, :] > floor) & (M[sel] <= floor)):
            return float("inf")
        eps = max(eps, float((diff / dv[sel]).max()))
    return eps


def check_stochastic(M, tol=1e-6):
    assert M.min() >= -tol, "negative entries"
    assert np.allclose(M.sum(1), 1.0, atol=1e-5), "rows do not sum to 1"
    return True
