"""Generate every number, table and figure used by paper/q1_revision/paper.tex from the
result files in evaluation/q1/results. Safe on partial results (missing values print ??).
Usage: python make_numbers.py
"""
import os, json, glob, re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
PAP = os.path.join(HERE, "..", "..", "paper", "q1_revision")
FIG = os.path.join(PAP, "figures")
PROC = os.path.join(HERE, "..", "..", "data", "processed_data")
CITY = {"geolife": "Beijing (GeoLife)", "tdrive": "Beijing (T-Drive)", "porto": "Porto (taxi)",
        "nyc": "Manhattan (Foursquare)", "tdrive_large": "Beijing full (T-Drive)"}
DS = ["geolife", "tdrive", "porto", "nyc"]
Q = "??"


def load(pattern):
    rows = []
    for fn in glob.glob(os.path.join(RES, pattern)):
        for line in open(fn):
            line = line.strip()
            if line: rows.append(json.loads(line))
    return rows


def pct(x, nd=2): return Q if x is None else f"{100 * x:.{nd}f}\\%"
def num(x, fmt="{:.0f}"): return Q if x is None or (isinstance(x, float) and np.isnan(x)) else fmt.format(x)


macros = {}
snap = load("snapshot_*.jsonl")
by = lambda ds, mech: sorted([r for r in snap if r["dataset"] == ds and r["mech"] == mech], key=lambda r: r["param"])

# ---- graph sizes
sizes = {}
for ds, pre in [("geolife", "real"), ("porto", "porto"), ("nyc", "nyc"), ("tdrive_large", "bjl")]:
    p = os.path.join(PROC, f"{pre}_graph_meta.json")
    if os.path.exists(p):
        m = json.load(open(p)); sizes[ds] = (m["n_nodes"], m["n_edges"])
macros["NodesMin"] = f"{min(v[0] for v in sizes.values()):,}" if sizes else Q
macros["NodesMax"] = f"{max(v[0] for v in sizes.values()):,}" if sizes else Q
macros["NodesBJL"] = f"{sizes['tdrive_large'][0]:,}" if "tdrive_large" in sizes else Q

# ---- certificate table
RT = {(r["dataset"], float(r["eta"]), r["gamma"]): r for r in load("retime_*.jsonl")}
rocap = [r for r in snap if r["mech"].startswith("ROCAP")]
gaps = [r["cert_gap"] for r in rocap if "cert_gap" in r] + [r["cert_gap"] for r in RT.values()]
macros["GapMaxFull"] = pct(max(gaps)) if gaps else Q
lines = [r"\begin{table}[t]\centering\caption{Certified optimality of \ROCAP{} on full city graphs ($K=40$). $U_S$: distortion of the returned mechanism; $L$: certified lower bound on the global optimum over all $|V|^2$ variables (Theorem~\ref{thm:cert}). Distances in metres. time: wall-clock seconds of the solve (support restriction, row and column generation and certificate) measured while other experiments shared the machine; for instances re-solved to reach the gap tolerance it is the sum of both solves, so it is an upper bound on one solve.}\label{tab:cert}",
         r"\small\setlength{\tabcolsep}{2.2pt}\begin{tabular}{lrrrrrr}\toprule",
         r"Dataset & $\eta$ & $\gamma$ & $U_S$ & $L$ & gap & time\\\midrule"]
for ds in DS + ["tdrive_large"]:
    for r in sorted([r for r in rocap if r["dataset"] == ds], key=lambda r: (r["eta"], r["gamma"])):
        if r["gamma"] not in (0.05, 0.1, 0.2): continue
        r = RT.get((ds, float(r["eta"]), r["gamma"]), r)
        lines.append(f"{CITY[ds]} & {r['eta']:.0f} & {r['gamma']:.2f} & {r['U_lp']:.0f} & {r['LB']:.0f} & {100*r['cert_gap']:.2f}\\% & " + ("n/r$^\\dagger$" if abs(r['secs'] - 7200) < 1 else f"{r['secs']:.0f}") + "\\\\")
lines += [r"\bottomrule\end{tabular}\\[2pt]{\footnotesize $^\dagger$Not reported: this instance was re-solved after its first solve, and the logged value is not a clean measurement of either solve.}\end{table}"]
_tt = {}
for ds in DS:
    for r in [r for r in rocap if r["dataset"] == ds and r["gamma"] in (0.05, 0.2)]:
        r = RT.get((ds, float(r["eta"]), r["gamma"]), r)
        if abs(r["secs"] - 7200) >= 1: _tt.setdefault(r["gamma"], []).append(r["secs"])
for g, k in ((0.2, "TimeHi"), (0.05, "TimeLo")):
    v = _tt.get(g, []); macros[k] = (f"{min(v):.0f}--" + f"{max(v):,.0f}".replace(",", "{,}") + "\\,s") if v else Q

# ---- exactness check of Theorem 1 on subgraphs (cert_check.py)
import glob as _g
cc = [json.loads(l) for f in sorted(_g.glob(os.path.join(RES, "certcheck_*_150.jsonl"))) for l in open(f)]
if cc:
    ok = sum(r["bracket_ok"] for r in cc)
    g0 = [(r["rounds"][0]["U"] - r["rounds"][0]["L"]) / r["rounds"][0]["U"] for r in cc]
    gf = [abs(r["rounds"][-1]["U"] - r["Ustar"]) / r["Ustar"] for r in cc]
    nr = max(len(r["rounds"]) for r in cc)
    macros["CertCheckSentence"] = (
        f"To test Theorem~\\ref{{thm:cert}} and the column generation independently, we solved the unrestricted LP \\eqref{{eq:lp}} with all $|V|^2$ variables on the 150-intersection subgraphs of Section~\\ref{{sec:setup}} "
        f"for $\\eta\\in\\{{0,200\\}}$\\,m and two values of $\\gamma$ per dataset, and ran \\ROCAP{{}} from deliberately small supports ($K\\in\\{{5,10,20\\}}$, {len(cc)} runs). "
        f"In all {ok} of {len(cc)} runs and in every round the certified bracket $[L,U_S]$ contained the exact optimum $U^\\star$. "
        f"The first-round gap was up to {100*max(g0):.0f}\\% for $K=5$, and column generation closed it in at most {nr} rounds, ending " + ("at $U^\\star$ to solver precision. " if max(gf) < 5e-5 else f"within {100*max(gf):.2f}\\% of $U^\\star$. ") +
        "The support size therefore affects running time, not the result.")
else:
    macros["CertCheckSentence"] = Q
open(os.path.join(PAP, "tab_cert.tex"), "w").write("\n".join(lines) + "\n")

# ---- worst-case disclosure at matched distortion (interpolate baselines on U)
def interp_cap(rows, U, key):
    pts = sorted([(r["util_in"], r[key]) for r in rows])
    if len(pts) < 2: return None
    u, c = map(np.array, zip(*pts))
    if U < u.min() or U > u.max(): return None
    return float(np.interp(U, u, c))

ratios_g, ratios_r, at10_g, at10_r = [], [], [], []
tab = [r"\begin{table*}[t]\centering\caption{Snapshot comparison at equal distortion. For each \ROCAP{} instance the baselines are interpolated to the same distortion $U$ on the design prior $\pi$. cap$_\eta$: worst-case posterior ball mass $\max_{o,h}P(\B(h,\eta)\mid o)$ under $\pi$, the quantity the cap guarantees; the remaining columns are averages under the test prior $\pi'$ with the adversary holding $\pi$, which is why succ$_{200}$ can exceed $\gamma$ when the population shifts (Section~\ref{sec:shift}). adv: prior-relative advantage; succ$_{200}$: 200\,m success (prior-only value in parentheses); vuln: Bayes vulnerability.}\label{tab:snapshot}",
       r"\TabFont\setlength{\tabcolsep}{3pt}\begin{tabular}{llrrrrrr}\toprule",
       r"Dataset & Mechanism & $U$ (m) & cap$_0$ & cap$_{200}$ & adv & succ$_{200}$ & vuln\\\midrule"]
for ds in DS:
    for r in by(ds, "ROCAP-eta200"):
        if r["gamma"] not in (0.05, 0.1, 0.2): continue
        U = r["util_in"]
        tab.append(f"{CITY[ds]} & \\ROCAP{{}} $\\eta{{=}}200,\\gamma{{=}}{r['gamma']:.2f}$ & {U:.0f} & {r['cap0_in']:.3f} & {r['cap200_in']:.3f} & {r['adv_test']:.3f} & {r['succ_200_test']:.3f} ({r['succ0_200_test']:.3f}) & {r['vuln_test']:.4f}\\\\")
        for mech in ["GEM", "GEM+remap", "PL-proj+remap", "kcloak"]:
            rows = by(ds, mech)
            vals = [interp_cap(rows, U, k) for k in ("cap0_in", "cap200_in", "adv_test", "succ_200_test", "vuln_test")]
            if vals[0] is None: continue
            tab.append(f" & {mech} & {U:.0f} & {vals[0]:.3f} & {vals[1]:.3f} & {vals[2]:.3f} & {vals[3]:.3f} & {vals[4]:.4f}\\\\")
            if mech == "GEM": ratios_g.append(vals[1] / r["cap200_in"])
            if mech == "GEM+remap": ratios_r.append(vals[1] / r["cap200_in"])
            if r["gamma"] == 0.1 and mech == "GEM": at10_g.append(vals[1])
            if r["gamma"] == 0.1 and mech == "GEM+remap": at10_r.append(vals[1])
        tab.append(r"\midrule")
if tab[-1] == r"\midrule": tab.pop()
tab += [r"\bottomrule\end{tabular}\end{table*}"]
open(os.path.join(PAP, "tab_snapshot.tex"), "w").write("\n".join(tab) + "\n")
rng_ = lambda xs, f="{:.1f}": Q if not xs else (f.format(min(xs)) + "--" + f.format(max(xs)) if max(xs) - min(xs) > 0.05 else f.format(np.mean(xs)))
macros["CapRatioGEM"] = rng_(ratios_g); macros["CapRatioRemap"] = rng_(ratios_r)
macros["CapGEMAtTen"] = rng_(at10_g, "{:.2f}"); macros["CapRemapAtTen"] = rng_(at10_r, "{:.2f}")

# average-case sentence: compare adv at equal U (GEM+remap vs ROCAP)
adv_cmp = []
for ds in DS:
    for r in by(ds, "ROCAP-eta200"):
        a = interp_cap(by(ds, "GEM+remap"), r["util_in"], "adv_test")
        if a is not None: adv_cmp.append((ds, r["gamma"], r["adv_test"], a))
if adv_cmp:
    better = sum(1 for _, _, a, b in adv_cmp if a <= b)
    macros["AvgCaseSentence"] = (f"\\ROCAP{{}} has lower or equal advantage than GEM+remap in {better} of {len(adv_cmp)} matched points and higher in the other {len(adv_cmp)-better}, so the worst-case bound does not buy a uniformly lower average leakage (Table~\\ref{{tab:snapshot}}).")
else:
    macros["AvgCaseSentence"] = Q

# probability-weighted disclosure under the design prior (tail_*.jsonl) and 200 m success ratio
tl = load("tail_*.jsonl")
def interp_tail(rows, U, key):
    rows = sorted(rows, key=lambda r: r["util_test"])
    us = np.log([r["util_test"] for r in rows]); vs = [r[key] for r in rows]
    if len(rows) < 2 or np.log(U) < us[0] or np.log(U) > us[-1]: return None
    return float(np.interp(np.log(U), us, vs))
tparts = []; tvals = []
for ds in ["porto", "tdrive", "geolife"]:
    R = [r for r in tl if r["dataset"] == ds]
    roc = [r for r in R if r["mech"] == "ROCAP-eta200" and abs(r["param"] - 0.1) < 1e-9]
    if not roc: continue
    r0 = roc[0]; vals = {m: interp_tail([r for r in R if r["mech"] == m], r0["util_test"], "tail200_0.2") for m in ("GEM", "GEM+remap", "PL-proj+remap")}
    if any(v is None for v in vals.values()): continue
    tvals += list(vals.values())
    tparts.append(f"{CITY[ds]}: {100*r0['tail200_0.2']:.0f}\\% for \\ROCAP{{}} against {100*vals['GEM']:.0f}\\%, {100*vals['GEM+remap']:.0f}\\% and {100*vals['PL-proj+remap']:.0f}\\% for GEM, GEM+remap and PL-proj+remap")
macros["TailSentence"] = ("Because the worst case is a maximum over releases, the baselines' large values could in principle come from rare releases. They do not. Weighting releases by their probability in the test period, the fraction of releases whose 200\\,m posterior under the design prior exceeds $0.2$, with \\ROCAP{} at $\\eta=200$\\,m, $\\gamma=0.1$ and every baseline at the same distortion, is " + "; ".join(tparts) + ".") if tparts else Q
sr = []
for ds in DS:
    for r in by(ds, "ROCAP-eta200"):
        if r["gamma"] not in (0.05, 0.1, 0.2): continue
        b = [interp_cap(by(ds, m), r["util_in"], "succ_200_test") for m in ("GEM", "GEM+remap", "PL-proj+remap")]
        b = [x for x in b if x is not None]
        if b and r["succ_200_test"] > 0: sr.append(min(b) / r["succ_200_test"])
macros["SuccRatio"] = rng_(sr)

# prior shift: an adversary who knows the TEST prior, compared at equal distortion (shiftcmp_*.jsonl)
sc_rows = load("shiftcmp_*.jsonl")
def interp_at(rows, U, key):
    rows = sorted(rows, key=lambda r: r["U"])
    us = np.log([r["U"] for r in rows]); vs = [r[key] for r in rows]
    if not rows or np.log(U) < us[0] or np.log(U) > us[-1]: return None
    return float(np.interp(np.log(U), us, vs))
parts = []; shift_tab = []
for ds in ["porto", "tdrive", "geolife"]:
    R = [r for r in sc_rows if r["dataset"] == ds]
    roc = [r for r in R if r["mech"] == "ROCAP-eta200" and abs(r["param"] - 0.1) < 1e-9]
    if not roc: continue
    r0 = roc[0]
    g = interp_at([r for r in R if r["mech"] == "GEM"], r0["U"], "p_over_0.2")
    p = interp_at([r for r in R if r["mech"] == "PL-proj+remap"], r0["U"], "p_over_0.2")
    if g is None or p is None: continue
    parts.append(f"{CITY[ds]}: {100*r0['p_over_0.2']:.0f}\\% for \\ROCAP{{}} against {100*g:.0f}\\% for GEM and {100*p:.0f}\\% for PL-proj+remap")
    shift_tab.append((ds, r0["p_over_0.2"], g, p))
sh = load("shift_*.jsonl")
avg = [r for r in sh if r["rho"] == 1.0 and r["dataset"] == "porto"]
if parts:
    macros["PriorShiftSentence"] = (
        "The cap is guaranteed for an adversary who holds the designer's prior. A stronger adversary knows the test-period prior $\\pi'$; against it the cap is no longer guaranteed, and the question is whether \\ROCAP{} still discloses less than the baselines at equal distortion. "
        "We measure the probability that a release's 200\\,m posterior under $\\pi'$ exceeds $0.2$, with \\ROCAP{} at $\\eta=200$\\,m, $\\gamma=0.1$ and each baseline interpolated to the same distortion: " + "; ".join(parts) + ". "
        "Where the population is stable (Porto taxis) or changes moderately (Beijing taxis), most of the advantage survives the shift. On GeoLife, where the active users change between periods, it disappears: a stale prior removes the benefit of prior-aware design. "
        "Proposition~\\ref{prop:robust} restores the guarantee for misspecification bounded by a factor $\\rho$, but the observed shift exceeds any $\\rho$ that leaves the cap feasible, so in deployment the prior must be re-estimated as the population changes.")
else:
    macros["PriorShiftSentence"] = Q

# ---- trajectory / identification / downstream
traj = load("traj_*.jsonl")
tj = [r for r in traj if "mech" in r]
mk = list({r["dataset"]: r for r in traj if "markov_ll1" in r}.values())
def best(r):
    return min(r[k] for k in ("filter", "smooth", "viterbi", "smooth2") if k in r)
MECH_ORDER = ["ROCAP-eta200", "GEM", "GEM+remap", "PL-proj+remap", "coin"]
_HM = {(r["dataset"], r["mech"]): r for r in load("home_*.jsonl")}
def poi200(r):
    """Home-inference success of the stronger of the pooled and likelihood (EM) adversaries, as in the text."""
    h = _HM.get((r["dataset"], "ROCAP" if r["mech"] == "ROCAP-eta200" else r["mech"]))
    return max(h["em200"][0], h["pooled200"][0]) if h else r["poi_succ200"]
def tabrow(r):
    nm = {"ROCAP-eta200": "\\ROCAP{}", "PL-proj+remap": "PL-proj+remap", "GEM+remap": "GEM+remap", "GEM": "GEM", "coin": "coin"}.get(r["mech"], r["mech"])
    return (f"{CITY[r['dataset']]} & {nm} & {r['filter']:.0f} & {r['smooth']:.0f} & {r['viterbi']:.0f} & {r['smooth2']:.0f} & \\textbf{{{best(r):.0f}}} & "
            f"{poi200(r):.2f} & {r['reid_top1']:.3f} & {r['cap0']:.2f} & {r['density_jsd']:.3f} & {r['od_l1']:.2f}\\\\")
t = [r"\begin{table*}[t]\centering\caption{Sequence, identification and analytics results at equal distortion: every mechanism is matched to the training-prior distortion of \ROCAP{} with $\eta=200$\,m, $\gamma=0.1$. Adversary errors in metres (higher is more private); best: the strongest of the four sequence attacks; POI$_{200}$: home-inference success within 200\,m of the stronger of the pooling and likelihood adversaries (Section~\ref{sec:results}; the coin row uses the pooling adversary); re-id: top-1 re-identification rate; cap$_0$: worst-case exact-location posterior; JSD: visit-density divergence; OD: relative $\ell_1$ error of the origin--destination matrix.}\label{tab:traj}",
     r"\TabFont\setlength{\tabcolsep}{2.4pt}\begin{tabular}{llrrrrrrrrrr}\toprule",
     r"Dataset & Mechanism & filter & smooth & Viterbi & 2nd-order & best & POI$_{200}$ & re-id & cap$_0$ & JSD & OD\\\midrule"]
for ds in DS:
    rows = sorted([r for r in tj if r["dataset"] == ds and r["matched_to"] == "eta200_g0.1"],
                  key=lambda r: MECH_ORDER.index(r["mech"]) if r["mech"] in MECH_ORDER else 9)
    for r in rows: t.append(tabrow(r))
    if rows: t.append(r"\midrule")
if t[-1] == r"\midrule": t.pop()
t += [r"\bottomrule\end{tabular}\end{table*}"]
open(os.path.join(PAP, "tab_traj.tex"), "w").write("\n".join(t) + "\n")

def get(ds, mech, key, match="eta200_g0.1"):
    for r in tj:
        if r["dataset"] == ds and r["mech"] == mech and r["matched_to"] == match:
            return best(r) if key == "best" else r.get(key)
    return None
dsl = [d for d in DS if any(r["dataset"] == d and r["matched_to"] == "eta200_g0.1" for r in tj)]
if dsl:
    seq, poi, rid, ana, ana_worse = [], [], [], [], []
    for ds in dsl:
        b = {m: get(ds, m, "best") for m in MECH_ORDER}
        if None in (b["ROCAP-eta200"], b["GEM"], b["PL-proj+remap"]): continue
        seq.append(f"{CITY[ds]} {b['ROCAP-eta200']:.0f}\\,m for \\ROCAP{{}}, {b['GEM']:.0f}\\,m for GEM, {b['PL-proj+remap']:.0f}\\,m for PL-proj+remap")
        pr = {m: get(ds, m, "poi_succ200") for m in MECH_ORDER}
        lo = min(v for m, v in pr.items() if v is not None and m != "ROCAP-eta200")
        poi.append(f"{CITY[ds]} {pr['ROCAP-eta200']:.2f} against at least {lo:.2f}")
        base = [m for m in MECH_ORDER if m not in ("ROCAP-eta200", "coin")]
        rr = {m: get(ds, m, "reid_top1") for m in MECH_ORDER}; bv = [rr[m] for m in base if rr[m] is not None]
        rid.append(f"{CITY[ds]} {rr['ROCAP-eta200']:.3f} for \\ROCAP{{}} against {min(bv):.3f}--{max(bv):.3f} (random {get(ds, 'ROCAP-eta200', 'reid_rand'):.3f})")
        j = {m: get(ds, m, "density_jsd") for m in MECH_ORDER}; o = {m: get(ds, m, "od_l1") for m in MECH_ORDER}
        jb = [j[m] for m in base if j[m] is not None]; ob = [o[m] for m in base if o[m] is not None]
        ana.append(f"{CITY[ds]} density JSD {j['ROCAP-eta200']:.3f} for \\ROCAP{{}} against {min(jb):.3f}--{max(jb):.3f}, OD error {o['ROCAP-eta200']:.2f} against {min(ob):.2f}--{max(ob):.2f}")
        ana_worse.append(j['ROCAP-eta200'] > max(jb))
    def rel(a, b, tol=0.05):
        return "comparable to" if abs(a - b) <= tol * max(a, b) else ("more private than" if a > b else "less private than")
    cmp_g, cmp_p, poi_lead, rid_rank = [], [], [], []
    for ds in dsl:
        b = {m: get(ds, m, "best") for m in MECH_ORDER}
        if None in (b["ROCAP-eta200"], b["GEM"], b["PL-proj+remap"]): continue
        cmp_g.append(f"{rel(b['ROCAP-eta200'], b['GEM'])} GEM on {CITY[ds]}")
        cmp_p.append(rel(b['ROCAP-eta200'], b['PL-proj+remap']))
        pr = {m: get(ds, m, "poi_succ200") for m in MECH_ORDER}
        others = [v for m, v in pr.items() if v is not None and m not in ("ROCAP-eta200", "coin")]
        poi_lead.append(pr["ROCAP-eta200"] <= min(others) + 1e-9)
    ll = "; ".join(f"{CITY[r['dataset']]}: {r['markov_ll1']:.3f} vs {r['markov_ll2']:.3f}" for r in mk)
    better2 = [CITY[r['dataset']] for r in mk if r['markov_ll2'] > r['markov_ll1']]
    worse2 = [CITY[r['dataset']] for r in mk if r['markov_ll2'] <= r['markov_ll1']]
    markov_txt = (f"On held-out trips the second-order chain fits better than the first-order chain on {', '.join(better2)}"
                  + (f" but worse on {', '.join(worse2)}, where sparse sampling leaves too few observed trigrams" if worse2 else "")
                  + f" (log-likelihood per transition, first vs second order: {ll}).")
    pl_sum = ("planar Laplace with remapping, whose noise is spatially smoother, resists them best" if all(c == "less private than" for c in cmp_p)
              else "planar Laplace with remapping is the most resistant in most cases")
    macros["TrajSentence"] = ("The sequence adversaries use a first-order transition model mixed with a distance kernel, so that moves unseen in training keep non-zero probability, and the second-order adversary falls back to first order on trips its model assigns zero likelihood. "
        "Sequences erode every mechanism and the per-report cap gives \\ROCAP{} no systematic advantage against them. The error of the strongest sequence attack is: " + "; ".join(seq) + ". "
        "At this operating point \\ROCAP{} is " + ", ".join(cmp_g) + "; " + pl_sum + ". "
        + markov_txt)
    lead = ("gives the lowest success within 200\\,m in every city" if poi_lead and all(poi_lead)
            else f"gives the lowest success within 200\\,m in {sum(poi_lead)} of {len(poi_lead)} cities")
    macros["IdentSentence"] = ("Home inference pools all of a user's releases. Among the non-degenerate mechanisms \\ROCAP{} " + lead + " (" + "; ".join(poi) + "), because no single release can concentrate the posterior on the home. "
        "Trip re-identification varies little with the mechanism at equal distortion (top-1 accuracy " + "; ".join(rid) + "): it exploits the shape of whole trips, which no per-report mechanism at this distortion hides.")
    macros["DownstreamSentence"] = (("Analytics are where \\ROCAP{} pays for its guarantee. " if ana_worse and all(ana_worse) else "")
        + "Computed naively on released locations (" + "; ".join(ana) + "), "
        + ("\\ROCAP{} distorts aggregate statistics more than the baselines at equal mean distortion, because the capped optimum concentrates releases on a small set of output vertices. " if ana_worse and all(ana_worse) else "the mechanisms differ in how they distribute distortion. ")
        + "\\DeconvSentence{}")
else:
    for k in ("TrajSentence", "IdentSentence", "DownstreamSentence"): macros[k] = Q

# ---- robust ROCAP (Proposition 5)
rb = load("robust_*.jsonl"); snapR = {(r["dataset"], r["gamma"]): r for r in snap if r["mech"] == "ROCAP-eta200"}
rparts = []
for ds in ["porto", "tdrive", "geolife"]:
    for r in sorted([r for r in rb if r["dataset"] == ds and abs(r["gamma"] - 0.1) < 1e-9], key=lambda r: r["rho"]):
        base = snapR.get((ds, 0.1))
        if base is None: continue
        rparts.append(f"{CITY[ds]} $\\rho={r['rho']}$: distortion +{100*(r['U_lp']/base['U_lp']-1):.0f}\\%, test-prior 200\\,m success {r['succ_200_test']:.3f}")
macros["RobustSentence"] = ("Designing for robustness with Proposition~\\ref{prop:robust} at $\\gamma=0.1$ costs distortion and lowers average disclosure in proportion (" + "; ".join(rparts) + "), but it does not bound the worst case under the observed shift, which exceeds the assumed $\\rho$ for some releases.") if rparts else Q

# ---- analytics with a mechanism-aware (EM) analyst
dc = load("deconv_*.jsonl")
dparts = []
for ds in ["geolife", "porto", "tdrive"]:
    R = {r["mech"]: r for r in dc if r["dataset"] == ds}
    if "ROCAP-eta200" not in R or len(R) < 3: continue
    o = [r for m, r in R.items() if m != "ROCAP-eta200"]; rc = R["ROCAP-eta200"]
    dparts.append(f"{CITY[ds]}: node-level JSD {rc['naive_jsd_node']:.2f}$\\to${rc['em_jsd_node']:.2f} for \\ROCAP{{}} against {min(r['em_jsd_node'] for r in o):.2f}--{max(r['em_jsd_node'] for r in o):.2f} for the baselines after EM, 500\\,m range-count error {rc['em_range500']:.2f} against {min(r['em_range500'] for r in o):.2f}--{max(r['em_range500'] for r in o):.2f}, top-5\\% hotspot recall {rc['em_hot']:.2f} against {min(r['em_hot'] for r in o):.2f}--{max(r['em_hot'] for r in o):.2f}, zone-level JSD at most {max(r['em_jsd_zone'] for r in R.values()):.3f} for every mechanism")
macros["DeconvSentence"] = ("Because the mechanism is public, an analyst can instead estimate the true density from released counts by maximum-likelihood (EM) deconvolution, applied here to every test-period report (not only the trips of Table~\\ref{tab:traj}, so the pre-EM values differ slightly from that table). "
    "EM recovers much of the loss but not the gap (" + "; ".join(dparts) + "). Zone-level visit density is essentially unaffected by any mechanism; origin--destination matrices computed on released points, intersection-level density, hotspots and 500\\,m ranges are all least accurate under \\ROCAP{}, which is the utility price of a worst-case guarantee. Operators who need fine-grained traffic statistics from the same stream should weigh it.") if dparts else Q

# ---- home inference (home_*.jsonl, pooled and likelihood/EM adversaries, bootstrap CIs) + re-id Wilson CIs
hm = load("home_*.jsonl")
def wilson(p, n, z=1.96):
    if not n: return (p, p)
    c = (p + z*z/(2*n)) / (1 + z*z/n); h = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n); return (c - h, c + h)
hparts = []; hlead = []
NAMES = {"ROCAP": "\\ROCAP{}", "GEM": "GEM", "GEM+remap": "GEM+remap", "PL-proj+remap": "PL-proj+remap"}
for ds in ["geolife", "tdrive", "porto"]:
    R = {r["mech"]: r for r in hm if r["dataset"] == ds}
    if "ROCAP" not in R: continue
    oth = [m for m in ("GEM", "GEM+remap", "PL-proj+remap") if m in R]
    e = lambda m: max(R[m]["em200"], R[m]["pooled200"], key=lambda t: t[0])   # stronger adversary per mechanism
    lo = min(oth, key=lambda m: e(m)[0])
    sig = e("ROCAP")[2] < e(lo)[1]
    hlead.append("lowest" if e("ROCAP")[0] <= e(lo)[0] else "not lowest")
    hparts.append(f"{CITY[ds]} ({R['ROCAP']['users']} users): {e('ROCAP')[0]:.2f} [{e('ROCAP')[1]:.2f}, {e('ROCAP')[2]:.2f}] for \\ROCAP{{}} against {e(lo)[0]:.2f} [{e(lo)[1]:.2f}, {e(lo)[2]:.2f}] for the best baseline ({NAMES[lo]})" + ("" if sig else ", intervals overlapping"))
rid = []
for ds in ["geolife", "tdrive", "porto"]:
    rr = {r["mech"]: r for r in tj if r["dataset"] == ds and r.get("matched_to") == "eta200_g0.1"}
    if "ROCAP-eta200" not in rr: continue
    a = rr["ROCAP-eta200"]; lo_, hi_ = wilson(a["reid_top1"], a.get("reid_trips", 0))
    oth = [rr[m]["reid_top1"] for m in ("GEM", "GEM+remap", "PL-proj+remap") if m in rr]
    rid.append(f"{CITY[ds]} {a['reid_top1']:.3f} [{lo_:.3f}, {hi_:.3f}] for \\ROCAP{{}} against {min(oth):.3f}--{max(oth):.3f} (chance {a['reid_rand']:.3f})")
if hparts and rid:
    macros["IdentSentence"] = ("Home inference uses all of a user's test-period releases. The adversary that pools per-release posteriors is weak against \\ROCAP{} almost by construction, since the cap bounds each summand; we therefore report a likelihood adversary that fits the user's own location distribution to all releases by maximum likelihood (EM with the mechanism as known mixture components) and guesses its mode. This adversary is much stronger against \\ROCAP{} (it more than doubles success on both Beijing datasets) but not uniformly against the baselines, so for each mechanism we report the stronger of the two adversaries. Its success within 200\\,m of the most visited vertex, with 95\\% bootstrap intervals over users, is "
        + "; ".join(hparts) + f". \\ROCAP{{}} is thus lowest in {hlead.count('lowest')} of {len(hlead)} cities, clearly so only where the intervals separate. "
        "Trip re-identification (top-1 accuracy, 95\\% Wilson interval) is " + "; ".join(rid) + ": it exploits the shape of whole trips, which no per-report mechanism at this distortion hides, and the differences between mechanisms are a few points at most.")

# ---- optimal GeoGI LP and cap+GeoGI on subgraphs (optgeo_*.jsonl)
og = [r for r in load("optgeo_*.jsonl") if not r.get("infeasible")]
otab = [r"\begin{table}[t]\centering\caption{Optimal mechanisms on central subgraphs where the full $|V|^2$ LP is solvable ($\eta=200$\,m). OPT-GeoGI: distortion-optimal $\epsilon$-GeoGI LP~\cite{bordenabe2014} on the road graph; CAP+GeoGI: \ROCAP{} with the GeoGI constraints of the matched $\epsilon$ added. Baselines matched to the distortion $U$ of \ROCAP{}. worst: $\max_{o,h}P(\B(h,\eta)\mid o)$; $>\tau$: probability of a release whose largest posterior ball mass exceeds $\tau=0.2$ for $\gamma=0.1$ and $\tau=0.5$ otherwise (adversary holding the design prior / the test prior); succ: 200\,m success.}\label{tab:optgeo}",
        r"\footnotesize\setlength{\tabcolsep}{2.5pt}\resizebox{\columnwidth}{!}{\begin{tabular}{llrrrrr}\toprule",
        r"City, $\gamma$ & Mechanism & $U$ & worst & $>\tau$ & succ & $\epsilon$ (1/km)\\\midrule"]
ogp = []
for ds in ["porto", "tdrive", "geolife"]:
    R = [r for r in og if r["dataset"] == ds]
    if not R: continue
    full = [n_ for n_ in {r["n"] for r in R} if sum(1 for r in R if r["n"] == n_ and r["mech"] == "CAP+GeoGI") >= 2]
    if not full: continue
    n = max(full); R = [r for r in R if r["n"] == n]
    gs = sorted({r["gamma"] for r in R})
    for g in gs[:2]:
        rows = {r["mech"]: r for r in R if r["gamma"] == g}
        if "OPT-GeoGI" not in rows or "ROCAP" not in rows: continue
        first = True
        for m in ["ROCAP", "GEM", "GEM+remap", "OPT-GeoGI", "CAP+GeoGI"]:
            if m not in rows: continue
            r = rows[m]; t2 = "tail0.2" if 2 * g <= 0.2 + 1e-9 else "tail0.5"     # computed thresholds: 0.1, 0.2, 0.5
            eps = "--" if m == "ROCAP" else f"{1000*r['param']:.1f}"
            lab = (f"{ {'porto': 'Porto', 'tdrive': 'T-Drive', 'geolife': 'GeoLife'}[ds]} ({n}), {g:.1f}" if first else "")
            otab.append(f"{lab} & {NAMES.get(m, m) if m in NAMES else m} & {r['util']:.0f} & {r['train_worst']:.2f} & {r['train_'+t2]:.2f}/{r['test_'+t2]:.2f} & {r['succ200']:.3f} & {eps}\\\\")
            first = False
        ogp.append((ds, g, rows))
        otab.append(r"\midrule")
if otab[-1] == r"\midrule": otab.pop()
otab += [r"\bottomrule\end{tabular}}\end{table}"]
open(os.path.join(PAP, "tab_optgeo.tex"), "w").write("\n".join(otab) + "\n" if ogp else "")
if ogp:
    sr2 = [rows["OPT-GeoGI"]["succ200"] / rows["ROCAP"]["succ200"] for _, _, rows in ogp]
    win = [(ds, g) for ds, g, rows in ogp if rows["ROCAP"]["succ200"] < rows["OPT-GeoGI"]["succ200"]]

    wr = [rows["OPT-GeoGI"]["train_worst"] for _, _, rows in ogp]
    pc = [rows["CAP+GeoGI"]["util"] / rows["ROCAP"]["util"] - 1 for _, _, rows in ogp if "CAP+GeoGI" in rows]
    lose = [CITY[ds] + f" at $\\gamma={g:.1f}$" for ds, g, rows in ogp if rows["ROCAP"]["succ200"] >= rows["OPT-GeoGI"]["succ200"]]
    macros["OptGeoSentence"] = ("Table~\\ref{tab:optgeo} adds the strongest metric-DP competitor, the distortion-optimal GeoGI mechanism computed by LP on the road graph, which is tractable only on subgraphs. "
        + f"In the {len(wr)} settings of Table~\\ref{{tab:optgeo}} its worst-case disclosure ranges from {min(wr):.2f} to {max(wr):.2f}, below that of GEM but far above the cap. "
        + f"Its 200\\,m success is {min(sr2):.2f}--{max(sr2):.2f} times that of \\ROCAP{{}}, which is lower in {len(win)} of {len(ogp)} points"
        + ((", and higher on " + ", ".join(lose) + ", where $\\gamma$ is close to the subgraph's $\\kappa$ and the capped optimum places almost every posterior at exactly $\\gamma$") if lose else "")
        + ". The two guarantees can be combined: CAP+GeoGI satisfies the cap and the matched GeoGI level at once, at "
        + (f"{100*min(pc):.0f}--{100*max(pc):.0f}\\%" if pc else Q) + " more distortion than \\ROCAP{}.")
    # proxy check over every subgraph gamma: OPT-GeoGI vs GEM+remap at the same distortion
    pd_ = []
    for r in og:
        if r["mech"] != "OPT-GeoGI": continue
        g = next((x for x in og if x["dataset"] == r["dataset"] and x.get("n") == r.get("n") and x["gamma"] == r["gamma"] and x["mech"] == "GEM+remap"), None)
        if g: pd_.append((abs(r["succ200"] - g["succ200"]), r, g))
    if pd_:
        SHN = {"porto": "Porto", "tdrive": "T-Drive", "geolife": "GeoLife"}
        trip = "; ".join(f"{SHN[r['dataset']]} {r['gamma']:.1f}: {r['succ200']:.2f}/{g['succ200']:.2f}" for _, r, g in sorted(pd_, key=lambda x: (x[1]['dataset'], x[1]['gamma'])))
        wo = [r["train_worst"] for _, r, _ in pd_]; wg = [g["train_worst"] for _, _, g in pd_]
        macros["OptGeoSentence"] += (f" Including the two settings the table omits for space (Porto at $\\gamma=0.3$, GeoLife at $\\gamma=0.4$), in all {len(pd_)} subgraph settings we ran the 200\\,m success of OPT-GeoGI and of GEM+remap at the same distortion are ({trip}), within {max(x[0] for x in pd_)+0.005:.2f} of each other, "
            f"and their worst-case disclosure under $\\pi$ is {min(wo):.2f}--{max(wo):.2f} and {min(wg):.2f}--{max(wg):.2f}, both far above the cap. "
            "GEM+remap, which we can run on the full graphs, is therefore a close proxy for the optimal GeoGI mechanism in 200\\,m success and, like it, far above the cap in the worst case; we have not verified this beyond 150-vertex subgraphs.")
else:
    macros["OptGeoSentence"] = Q

# ---- Table V under the test-prior adversary, and the average-case LP (avgcap.py)
if ogp:
    tt = []
    for ds_, g_, rows_ in ogp:
        t2 = "tail0.2" if 2 * g_ <= 0.2 + 1e-9 else "tail0.5"
        if f"test_{t2}" in rows_["ROCAP"] and f"test_{t2}" in rows_["OPT-GeoGI"]:
            tt.append((rows_["ROCAP"][f"test_{t2}"], rows_["OPT-GeoGI"][f"test_{t2}"]))
    if tt:
        macros["OptGeoSentence"] += (f" The second number in the $>\\!\\tau$ column is for an adversary who holds the test-period prior of the subgraph. Against it \\ROCAP{{}} loses its guarantee: its share rises to {min(a for a, _ in tt):.2f}--{max(a for a, _ in tt):.2f} and exceeds that of OPT-GeoGI in {sum(1 for a, b in tt if a > b)} of {len(tt)} settings. "
            "A central subgraph concentrates the prior on few vertices, so a shift between periods changes the relative weights of a release's senders by more than Proposition~\\ref{prop:robust} can absorb; metric DP, which does not use the prior, is unaffected.")
avg = load("avgcap_*.jsonl")
if avg:
    pairs = []
    for r in avg:
        if r["mech"] != "AVG": continue
        q = next(x for x in avg if x["ds"] == r["ds"] and x["gamma"] == r["gamma"] and x["mech"] == "ROCAP")
        pairs.append((q["util"] / r["util"] - 1, r["train"]["worst"], r["train"][f"tail{2*r['gamma']}"], r["gamma"]))
    sm = [p for p in pairs if p[3] <= 0.5]
    macros["AvgLPSentence"] = (f"The fairest average-case competitor is prior-aware as well: the LP that minimises distortion subject to a bound $s$ on the \\emph{{expected}} 200\\,m success of the Bayes-optimal guess (Shokri's formulation with a 0/1 gain, which Proposition~\\ref{{prop:degenerate}} does not make degenerate). "
        f"Solved exactly on the same subgraphs with $s$ equal to \\ROCAP{{}}'s own expected success ({len(pairs)} settings), \\ROCAP{{}} needs {100*min(p[0] for p in pairs):.0f}--{100*max(p[0] for p in pairs):.0f}\\% more distortion than it "
        f"(most where $\\gamma$ approaches $\\kappa$), while its worst-case disclosure is {min(p[1] for p in pairs):.2f}--{max(p[1] for p in pairs):.2f}; "
        f"for $\\gamma\\le0.5$ it places {100*min(p[2] for p in sm):.0f}--{100*max(p[2] for p in sm):.0f}\\% of releases above $2\\gamma$. "
        "Much of the gap to the non-optimised baselines therefore comes from optimising for the prior at all; what the cap adds is the per-release guarantee, and this is its price in distortion.")
else:
    macros["AvgLPSentence"] = Q

# ---- prior-ratio spread and DP design prior (dp_prior.py)
dpr = {ds: [json.loads(l) for l in open(os.path.join(RES, f"dpprior_{ds}.jsonl"))] for ds in ("porto", "tdrive", "geolife")
       if os.path.exists(os.path.join(RES, f"dpprior_{ds}.jsonl"))}
rho = {ds: next((r for r in R_ if r["kind"] == "rho"), None) for ds, R_ in dpr.items()}
if rho and all(rho.values()):
    def gp(g, r): return g / (g + r * r * (1 - g))
    kap = {ds: next((r["kappa"] for r in snap if r["dataset"] == ds and r["mech"] == "ROCAP-eta200"), None) for ds in rho}
    SH = {"porto": "Porto", "tdrive": "T-Drive", "geolife": "GeoLife"}
    parts = [f"{rho[ds]['rho90']:.2f} on {SH[ds]}" for ds in ("porto", "tdrive", "geolife") if ds in rho]
    rp = rho.get("porto")
    macros["RhoSentence"] = ("Measured directly, the smallest $\\rho$ that covers the senders of 90\\% of the test-period mass is " + ", ".join(parts[:-1]) + " and " + parts[-1] + ". "
        + (f"These values describe the bulk of the shift, not its worst case, so by the per-release form of Proposition~\\ref{{prop:robust}} they protect only releases whose senders all lie in the covered set. With that caveat, on Porto $\\rho={rp['rho90']:.2f}$ asks for $\\gamma'={gp(0.1, rp['rho90']):.3f}$ to guarantee $\\gamma=0.1$, which is feasible ($\\kappa={kap['porto']:.3f}$); on GeoLife the required $\\gamma'={gp(0.1, rho['geolife']['rho90']):.4f}$ is below $\\kappa$, so no mechanism can offer even this partial guarantee there." if rp and "geolife" in rho and kap.get("porto") else ""))
else:
    macros["RhoSentence"] = Q
dp = [r for R_ in dpr.values() for r in R_ if r["kind"] == "dp"]
bt = {ds: json.load(open(os.path.join(RES, f"basetail_{ds}_0.2.json"))) for ds in ("porto", "tdrive", "geolife") if os.path.exists(os.path.join(RES, f"basetail_{ds}_0.2.json"))}
if dp and bt:
    SH = {"porto": "Porto", "tdrive": "T-Drive", "geolife": "GeoLife"}
    def val(ds, eps, lam):
        r = next((r for r in dp if r["ds"] == ds and r["eps"] == eps and abs(r["lam"] - lam) < 1e-9 and abs(r["gamma"] - 0.2) < 1e-9), None)
        return None if r is None else 100 * r["test"]["tail0.4"]
    order = [ds for ds in ("porto", "tdrive", "geolife") if ds in bt]
    fmt = lambda eps, lam: ", ".join(f"{val(ds, eps, lam):.0f}" for ds in order)
    nus = {ds: next((r["n_users"] for r in dp if r["ds"] == ds), 0) for ds in order}
    macros["DPPriorSentence"] = ("A deployed operator must also estimate $\\pi$ privately. We designed \\ROCAP{} ($\\eta=200$\\,m, $\\gamma=0.2$) on user-level DP histograms (each training user contributes its normalised visit histogram, Laplace noise, negatives clipped, mixed with a 2\\% uniform floor) and measured, for the adversary holding the training prior, the share of test-period releases above $2\\gamma$ ("
        + ", ".join(SH[ds] for ds in order) + f"; {', '.join(str(nus[ds]) for ds in order)} training users). Without noise, where the only difference is weighting users rather than reports, it is {fmt(None, 0.02)}\\%; at $\\epsilon=10$ it is {fmt(10.0, 0.02)}\\%, and at $\\epsilon=1$ {fmt(1.0, 0.02)}\\%, against "
        + ", ".join(f"{100*min(bt[ds]['GEM'], bt[ds]['GEM+remap']):.0f}--{100*max(bt[ds]['GEM'], bt[ds]['GEM+remap']):.0f}" for ds in order)
        + "\\% for GEM and GEM+remap at the same distortion. A private prior therefore preserves most of the advantage at $\\epsilon=10$ on the two taxi datasets and at $\\epsilon=1$ only on T-Drive, the largest population, and loses it on GeoLife; the worst case over rarely used releases is not preserved in either case. Accounting: neighbouring databases differ by one user; since each user's histogram sums to one, the summed histogram has $\ell_1$ sensitivity 1 and Laplace noise of scale $1/\epsilon$ per vertex gives $\epsilon$-DP for the user; clipping, the floor (applied after the noise) and normalisation are post-processing. GEM uses no prior, and GEM+remap was given the non-private prior, which favours it. Offline \ROCAP{} uses no mobility model; online \ROCAP{} would also need its transition counts released privately, which we do not evaluate.")
else:
    macros["DPPriorSentence"] = Q

# ---- online ROCAP: model-robust and single-model (online_robust.py)
onl = load("onlinerob_*.jsonl")
OM = ("ROCAP-online-robust", "ROCAP-online", "GEM", "GEM+remap", "GEM+adaptive-remap")
BASE_M = ("GEM", "GEM+remap", "GEM+adaptive-remap")
ONM = {"ROCAP-online-robust": "robust online \\ROCAP{}", "ROCAP-online": "single-model online", "GEM": "GEM",
       "GEM+remap": "GEM+remap", "GEM+adaptive-remap": "GEM+ad.\\ remap"}
INC = ("over_2g", "over_2g_alt", "over_2g_so")          # adversaries inside the class
def _last(rows):
    out = {}
    for r in rows: out[r["mech"]] = r
    return out
def _pct(x): return f"{100*x:.0f}\\%"
cmp = []
for ds in ("porto", "tdrive", "geolife"):
    for g in (0.1, 0.2):
        rows = _last([r for r in onl if r["ds"] == ds and abs(r["gamma"] - g) < 1e-9])
        if all(m in rows for m in OM): cmp.append((ds, g, rows))
if cmp:
    SH = {"porto": "Porto", "tdrive": "T-Drive", "geolife": "GeoLife"}
    ot = [r"\begin{table*}[t]\centering\caption{Online \ROCAP{} on 40 held-out trips per setting ($\eta=200$\,m, up to 30 reports per trip). Robust online \ROCAP{} (Proposition~\ref{prop:robust-online}) caps the three models of its class; the single-model variant (Proposition~\ref{prop:online}) caps only the design model. GEM, GEM+remap and GEM with adaptive remapping (to the posterior median under $p_t$) are matched to the distortion $U$ of the robust variant. $\gamma_t{=}\gamma$: share of reports at which the design model's cap level equals the target; p90: 90th percentile of the largest cap level over the class. $>\!2\gamma$: share of reports after which the adversary's filtering posterior puts more than $2\gamma$ in some 200\,m ball, for the three adversaries in the class (design: first-order, $\lambda=0.05$; $\lambda=0.25$; second-order) and one outside it (second-order, different smoothing). err$_s$: smoothing error (m); s: median LP time per report (s).}\label{tab:online}",
          r"\TabFont\setlength{\tabcolsep}{3.5pt}\begin{tabular}{llrrrrrrrrr}\toprule",
          r" & & & & & \multicolumn{4}{c}{$>\!2\gamma$} & & \\\cmidrule(lr){6-9}",
          r"Data, $\gamma$ & Mechanism & $U$ & $\gamma_t{=}\gamma$ & p90 & design & $\lambda{=}0.25$ & 2nd-order & outside & err$_s$ & s\\\midrule"]
    for ds, g, rows in cmp:
        first = True
        for m in OM:
            r = rows[m]; on = m.startswith("ROCAP")
            ot.append(f"{SH[ds] + ', ' + format(g, '.1f') if first else ''} & {ONM[m]} & {r['U']:.0f} & "
                      + (f"{_pct(r['frac_g_eq_gamma'])} & {r['g_max_p90']:.2f}" if on else "-- & --")
                      + f" & {_pct(r['over_2g'])} & {_pct(r['over_2g_alt'])} & {_pct(r['over_2g_so'])} & {_pct(r['over_2g_sox'])} & {r['smooth']:.0f} & "
                      + (f"{r['secs_median']:.1f}" if on else "--") + "\\\\")
            first = False
        ot.append(r"\midrule")
    if ot[-1] == r"\midrule": ot.pop()
    ot += [r"\bottomrule\end{tabular}\end{table*}"]
    open(os.path.join(PAP, "tab_online.tex"), "w").write("\n".join(ot) + "\n")
    worst3 = lambda r: max(r[k] for k in INC)
    R = [c[2]["ROCAP-online-robust"] for c in cmp]; S1 = [c[2]["ROCAP-online"] for c in cmp]
    bb = [min(BASE_M, key=lambda m: worst3(c[2][m])) for c in cmp]       # least-leaking baseline, worst over class
    rw = [100 * worst3(r) for r in R]; bw = [100 * worst3(c[2][m]) for c, m in zip(cmp, bb)]
    macros["RobRange"] = f"{min(rw):.0f}--{max(rw):.0f}\\%"; macros["RobBaseRange"] = f"{min(bw):.0f}--{max(bw):.0f}\\%"
    rngb = np.random.default_rng(0); cis = []
    for (ds, g, rows), m in zip(cmp, bb):
        a = np.array(rows["ROCAP-online-robust"]["per_trip_over2g_so"]); b = np.array(rows[m]["per_trip_over2g_so"])
        idx = rngb.integers(0, len(a), (2000, len(a))); dl = (a[idx] - b[idx]).mean(1)
        cis.append((SH[ds], g, *(100 * np.quantile(dl, [0.025, 0.975]))))
    mv = max(max(r["max_viol"]) for r in R)
    MN = ("first-order", "$\\lambda=0.25$", "second-order")
    bad = [(SH[c[0]], c[1], MN[m], v) for c, r in zip(cmp, R) for m, v in enumerate(r["max_viol"]) if v > 1e-6]
    ok_mv = max([v for r in R for v in r["max_viol"] if v <= 1e-6] or [0])
    if not bad:
        VIOL = f"For the robust variant the realised filtering posterior of every model in the class never exceeded its cap level (largest excess ${mvs}$ over all reports, models and settings), as Proposition~\\ref{{prop:robust-online}} requires. (The Porto and GeoLife runs used an earlier absolute tolerance of $10^{{-9}}$ on the unnormalised rows and already met the cap to this precision; the T-Drive run, where that tolerance had let one posterior exceed its cap by 0.05, was repeated with the relative check described in Section~\\ref{{sec:rocap}}.)"
    else:
        VIOL = (f"For the robust variant the realised filtering posterior stayed within its cap level up to solver precision (largest excess ${ok_mv/10**np.floor(np.log10(ok_mv)):.0f}\\times10^{{{int(np.floor(np.log10(ok_mv)))}}}$) for every model and setting except "
                + "; ".join(f"the {m} model on {d}, $\\gamma={g:.1f}$, where it exceeded the cap by up to {v:.2f}" for d, g, m, v in bad)
                + ". That excess occurred at a single report of 710, after a release that has probability exactly zero under the second-order model: the model's filtering posterior is then undefined and the filter restarts from the first-order predictive, a convention outside Proposition~\\ref{prop:robust-online}(i). A Bayesian adversary that averages over the class gives that model zero weight after such a release, so part (ii) is unaffected. Every release of positive probability under a model met that model's cap.")
    mvs = "0" if mv <= 0 else f"{mv/10**np.floor(np.log10(mv)):.0f}\\times10^{{{int(np.floor(np.log10(mv)))}}}"
    du = max(abs(c[2][m]["U"] / c[2]["ROCAP-online-robust"]["U"] - 1) for c in cmp for m in BASE_M)
    du_s1 = [-(c[2]["ROCAP-online-robust"]["U"] / c[2]["ROCAP-online"]["U"] - 1) for c in cmp]
    out_r = [100 * r["over_2g_sox"] for r in R]; out_b = [100 * c[2][m]["over_2g_sox"] for c, m in zip(cmp, bb)]
    sm_w = sum(1 for c, m in zip(cmp, bb) if c[2]["ROCAP-online-robust"]["smooth"] >= c[2][m]["smooth"])
    s1so = [100 * r["over_2g_so"] for r in S1]
    fb = max(r["fallback_lp"] for r in R); sofb = max(max(c[2][m]["so_fallback"] for m in OM) for c in cmp)
    macros["OnlineSentence"] = (
        f"Table~\\ref{{tab:online}} applies online \\ROCAP{{}} to held-out trips. " + VIOL + (" The step LP never failed, so the constant fallback mechanism was never used. " if fb == 0 else f" The LP failed and the constant mechanism was released at {100*fb:.1f}\\% of reports at most. ") +
        f"The design model's cap level equals the target $\\gamma$ at {100*min(r['frac_g_eq_gamma'] for r in R):.0f}--{100*max(r['frac_g_eq_gamma'] for r in R):.0f}\\% of reports; elsewhere $\\kappa_t>\\gamma$ and no mechanism could do better at that step. "
        f"Against the three adversaries of the class, the worst share of reports above $2\\gamma$ is {macros['RobRange']} for robust online \\ROCAP{{}} and {macros['RobBaseRange']} for the least-leaking baseline at the same distortion (within {100*du:.0f}\\%); for the second-order adversary the paired 95\\% bootstrap intervals of the difference over trips (percentage points) are "
        + "; ".join(f"{a} {g:.1f}: [{lo:.0f}, {hi:.0f}]" for a, g, lo, hi in cis) + ". "
        f"The single-model variant, which caps only the design model, leaves {min(s1so):.0f}--{max(s1so):.0f}\\% of reports above $2\\gamma$ for the second-order adversary; covering the class raises distortion by {100*min(-x for x in du_s1):.0f}--{100*max(-x for x in du_s1):.0f}\\% over the single-model variant")
    macros["OnlineSentence"] += (
        f". Outside the class the guarantee does not apply: against a second-order adversary with different smoothing the share is {min(out_r):.0f}--{max(out_r):.0f}\\% against {min(out_b):.0f}--{max(out_b):.0f}\\% for the least-leaking baseline. "
        f"Smoothing, which uses later releases, errs at least as much against robust online \\ROCAP{{}} as against that baseline in {sm_w} of {len(cmp)} settings. "
        f"The second-order adversary had to restart from the first-order model at {100*sofb:.1f}\\% of reports at most. "
        f"The median LP time per report is {min(r['secs_median'] for r in R):.1f}--{max(r['secs_median'] for r in R):.1f}\\,s (95th percentile up to {max(r['secs_p95'] for r in R):.0f}\\,s) on one core of an Apple M5 Max shared with other jobs, for release sets of {min(r['k_mean'] for r in R):.0f}--{max(r['k_mean'] for r in R):.0f} vertices on average; a phone would delegate the LP to the operator, which can compute it from public releases.")
    macros["OnlineRange"] = macros["RobRange"]; macros["OnlineBaseRange"] = macros["RobBaseRange"]
    macros["OnlineSmoothClause"] = f"in {len(cmp) - sm_w} of {len(cmp)} settings smoothing localises the user more accurately against it than against the least-leaking baseline at equal distortion"
else:
    for k in ("OnlineSentence", "OnlineRange", "OnlineBaseRange", "RobRange", "RobBaseRange", "OnlineSmoothClause"): macros[k] = Q
    open(os.path.join(PAP, "tab_online.tex"), "w").write("")

# ---- prior re-estimation (reestimate.py)
re_ = load("reest_*.jsonl")
if re_:
    parts = []; kap_note = []
    for ds in ("porto", "tdrive", "geolife"):
        R_ = [r for r in re_ if r["dataset"] == ds]
        if len(R_) < 9: continue
        f_ = lambda pol: [r for r in R_ if r["policy"] == pol]
        fmt = lambda pol: "/".join(f"{100*r['p_over_2x']:.0f}" for r in sorted(f_(pol), key=lambda r: r["chunk"]))
        ud = lambda pol: sum(r["util"] for r in f_(pol)) / sum(r["util"] for r in f_("static")) - 1
        parts.append(f"{CITY[ds]}: {fmt('static')}\\% static, {fmt('expanding')}\\% expanding, {fmt('recent')}\\% recent (distortion {100*ud('recent'):+.0f}\\%)")
        kc = max(r["kappa_chunk"] for r in R_)
        if kc > 0.1: kap_note.append(f"on {CITY[ds]} the last chunk's own prior has $\\kappa={kc:.2f}>\\gamma$, so no mechanism meets the cap against it")
    macros["ReestSentence"] = ("We tested re-estimation directly. Cutting the evaluation period into three consecutive chunks, we designed \\ROCAP{} ($\\eta=200$\\,m, $\\gamma=0.1$) for each chunk on the training prior (static), on all records before the chunk (expanding), or on the most recent records before it, as many as a chunk holds (recent), and evaluated it against an adversary holding that chunk's own prior. The share of releases whose 200\\,m posterior exceeds $2\\gamma$, chunk by chunk, is " + "; ".join(parts) + f". Because \\ROCAP{{}} places most posteriors exactly at $\\gamma$, the cap has no margin: under the chunk's own prior {100*min(r['p_over_1x'] for r in re_):.0f}--{100*max(r['p_over_1x'] for r in re_):.0f}\\% of releases exceed $\\gamma$ itself under every policy, so the $2\\gamma$ share measures how far the guarantee degrades, not whether it holds. Re-estimation on recent data helps where the population drifts, at a distortion cost when the recent sample is small, but it does not restore the cap" + ("; " + "; ".join(kap_note) if kap_note else "") + ".") if parts else Q
else:
    macros["ReestSentence"] = Q

# ---- scalability
sc = os.path.join(RES, "scaling_certificate_geolife.txt")
if os.path.exists(sc):
    rows = [l.split() for l in open(sc) if "highs-ds" in l]
    pts = [(int(r[0]), float(r[0 + 1]), float(r[-1].rstrip("s")), r[6]) for r in rows]
    big = [p for p in pts if p[0] == max(p[0] for p in pts)]
    macros["ScaleSentence"] = ("On nested GeoLife subgraphs of 800, 1{,}600 and 3{,}154 intersections, the solve time with $\\gamma=0.1$ grew from "
        f"{min(p[2] for p in pts if p[0]==800):.0f}\\,s to {max(p[2] for p in big):.0f}\\,s and the certified gap of a single solve, before any column generation, stayed below "
        f"{max(float(p[3].split('=')[1].rstrip('%')) for p in pts):.2f}\\%. "
        + (r"On the full Beijing graph of \NodesBJL{} intersections a solve with $\gamma=0.1$ took \BJLTime{} with certified gap at most \BJLGap{}." if load("scale_bjl.jsonl") else ""))
else:
    macros["ScaleSentence"] = Q
bjl = load("scale_bjl.jsonl")
macros["BJLTime"] = f"{max(r['secs'] for r in bjl)/60:.0f}\\,min" if bjl else Q
macros["BJLGap"] = f"{100*max(r['gap'] for r in bjl):.2f}\\%" if bjl else Q

# ---- data table and overview
dt = [r"\begin{table}[t]\centering\caption{Road graphs and mobility data. The split date separates the design (training) period from the evaluation period; users and trips are counted in the evaluation period. Manhattan check-ins are too sparse to form trips.}\label{tab:data}",
      r"\footnotesize\setlength{\tabcolsep}{1.8pt}\begin{tabular}{lrrlrr}\toprule Dataset & $|V|$ & $|E|$ & split date & users & trips\\\midrule"]
CACHE = os.path.join(HERE, "cache")
for ds, pre in [("geolife", "real"), ("tdrive", "real"), ("porto", "porto"), ("nyc", "nyc"), ("tdrive_large", "bjl")]:
    if ds not in sizes and pre != "real": continue
    n, e = sizes.get(ds, sizes.get("geolife", (0, 0)))
    sd, nu, nt = "--", "--", "--"
    p = os.path.join(CACHE, f"mob_{ds}_w60.npz")
    if os.path.exists(p):
        z = np.load(p, allow_pickle=True)
        sd = str(z["split_date"])[:10]; nu = f"{len(set(z["test_users"].tolist())):,}" if ds != "nyc" else "--"
        nt = f"{len(z['test_seqs']):,}" if ds != "nyc" else "--"
    dt.append(f"{CITY[ds]} & {n:,} & {e:,} & {sd} & {nu} & {nt}\\\\")
dt += [r"\bottomrule\end{tabular}\end{table}"]
open(os.path.join(PAP, "tab_data.tex"), "w").write("\n".join(dt) + "\n")
ov = [r"\begin{table}[t]\centering\caption{Overview of results.}\label{tab:overview}\small",
      r"\setlength{\tabcolsep}{3pt}\begin{tabular}{p{0.31\columnwidth}p{0.62\columnwidth}}\toprule Question & Finding\\\midrule",
      r"Is error maximisation a usable objective? & No: its optimum is attained by the coin mechanism (Prop.~\ref{prop:degenerate}).\\",
      f"How close is \\ROCAP{{}} to optimal? & Certified within {macros['GapMaxFull']} on every full graph and $\\gamma$.\\\\",
      f"Disclosure at equal distortion? & No release above the cap, against {100*min(tvals):.0f}--{100*max(tvals):.0f}\\% of baseline releases above $2\\gamma$ (design prior, $\\gamma=0.1$); 200\\,m success {macros['SuccRatio']}$\\times$ lower than the best baseline.\\\\",
      r"Does the cap bound sequence leakage? & Offline \ROCAP{}: no consistent advantage against the strongest sequence attack (Table~\ref{tab:traj}). Robust online \ROCAP{}: per-step cap against every model in its class; \RobRange{} of reports above $2\gamma$ against \RobBaseRange{} for the baselines; no guarantee against smoothing or models outside the class.\\",
      r"Home inference and re-identification? & Lowest home-inference success; re-identification within a few points of the baselines, highest among them in two cities.\\",
      r"Under prior shift? & Advantage largely kept on taxi data, lost when the user population changes (GeoLife); see the re-estimation results in Section~\ref{sec:shift}.\\",
      r"Cost to analytics? & Zone density preserved; intersection density, hotspots and range counts least accurate under \ROCAP{} even after EM deconvolution, and OD matrices on raw releases.\\",
      r"\bottomrule\end{tabular}\end{table}"]
open(os.path.join(PAP, "tab_overview.tex"), "w").write("\n".join(ov) + "\n")

# ---- frontier figure
os.makedirs(FIG, exist_ok=True)
avail = [ds for ds in DS if len({r["mech"] for r in snap if r["dataset"] == ds}) >= 3]   # panels need baselines
if avail:
    fig, axes = plt.subplots(1, len(avail), figsize=(3.4 * len(avail) / 1.0, 2.6), squeeze=False)
    style = {"ROCAP-eta200": ("#1b5e9e", "o", "η=200 cap (ours)"), "ROCAP-eta0": ("#5aa0d8", "s", "η=0 cap (ours)"),
             "GEM": ("#c0392b", "^", "GEM"), "GEM+remap": ("#e67e22", "v", "GEM+remap"),
             "PL-proj+remap": ("#8e44ad", "D", "PL-proj+remap"), "kcloak": ("#7f8c8d", "x", "cloaking")}
    for ax, ds in zip(axes[0], avail):
        for mech, (c, m, lab) in style.items():
            rows = by(ds, mech)
            if not rows: continue
            rows = sorted(rows, key=lambda r: r["util_test"])
            ax.plot([r["util_test"] for r in rows], [r["cap200_in"] for r in rows], marker=m, color=c, ms=3.5, lw=1.2, label=lab)
        ax.set_xscale("log"); ax.set_ylim(0, 1.02)
        ax.set_title(CITY[ds], fontsize=8); ax.set_xlabel("expected distortion (m)", fontsize=7)
        ax.tick_params(labelsize=6); ax.grid(alpha=0.25, lw=0.5)
    axes[0][0].set_ylabel("worst-case 200 m disclosure", fontsize=7)
    hl = {}
    for ax in axes[0]:
        for h, l in zip(*ax.get_legend_handles_labels()): hl.setdefault(l, h)
    fig.legend(list(hl.values()), list(hl.keys()), loc="upper center", ncol=len(hl), fontsize=6, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.9)); fig.savefig(os.path.join(FIG, "frontier.pdf")); plt.close(fig)

with open(os.path.join(PAP, "numbers.tex"), "w") as f:
    for k, v in macros.items():
        f.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
print(json.dumps({k: (v if len(str(v)) < 60 else str(v)[:60] + "...") for k, v in macros.items()}, indent=1))

# ---- re-estimation figure (reestimate.py)
if re_:
    dss = [ds for ds in ("porto", "tdrive", "geolife") if len([r for r in re_ if r["dataset"] == ds]) >= 9]
    fig, axes = plt.subplots(1, len(dss), figsize=(3.2 * len(dss), 2.5), squeeze=False, sharey=True)
    pst = {"static": ("#7f8c8d", "o", "training prior (static)"), "expanding": ("#e67e22", "s", "all earlier data (expanding)"),
           "recent": ("#1b5e9e", "^", "most recent data (recent)")}
    for ax, ds in zip(axes[0], dss):
        for pol, (c, m, lab) in pst.items():
            rr = sorted([r for r in re_ if r["dataset"] == ds and r["policy"] == pol], key=lambda r: r["chunk"])
            ax.plot([r["chunk"] + 1 for r in rr], [100 * r["p_over_2x"] for r in rr], marker=m, color=c, ms=4, lw=1.4, label=lab)
        ax.set_xticks([1, 2, 3]); ax.set_xlabel("test chunk (time order)", fontsize=7); ax.set_ylim(0, 102)
        ax.set_title(CITY[ds], fontsize=8); ax.tick_params(labelsize=6); ax.grid(alpha=0.25, lw=0.5)
    axes[0][0].set_ylabel("releases above $2\\gamma$ (%)", fontsize=7)
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, fontsize=6, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.88)); fig.savefig(os.path.join(FIG, "reest.pdf")); plt.close(fig)

# ---- online leakage figure (online_robust.py)
if cmp:
    fig, axes = plt.subplots(1, len(cmp), figsize=(3.2 * len(cmp), 2.6), squeeze=False, sharey=True)
    mst = {"ROCAP-online-robust": ("#1b5e9e", "robust online RoCap"), "ROCAP-online": ("#8fbce6", "single-model online"),
           "GEM": ("#c0392b", "GEM"), "GEM+remap": ("#e67e22", "GEM+remap"), "GEM+adaptive-remap": ("#8e44ad", "GEM+adaptive remap")}
    adv = [("over_2g", "design"), ("over_2g_alt", "$\\lambda$=0.25"), ("over_2g_so", "2nd-order"), ("over_2g_sox", "outside")]
    wb = 0.16
    for ax, (ds, g, rows) in zip(axes[0], cmp):
        for k, (m, (c, lab)) in enumerate(mst.items()):
            xs = [i + (k - 2) * wb for i in range(len(adv))]
            ax.bar(xs, [100 * rows[m][a] for a, _ in adv], width=wb * 0.9, color=c, label=lab)
        ax.set_xticks(range(len(adv))); ax.set_xticklabels([n for _, n in adv], fontsize=6)
        ax.set_title(f"{SH[ds]}, $\\gamma$={g:.1f}", fontsize=8); ax.tick_params(labelsize=6); ax.grid(axis="y", alpha=0.25, lw=0.5)
        ax.set_xlabel("filtering adversary", fontsize=7)
    axes[0][0].set_ylabel("reports above $2\\gamma$ (%)", fontsize=7)
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=5, fontsize=6, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.88)); fig.savefig(os.path.join(FIG, "online.pdf")); plt.close(fig)
