"""Figures 1-5 of the manuscript. Usage: python make_figures.py  (needs the cached distance matrix and stored mechanism)"""
import json, glob, os, sys
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.collections import LineCollection

HERE = os.path.dirname(os.path.abspath(__file__)); Q1 = os.path.join(HERE, "..", "..", "evaluation", "q1")
sys.path.insert(0, Q1); FIG = os.path.join(HERE, "figures"); os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman"], "mathtext.fontset": "stix", "font.size": 9,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.7, "pdf.fonttype": 42})
NAVY, INK, GREY = "#1F3864", "#222222", "#F2F4F8"
BLUE, ORANGE, AQUA, YELLOW, MAG, LB = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6b7280"
W = 6.27
NAME = {"porto": "Porto", "tdrive": "Beijing (T-Drive)", "geolife": "Beijing (GeoLife)"}; DS = ["porto", "tdrive", "geolife"]


def load(p): return [json.loads(l) for f in sorted(glob.glob(os.path.join(Q1, "results", p))) for l in open(f) if l.strip()]


def save(fig, n):
    for ext, kw in (("pdf", {}), ("png", {"dpi": 400}), ("tif", {"dpi": 600, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(os.path.join(FIG, f"{n}.{ext}"), facecolor="white", **kw)
    plt.close(fig)


def workflow():
    fig = plt.figure(figsize=(W, 2.7)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    def box(x, y, w, h, t, body, fc=GREY, ls="-"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012", fc=fc, ec=NAVY, lw=0.9, ls=ls))
        ax.text(x + w / 2, y + h - 0.035, t, ha="center", va="top", fontsize=9, weight="bold", color=NAVY)
        ax.text(x + 0.012, y + h - 0.14, body, ha="left", va="top", fontsize=7.7, color=INK, linespacing=1.45)
    def arr(p, q): ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=9, lw=1, color=NAVY))
    y, h, w = 0.29, 0.69, 0.222
    xs = [0.012, 0.264, 0.516, 0.766]
    box(xs[0], y, w, h, "1. City data", "Road graph (OpenStreetMap)\nGPS reports or check-ins\nsnapped to intersections\n\nEarlier 70% of records:\nprior $\\pi$, mobility model\nLater 30%: evaluation")
    box(xs[1], y, w, h, "2. Operator's choice", "Radius $\\eta$ (e.g. 200 m)\nCap level $\\gamma$ (e.g. 0.1)\n\n“After any report, nobody\ncan place the user within\n$\\eta$ metres with probability\nabove $\\gamma$.”")
    box(xs[2], y, w, h, "3. RoCap", "Linear program: least road\ndistortion under the cap\nRows and columns added\nuntil certified near-optimal\n\nOffline: one table per city\nOnline: one LP per report")
    box(xs[3], y, w, h, "4. Evaluation", "Baselines at equal distortion\n\nSingle release\nPrior that has drifted\nSequences of reports\nHome and trip identification\nTraffic statistics")
    for a, b in zip(xs, xs[1:]): arr((a + w + 0.005, y + h / 2), (b - 0.005, y + h / 2))
    box(0.012, 0.03, 0.976, 0.21, "Mechanisms compared on the same graph, prior and distortion", "", fc="white", ls="--")
    ax.text(0.5, 0.088, "graph exponential mechanism (GEM)  ·  GEM + Bayesian remapping  ·  planar Laplace + remapping  ·  cloaking  ·  optimal GeoGI  ·  coin",
            ha="center", va="center", fontsize=7.4, color=INK)
    save(fig, "Figure_2")


def belief():
    """Posterior after one release on the Porto graph for three mechanisms of equal distortion."""
    from core import Data
    d = Data("porto"); D, pi = np.asarray(d.D, dtype=np.float64), np.asarray(d.prior_train, dtype=np.float64)
    pi = pi / pi.sum(); n = len(pi)
    R = np.load(os.path.join(Q1, "results", "M_porto_rocap_e200_g0.1.npy")).astype(np.float64); R /= R.sum(1, keepdims=True)
    U = float((pi[:, None] * R * D).sum()); lo, hi = 1e-4, 5e-2
    def gem(e):
        M = np.exp(-e * D / 2); return M / M.sum(1, keepdims=True)
    for _ in range(40):
        m = (lo * hi) ** .5
        if (pi[:, None] * gem(m) * D).sum() > U: lo = m
        else: hi = m
    G = gem(m); h0 = int(np.argmin(pi @ D)); p = U / float(pi @ D[:, h0])
    B = (D <= 200)
    def post(M, o): x = pi * M[:, o]; return x / x.sum()
    ball = lambda x: (B @ x)
    # true location: the visit-weighted median of GEM's disclosure when the location itself is released
    disc = np.array([ball(post(G, v)).max() for v in range(n)]); o_ = np.argsort(disc); v = int(o_[np.searchsorted(np.cumsum(pi[o_]), .5)])
    eye = np.zeros(n); eye[v] = 1
    ro = int(np.argmax(R[v])); go = int(np.argmax(G[v]))
    cases = [("Coin mechanism", eye, v), ("GEM", post(G, go), go), ("RoCap", post(R, ro), ro)]
    xy = np.load(os.path.join(HERE, "..", "..", "data", "processed_data", "porto_graph_nodes_utm.npy"))
    E = json.load(open(os.path.join(HERE, "..", "..", "data", "processed_data", "porto_graph_edges.json")))
    e0 = E[0]; pair = (lambda e: (e["source"], e["target"])) if isinstance(e0, dict) and "source" in e0 else ((lambda e: (e["u"], e["v"])) if isinstance(e0, dict) else (lambda e: (e[0], e[1])))
    seg = [(xy[int(a)], xy[int(b)]) for a, b in map(pair, E)]
    fig, axs = plt.subplots(1, 3, figsize=(W, 2.45)); info = {}
    for ax, (t, x, o) in zip(axs, cases):
        c = int(np.argmax(ball(x))); info[t] = (round(float(ball(x).max()), 3), int((x > 1e-3).sum()), round(float(D[v, o])))
        ax.add_collection(LineCollection(seg, colors="#c9ced6", lw=0.5, zorder=1)); k = x > 1e-4
        ax.scatter(*xy[k].T, s=420 * x[k], color=BLUE, alpha=.75, lw=0, zorder=2)
        ax.plot(*xy[v], "x", color="#c0392b", ms=6, mew=1.6, zorder=4); ax.plot(*xy[o], "o", mfc="none", mec=INK, ms=9, mew=0.9, zorder=3)
        r = 1500; ax.set_xlim(xy[v][0] - r, xy[v][0] + r); ax.set_ylim(xy[v][1] - r, xy[v][1] + r); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values(): s.set_visible(True); s.set_color("#9aa3af")
        ax.set_title(t, fontsize=9.5, color=NAVY, weight="bold", pad=3)
        ax.set_xlabel(f"best 200 m guess is right\nwith probability {ball(x).max():.2f}", fontsize=8.8, labelpad=3)
    axs[0].plot([xy[v][0] - 1350, xy[v][0] - 850], [xy[v][1] - 1330] * 2, color=INK, lw=1.4); axs[0].text(xy[v][0] - 1100, xy[v][1] - 1270, "500 m", ha="center", va="bottom", fontsize=7.5)
    fig.subplots_adjust(left=.01, right=.99, top=.91, bottom=.16, wspace=.05)
    print("belief: vertex", v, "U", round(U, 1), "eps/km", round(1000 * m, 2), "coin p", round(p, 4), "median GEM disclosure", round(float(disc[v]), 3), info)
    save(fig, "Figure_1")


def legend(fig, ax, ncol, y=1.0):
    h, l = ax.get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=ncol, fontsize=8, frameon=False, bbox_to_anchor=(.5, y), handletextpad=.4, columnspacing=1.2)


def frontier():
    S = load("snapshot_*.jsonl"); fig, axs = plt.subplots(1, 3, figsize=(W, 2.6), sharey=True)
    st = {"ROCAP-eta200": (BLUE, "o", "RoCap"), "GEM": (ORANGE, "^", "GEM"), "GEM+remap": (AQUA, "v", "GEM+remap"),
          "PL-proj+remap": (YELLOW, "D", "PL-proj+remap"), "kcloak": (MAG, "s", "Cloaking")}
    for ax, ds in zip(axs, DS):
        for m, (c, k, lab) in st.items():
            r = sorted([x for x in S if x["dataset"] == ds and x["mech"] == m], key=lambda x: x["util_test"])
            ax.plot([x["util_test"] for x in r], [x["cap200_in"] for x in r], marker=k, color=c, ms=4.2, lw=1.4, label=lab)
        ax.set_xscale("log"); ax.set_ylim(0, 1.04); ax.set_title(NAME[ds], fontsize=9); ax.grid(alpha=.25, lw=.5); ax.tick_params(labelsize=8)
    axs[1].set_xlabel("Expected distortion (m)"); axs[0].set_ylabel("Worst-case 200 m disclosure")
    legend(fig, axs[0], 5); fig.tight_layout(rect=(0, 0, 1, .92), pad=.4); save(fig, "Figure_3")


def reest():
    Rr = load("reest_*.jsonl"); fig, axs = plt.subplots(1, 3, figsize=(W, 2.35), sharey=True)
    st = {"static": (ORANGE, "o", "Training prior"), "expanding": (AQUA, "s", "All earlier data"), "recent": (BLUE, "^", "Most recent data")}
    for ax, ds in zip(axs, DS):
        for p, (c, k, lab) in st.items():
            r = sorted([x for x in Rr if x["dataset"] == ds and x["policy"] == p], key=lambda x: x["chunk"])
            ax.plot([x["chunk"] + 1 for x in r], [100 * x["p_over_2x"] for x in r], marker=k, color=c, ms=4.8, lw=1.6, label=lab)
        ax.set_xticks([1, 2, 3]); ax.set_xlim(.8, 3.2); ax.set_ylim(0, 102); ax.set_title(NAME[ds], fontsize=9); ax.grid(alpha=.25, lw=.5); ax.tick_params(labelsize=8)
    axs[1].set_xlabel("Part of the evaluation period (in time order)"); axs[0].set_ylabel("Reports above $2\\gamma$ (%)")
    legend(fig, axs[0], 3); fig.tight_layout(rect=(0, 0, 1, .91), pad=.4); save(fig, "Figure_4")


def online():
    O = [r for r in load("onlinerob_*.jsonl") if abs(r["gamma"] - .2) < 1e-9]; fig, axs = plt.subplots(1, 3, figsize=(W, 2.6), sharey=True)
    st = {"ROCAP-online-robust": (BLUE, "RoCap online, robust", ""), "ROCAP-online": (MAG, "RoCap online, single", "///"),
          "GEM": (ORANGE, "GEM", ""), "GEM+remap": (AQUA, "GEM+remap", ""), "GEM+adaptive-remap": (YELLOW, "GEM+adaptive remap", "")}
    adv = [("over_2g", "design"), ("over_2g_alt", "$\\lambda$=0.25"), ("over_2g_so", "2nd\norder"), ("over_2g_sox", "outside")]
    for ax, ds in zip(axs, DS):
        for k, (m, (c, lab, ht)) in enumerate(st.items()):
            r = [x for x in O if x["ds"] == ds and x["mech"] == m][-1]
            ax.bar([i + (k - 2) * .165 for i in range(4)], [100 * r[a] for a, _ in adv], width=.14, color=c, label=lab, hatch=ht, edgecolor="white", lw=0)
        ax.set_xticks(range(4)); ax.set_xticklabels([a for _, a in adv], fontsize=8); ax.set_title(NAME[ds], fontsize=9); ax.grid(axis="y", alpha=.25, lw=.5); ax.set_axisbelow(True); ax.tick_params(labelsize=8)
    axs[1].set_xlabel("Adversary's mobility model"); axs[0].set_ylabel("Reports above $2\\gamma$ (%)")
    legend(fig, axs[0], 3, 1.01); fig.tight_layout(rect=(0, 0, 1, .86), pad=.4); save(fig, "Figure_5")


if __name__ == "__main__":
    for f in (workflow, belief, frontier, reest, online): f()
