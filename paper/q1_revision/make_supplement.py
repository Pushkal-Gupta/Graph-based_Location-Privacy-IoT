"""Build Supplementary material S1 (LaTeX + one CSV per table) from the result files.
Usage: python make_supplement.py <out_dir>
Writes <out_dir>/supplement.tex and <out_dir>/csv/TableS*.csv."""
import csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "..", "evaluation", "q1", "results")
OUT = os.path.abspath(sys.argv[1]); os.makedirs(os.path.join(OUT, "csv"), exist_ok=True)
CITY = {"geolife": "GeoLife", "tdrive": "T-Drive", "porto": "Porto", "nyc": "NYC"}
ORD = {"porto": 0, "tdrive": 1, "geolife": 2}
MECH = {"ROCAP-eta200": r"\ROCAP{} ($\eta$=200)", "ROCAP-eta0": r"\ROCAP{} ($\eta$=0)", "ROCAP": r"\ROCAP{}",
        "ROCAP-online-robust": r"\ROCAP{} online, robust", "ROCAP-online": r"\ROCAP{} online, single",
        "GEM": "GEM", "GEM+remap": "GEM+remap", "GEM+adaptive-remap": "GEM+adapt.\\ remap",
        "PL-proj+remap": "PL-proj+remap", "AVG": "average-case cap", "coin": "coin mechanism"}


def load(pat):
    return [json.loads(l) for f in sorted(glob.glob(os.path.join(RES, pat))) for l in open(f) if l.strip()]


def f(x, d=1):
    return "--" if x is None else f"{x:,.{d}f}"


def pct(x, d=1):
    return "--" if x is None else f"{100 * x:.{d}f}"


tables = []


def table(key, caption, head, rows, csvhead, csvrows, align):
    with open(os.path.join(OUT, "csv", f"Table{key}.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(csvhead); w.writerows(csvrows)
    body = "\n".join(" & ".join(r) + r" \\" for r in rows)
    tables.append(rf"""\begin{{longtable}}{{{align}}}
\caption{{{caption}}}\label{{tab:{key}}}\\
\toprule {" & ".join(head)} \\ \midrule \endfirsthead
\toprule {" & ".join(head)} \\ \midrule \endhead
\bottomrule \endfoot
{body}
\end{{longtable}}""")


# S1 certificate check on subgraphs
R = sorted(load("certcheck_*.jsonl"), key=lambda r: (ORD[r["ds"]], r["eta"], r["gamma"], r["K"]))
rows, cr = [], []
for r in R:
    last = r["rounds"][-1]
    ok = last["L"] <= r["Ustar"] * (1 + 1e-7) and r["Ustar"] <= last["U"] * (1 + 1e-7)
    rows.append([CITY[r["ds"]], str(r["eta"]), f(r["gamma"], 3), str(r["K"]), f(r["Ustar"], 2), f(last["U"], 2), f(last["L"], 2),
                 str(len(r["rounds"])), "yes" if ok else "no", f(r["full_secs"], 1), f(r["cg_secs"], 1)])
    cr.append([r["ds"], r["eta"], r["gamma"], r["K"], r["Ustar"], last["U"], last["L"], len(r["rounds"]), ok, r["full_secs"], r["cg_secs"]])
table("S1", r"Certificate check on 150-vertex subgraphs, where the full $|V|^2$ LP can be solved exactly. $U^\star$: exact optimum; $U$, $L$: distortion of the restricted solution and Lagrangian lower bound at termination of row-and-column generation with $K$ initial candidates per vertex. The bracket $L\le U^\star\le U$ holds in every run. Times in seconds.",
      ["Dataset", r"$\eta$", r"$\gamma$", "$K$", r"$U^\star$", "$U$", "$L$", "Rounds", "Bracket", "Full LP", "RCG"],
      rows, ["dataset", "eta", "gamma", "K", "U_star", "U", "L", "rounds", "bracket_holds", "full_lp_s", "rcg_s"], cr, "lrrrrrrrlrr")

# S2 re-estimation
R = sorted(load("reest_*.jsonl"), key=lambda r: (ORD[r["dataset"]], r["chunk"], ["static", "expanding", "recent"].index(r["policy"])))
rows = [[CITY[r["dataset"]], str(r["chunk"] + 1), f"{r['chunk_dates'][0]} to {r['chunk_dates'][1]}", r["policy"],
         f(r["kappa_chunk"], 3), f(r["util"], 0), f(r["worst"], 2), pct(r["p_over_2x"])] for r in R]
cr = [[r["dataset"], r["gamma"], r["chunk"] + 1, *r["chunk_dates"], r["policy"], r["kappa_design"], r["kappa_chunk"], r["util"], r["worst"], r["p_over_1x"], r["p_over_2x"]] for r in R]
table("S2", r"Prior re-estimation over time ($\eta=200$\,m, $\gamma=0.1$). Test data are split into three time-ordered chunks; the mechanism is designed on the training prior (static), on all data before the chunk (expanding) or on the most recent records before the chunk, as many as a chunk holds (recent) and evaluated on the chunk's empirical prior. $\kappa$: smallest feasible cap on the chunk; $U$: distortion (m); worst: largest posterior ball mass; last column: share of releases above $2\gamma$ (\%).",
      ["Dataset", "Chunk", "Dates", "Policy", r"$\kappa$", "$U$", "Worst", r"$>2\gamma$"], rows,
      ["dataset", "gamma", "chunk", "start", "end", "policy", "kappa_design", "kappa_chunk", "U", "worst", "share_over_gamma", "share_over_2gamma"], cr, "lrllrrrr")

# S3 prior shift
R = sorted(load("shift_*.jsonl"), key=lambda r: (ORD[r["dataset"]], r["rho"], r["gamma"]))
rows = [[CITY[r["dataset"]], f(r["gamma"], 3), f(r["rho"], 2), f(r["worst"], 2), f(r["mean_post"], 3), pct(r["p_over_1.5x"]), pct(r["p_over_2x"]), pct(r["p_over_4x"], 2)] for r in R]
cr = [[r["dataset"], r["gamma"], r["rho"], r["worst"], r["mean_post"], r["p_over_1.5x"], r["p_over_2x"], r["p_over_4x"]] for r in R]
table("S3", r"Disclosure under the test prior of mechanisms designed on the training prior ($\eta=200$\,m). $\rho$: design inflation; worst: largest posterior ball mass under the test prior; mean: release-weighted mean; last three columns: share of releases above $1.5\gamma$, $2\gamma$, $4\gamma$ (\%).",
      ["Dataset", r"$\gamma$", r"$\rho$", "Worst", "Mean", r"$>1.5\gamma$", r"$>2\gamma$", r"$>4\gamma$"], rows,
      ["dataset", "gamma", "rho", "worst", "mean_posterior", "share_over_1.5gamma", "share_over_2gamma", "share_over_4gamma"], cr, "lrrrrrrr")

# S4 robust design
R = sorted(load("robust_*.jsonl"), key=lambda r: (ORD[r["dataset"]], r["gamma"], r["rho"]))
rows = [[CITY[r["dataset"]], f(r["gamma"], 2), f(r["rho"], 2), f(r["gamma_design"], 3), f(r["U_lp"], 1), pct(r["cert_gap"], 3), f(r["cap200_in"], 3), f(r["cap200_test"], 2), f(r["secs"], 0)] for r in R]
cr = [[r["dataset"], r["gamma"], r["rho"], r["gamma_design"], r["U_lp"], r["LB"], r["cert_gap"], r["cap200_in"], r["cap200_test"], r["util_test"], r["secs"]] for r in R]
table("S4", r"Robust design (Proposition~5): the LP is solved at $\gamma'=\gamma/(\gamma+\rho^2(1-\gamma))$. Gap: certified gap (\%); cap columns: worst posterior ball mass under the design and test priors; time in seconds.",
      ["Dataset", r"$\gamma$", r"$\rho$", r"$\gamma'$", "$U$", "Gap", r"\hd{Cap\\(design)}", r"\hd{Cap\\(test)}", "Time"], rows,
      ["dataset", "gamma", "rho", "gamma_design", "U", "lower_bound", "cert_gap", "cap_design", "cap_test", "U_test", "secs"], cr, "lrrrrrrrr")

# S5 DP prior
R = sorted([r for r in load("dpprior_*.jsonl") if r["kind"] == "dp"], key=lambda r: (ORD[r["ds"]], -(r["eps"] or 1e9), r["lam"]))
rows = [[CITY[r["ds"]], r"$\infty$" if r["eps"] is None else f(r["eps"], 0), f(r["lam"], 2), f(r["kappa_design"], 3), f(r["U_true"], 0), f(r["l1_prior"], 3), f(r["rho90"], 2),
         f(r["design"]["worst"], 2), f(r["true"]["worst"], 2), pct(r["true"].get("tail0.4")), pct(r["test"].get("tail0.4"))] for r in R]
cr = [[r["ds"], r["eps"], r["lam"], r["n_users"], r["kappa_design"], r["kappa_true"], r["U_true"], r["gap"], r["l1_prior"], r["rho90"], r["design"]["worst"], r["true"]["worst"], r["true"].get("tail0.4"), r["test"].get("tail0.4")] for r in R]
table("S5", r"Mechanisms designed on a differentially private prior (user-level Laplace noise, $\epsilon=\infty$ is the non-private prior; $\lambda$: uniform floor) with $\eta=200$\,m, $\gamma=0.2$. $\ell_1$: distance to the true prior; $\rho_{90}$: 90th percentile of the prior ratio; worst: largest posterior ball mass under the design and true priors; last two columns: share of releases above $2\gamma$ for an adversary with the true prior (\%), weighting releases by their frequency in the training period and in the test period; the main text quotes the latter.",
      ["Dataset", r"$\epsilon$", r"$\lambda$", r"$\kappa$", "$U$", r"$\ell_1$", r"$\rho_{90}$", r"\hd{Worst\\(design)}", r"\hd{Worst\\(true)}", r"\hd{$>2\gamma$\\(train)}", r"\hd{$>2\gamma$\\(test)}"], rows,
      ["dataset", "eps", "floor", "n_users", "kappa_design", "kappa_true", "U", "cert_gap", "l1_prior", "rho90", "worst_design", "worst_true", "share_over_2gamma_true", "share_over_2gamma_true_test_weighted"], cr, "lrrrrrrrrrr")

# S6 tail disclosure grid
R = sorted(load("tail_*.jsonl"), key=lambda r: (ORD.get(r["dataset"], 9), list(MECH).index(r["mech"]), r["param"]))
rows = [[CITY[r["dataset"]], MECH[r["mech"]], f(r["param"], 4), f(r["util_test"], 0), pct(r["tail200_0.1"]), pct(r["tail200_0.2"]), pct(r["tail200_0.5"])] for r in R]
cr = [[r["dataset"], r["mech"], r["param"], r["util_test"], r["tail0_0.1"], r["tail0_0.2"], r["tail0_0.5"], r["tail200_0.1"], r["tail200_0.2"], r["tail200_0.5"]] for r in R]
table("S6", r"Tail disclosure for every mechanism and parameter (cap level $\gamma$ for \ROCAP{}, privacy parameter $\epsilon$ per metre for the baselines). $U$: distortion under the test prior (m); last three columns: share of releases whose largest 200\,m posterior ball mass exceeds 0.1, 0.2 and 0.5 (\%). The CSV also gives the exact-location ($\eta=0$) values.",
      ["Dataset", "Mechanism", "Param.", "$U$", r"$>0.1$", r"$>0.2$", r"$>0.5$"], rows,
      ["dataset", "mechanism", "param", "U_test", "share_eta0_over_0.1", "share_eta0_over_0.2", "share_eta0_over_0.5", "share_eta200_over_0.1", "share_eta200_over_0.2", "share_eta200_over_0.5"], cr, "llrrrrr")

# S7 average vs max cap
R = sorted(load("avgcap_*.jsonl"), key=lambda r: (ORD[r["ds"]], r["gamma"], r["mech"] != "ROCAP"))
rows = [[CITY[r["ds"]], f(r["gamma"], 2), MECH[r["mech"]], f(r["util"], 0), f(r["succ_test"], 3), f(r["train"]["worst"], 2), f(r["test"]["worst"], 2)] for r in R]
cr = [[r["ds"], r["n"], r["gamma"], r["kappa"], r["mech"], r["util"], r["succ_design"], r["succ_test"], r["train"]["worst"], r["test"]["worst"]] for r in R]
table("S7", r"Max-case cap (\ROCAP{}) against an average-case constraint on the adversary's expected 200\,m success at the same level, on 150-vertex subgraphs. Success: expected 200\,m success under the test prior; worst: largest posterior ball mass under the training and test priors.",
      ["Dataset", r"$\gamma$", "Mechanism", "$U$", "Success", r"\hd{Worst\\(train)}", r"\hd{Worst\\(test)}"], rows,
      ["dataset", "n", "gamma", "kappa", "mechanism", "U", "success_design", "success_test", "worst_train", "worst_test"], cr, "lrlrrrr")

# S8 home inference
R = sorted(load("home_*.jsonl"), key=lambda r: (ORD[r["dataset"]], list(MECH).index(r["mech"])))
ci = lambda v: f"{100 * v[0]:.1f} [{100 * v[1]:.1f}, {100 * v[2]:.1f}]"
rows = [[CITY[r["dataset"]], MECH[r["mech"]], f(r["util"], 0), str(r["users"]), ci(r["pooled200"]), ci(r["em200"]), pct(r["prior200"])] for r in R]
cr = [[r["dataset"], r["mech"], r["util"], r["users"], *r["pooled200"], *r["em200"], r["prior200"], *r["pooled500"], *r["em500"], r["prior500"]] for r in R]
table("S8", r"Home inference at equal distortion (matched to \ROCAP{} with $\eta=200$\,m, $\gamma=0.1$): share of users whose inferred home lies within 200\,m of the true home (\%, with 95\% bootstrap interval), for a pooled-posterior and an EM-deconvolution attacker; prior: the attacker that ignores releases.",
      ["Dataset", "Mechanism", "$U$", "Users", r"\hd{Pooled\\attacker}", r"\hd{EM\\attacker}", r"\hd{Prior\\only}"], rows,
      ["dataset", "mechanism", "U", "users", "pooled200", "pooled200_lo", "pooled200_hi", "em200", "em200_lo", "em200_hi", "prior200", "pooled500", "pooled500_lo", "pooled500_hi", "em500", "em500_lo", "em500_hi", "prior500"], cr, "llrrrrr")

# S9 downstream analytics
R = sorted(load("deconv_*.jsonl"), key=lambda r: (ORD[r["dataset"]], list(MECH).index(r["mech"])))
rows = [[CITY[r["dataset"]], MECH[r["mech"]], f(r["U"], 0), f(r["naive_jsd_node"], 3), f(r["em_jsd_node"], 3), f(r["naive_jsd_zone"], 4), f(r["em_jsd_zone"], 4), pct(r["naive_hot"], 0), pct(r["em_hot"], 0), pct(r["naive_range500"], 0), pct(r["em_range500"], 0)] for r in R]
cr = [[r["dataset"], r["mech"], r["U"], r["n_reports"], r["naive_jsd_node"], r["em_jsd_node"], r["naive_jsd_zone"], r["em_jsd_zone"], r["naive_hot"], r["em_hot"], r["naive_range500"], r["em_range500"]] for r in R]
table("S9", r"Traffic statistics from released locations at equal distortion, computed on raw releases (raw) and after EM deconvolution with the known mechanism (EM). JSD: Jensen--Shannon divergence of the intersection-level and zone-level densities; hotspots: overlap of the busiest 5\% of intersections (\%, higher is better); range: median relative error of 500\,m range counts (\%).",
      ["Dataset", "Mechanism", "$U$", r"\hd{JSD node\\raw}", r"\hd{JSD node\\EM}", r"\hd{JSD zone\\raw}", r"\hd{JSD zone\\EM}", r"\hd{Hotspot\\raw}", r"\hd{Hotspot\\EM}", r"\hd{Range\\raw}", r"\hd{Range\\EM}"], rows,
      ["dataset", "mechanism", "U", "n_reports", "jsd_node_raw", "jsd_node_em", "jsd_zone_raw", "jsd_zone_em", "hotspot_overlap_raw", "hotspot_overlap_em", "range500_relerr_raw", "range500_relerr_em"], cr, "llrrrrrrrrr")

# S10 online robust
R = sorted(load("onlinerob_*.jsonl"), key=lambda r: (ORD[r["ds"]], list(MECH).index(r["mech"])))
rows = [[CITY[r["ds"]], MECH[r["mech"]], f(r["U"], 0), pct(r["over_2g"]), pct(r["over_2g_alt"]), pct(r["over_2g_so"]), pct(r["over_2g_sox"]), pct(r["succ200"]), f(r["filter"], 0), f(r["smooth"], 0)] for r in R]
cr = [[r["ds"], r["mech"], r["gamma"], r["n_trips"], r["n_reports"], r["U"], r["over_2g"], r["over_2g_alt"], r["over_2g_so"], r["over_2g_sox"], r["succ200"], r["filter"], r["smooth"]] for r in R]
table("S10", r"Online release on held-out trips ($\gamma=0.2$): share of reports leaving more than $2\gamma$ in a 200\,m ball for each filtering adversary (\%): first-order $\lambda=0.05$ (design), first-order $\lambda=0.25$, second-order, and an out-of-class second-order model (outside); 200\,m success of the design filter (\%); mean error (m) of the filtering and smoothing adversaries.",
      ["Dataset", "Mechanism", "$U$", "Design", r"$\lambda$=0.25", "2nd-order", "Outside", "Succ.", "Filter", "Smooth"], rows,
      ["dataset", "mechanism", "gamma", "trips", "reports", "U", "over2g_design", "over2g_lambda0.25", "over2g_second_order", "over2g_outside", "success200", "filter_err_m", "smooth_err_m"], cr, "llrrrrrrrr")

doc = r"""\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{newtxtext,newtxmath}
\usepackage{booktabs,longtable,amsmath,etoolbox}
\newcommand{\ROCAP}{RoCap}
\renewcommand{\thetable}{S\arabic{table}}
\setlength{\LTcapwidth}{\textwidth}
\setlength{\tabcolsep}{3.5pt}
\AtBeginEnvironment{longtable}{\footnotesize}
\newcommand{\hd}[1]{\begin{tabular}[b]{@{}c@{}}#1\end{tabular}}
\begin{document}
\begin{center}
{\large\bfseries Supplementary material S1 for ``Certified Near-Optimal Location Obfuscation on Road Networks under a Posterior Disclosure Cap''}\\[6pt]
Pushkal Gupta and Syamasudha Veeragandham
\end{center}

\noindent Table numbers prefixed with S refer to this document; all other references are to the main text. Each table is generated from the result files in the supplementary data archive by \texttt{make\_supplement.py}, and is also provided there as a CSV file (\texttt{csv/TableS*.csv}) with full precision and additional columns. All runs use the road graphs, priors and train/test splits described in the main text.

\section*{S1\quad Certification}
""" + tables[0] + r"""
\section*{S2\quad Prior error and drift}
""" + "\n".join(tables[1:5]) + r"""
\section*{S3\quad Disclosure and inference at equal distortion}
""" + "\n".join(tables[5:8]) + r"""
\section*{S4\quad Traffic statistics}
""" + tables[8] + r"""
\section*{S5\quad Online release}
""" + tables[9] + r"""
\end{document}
"""
open(os.path.join(OUT, "supplement.tex"), "w").write(doc)
print("tables:", len(tables))
