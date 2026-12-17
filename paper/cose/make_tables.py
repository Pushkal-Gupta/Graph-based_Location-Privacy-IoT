"""Tables of the Word manuscript and of its supplement, from evaluation/q1/results.
Writes tables/*.tex (plain tabulars read by build_docx.py) and csv/TableS11-S13.csv.
Usage: python make_tables.py"""
import csv, json, glob, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "..", "evaluation", "q1", "results")
TAB = os.path.join(HERE, "tables"); CSV = os.path.join(HERE, "csv")
os.makedirs(TAB, exist_ok=True); os.makedirs(CSV, exist_ok=True)
NAME = {"porto": "Porto", "tdrive": "T-Drive", "geolife": "GeoLife", "nyc": "Manhattan"}
DS = ["porto", "tdrive", "geolife"]
LAB = {"ROCAP": "RoCap", "ROCAP-eta200": "RoCap", "ROCAP-online-robust": "RoCap, robust",
       "ROCAP-online": "RoCap, single", "GEM+adaptive-remap": "GEM+adaptive remap", "kcloak": "Cloaking",
       "coin": "Coin", "CAP+GeoGI": "RoCap+GeoGI"}
L = lambda m: LAB.get(m, m)


def load(pat):
    return [json.loads(l) for f in sorted(glob.glob(os.path.join(RES, pat))) for l in open(f) if l.strip()]


def write(name, spec, head, rows):
    body = [" & ".join(head)] + [" & ".join(str(c) for c in r) for r in rows]
    open(os.path.join(TAB, name + ".tex"), "w").write(
        "\\begin{tabular}{%s}\n" % spec + " \\\\\n".join(body) + " \\\\\n\\end{tabular}\n")


def write_csv(name, head, rows):
    with open(os.path.join(CSV, name + ".csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)


def interp(rows, U, x, y, log=False):
    g = np.log if log else (lambda t: t)
    pts = sorted((r[x], r[y]) for r in rows if y in r)
    if len(pts) < 2 or U < pts[0][0] or U > pts[-1][0]: return None
    return float(np.interp(g(U), [g(p[0]) for p in pts], [p[1] for p in pts]))


pc = lambda v, d=0: "--" if v is None else f"{100 * v:.{d}f}"
snap, tail, shc = load("snapshot_*.jsonl"), load("tail_*.jsonl"), load("shiftcmp_*.jsonl")
sel = lambda R, ds, m: [r for r in R if r["dataset"] == ds and r["mech"] == m]
BASE = ["GEM", "GEM+remap", "PL-proj+remap", "kcloak"]

# certificate: eta=200 m for the trip datasets, eta=0 for Manhattan; all 21 instances in Table S11
short, full = [], []
for ds in DS + ["nyc"]:
    for r in sorted([r for r in snap if r["dataset"] == ds and r["mech"].startswith("ROCAP")], key=lambda r: (r["eta"], r["gamma"])):
        if r["gamma"] not in (0.05, 0.1, 0.2): continue
        s = r.get("secs"); nr = s is None or abs(s - 7200) < 1
        row = [NAME[ds], f"{r['eta']:.0f}", f"{r['gamma']:.2f}", f"{r['U_lp']:,.0f}", f"{r['LB']:,.0f}", f"{100 * r['cert_gap']:.2f}", "n/r" if nr else f"{s:,.0f}"]
        full.append(row)
        if r["eta"] == 200 or ds == "nyc": short.append(row)
h = ["Dataset", "$\\eta$ (m)", "$\\gamma$", "$U$ (m)", "$L$ (m)", "Gap (%)", "Time (s)"]
write("cert", "lrrrrrr", h, short); write("cert_full", "lrrrrrr", h, full)
write_csv("TableS11", ["dataset", "eta_m", "gamma", "U_m", "L_m", "gap_pct", "time_s"], [[c.replace(",", "") for c in r] for r in full])

# snapshot comparison: gamma = 0.1 with release shares; all levels in Table S12
short, full = [], []
for ds in DS:
    for r in sorted(sel(snap, ds, "ROCAP-eta200"), key=lambda r: r["gamma"]):
        if r["gamma"] not in (0.05, 0.1, 0.2): continue
        U = r["util_in"]
        for m in ["ROCAP-eta200"] + BASE:
            if m == "ROCAP-eta200": v = [r[k] for k in ("cap0_in", "cap200_in", "adv_test", "succ_200_test", "vuln_test")]
            else: v = [interp(sel(snap, ds, m), U, "util_in", k) for k in ("cap0_in", "cap200_in", "adv_test", "succ_200_test", "vuln_test")]
            if v[0] is None: continue
            full.append([NAME[ds], f"{r['gamma']:.2f}", L(m), f"{U:,.0f}", f"{v[0]:.3f}", f"{v[1]:.3f}", f"{v[2]:.3f}", f"{v[3]:.3f}", f"{v[4]:.4f}"])
            if r["gamma"] != 0.1: continue
            t0 = [x for x in sel(tail, ds, "ROCAP-eta200") if abs(x["param"] - .1) < 1e-9][0]
            s0 = [x for x in sel(shc, ds, "ROCAP-eta200") if abs(x["param"] - .1) < 1e-9][0]
            a = t0["tail200_0.2"] if m == "ROCAP-eta200" else interp(sel(tail, ds, m), t0["util_test"], "util_test", "tail200_0.2", True)
            b = s0["p_over_0.2"] if m == "ROCAP-eta200" else interp(sel(shc, ds, m), s0["U"], "U", "p_over_0.2", True)
            short.append([f"{NAME[ds]} ({U:,.0f} m)" if m == "ROCAP-eta200" else "", L(m), f"{v[1]:.2f}", pc(a), pc(b), pc(v[3], 1), f"{v[2]:.2f}"])
write("snapshot", "llrrrrr", ["Dataset ($U$)", "Mechanism", "Worst case", "Over $2\\gamma$, design (%)", "Over $2\\gamma$, test (%)", "200 m success (%)", "Advantage"], short)
h = ["Dataset", "$\\gamma$", "Mechanism", "$U$ (m)", "Worst, 0 m", "Worst, 200 m", "Advantage", "200 m success", "Bayes vuln."]
write("snapshot_full", "lrlrrrrrr", h, full)
write_csv("TableS12", ["dataset", "gamma", "mechanism", "U_m", "worst_eta0", "worst_eta200", "advantage", "success200", "bayes_vulnerability"], [[c.replace(",", "") for c in r] for r in full])

# optimal GeoGI on subgraphs: one level per dataset; six settings in Table S13
short, full = [], []
for ds, gs in (("porto", (0.1, 0.2)), ("tdrive", (0.3, 0.4)), ("geolife", (0.2, 0.3))):
    for g in gs:
        rows = {r["mech"]: r for r in load("optgeo_*.jsonl") if not r.get("infeasible") and r["dataset"] == ds and r["n"] == 150 and abs(r["gamma"] - g) < 1e-9}
        for m in ["ROCAP", "GEM", "GEM+remap", "OPT-GeoGI", "CAP+GeoGI"]:
            if m not in rows: continue
            r = rows[m]; t = "tail0.2" if 2 * g <= 0.2 + 1e-9 else "tail0.5"
            c = [f"{r['util']:,.0f}", f"{r['train_worst']:.2f}", pc(r["train_" + t]), pc(r["test_" + t]), pc(r["succ200"], 1)]
            full.append([NAME[ds], f"{g:.1f}", L(m)] + c + ["--" if m == "ROCAP" else f"{1000 * r['param']:.1f}"])
            if g == gs[0]: short.append([f"{NAME[ds]}, {g:.1f}" if m == "ROCAP" else "", L(m)] + c)
write("optgeo", "llrrrrr", ["Dataset, $\\gamma$", "Mechanism", "$U$ (m)", "Worst case", "Over $\\tau$, design (%)", "Over $\\tau$, test (%)", "200 m success (%)"], short)
write("optgeo_full", "lrlrrrrrr", ["Dataset", "$\\gamma$", "Mechanism", "$U$ (m)", "Worst case", "Over $\\tau$, design (%)", "Over $\\tau$, test (%)", "200 m success (%)", "$\\epsilon$ (1/km)"], full)
write_csv("TableS13", ["dataset", "gamma", "mechanism", "U_m", "worst", "over_tau_design_pct", "over_tau_test_pct", "success200_pct", "epsilon_per_km"], [[c.replace(",", "") for c in r] for r in full])

# sequences, identification, analytics
T, H, out = load("traj_*.jsonl"), load("home_*.jsonl"), []
for ds in DS:
    R = {r["mech"]: r for r in T if r["dataset"] == ds and r.get("matched_to") == "eta200_g0.1"}
    Hh = {r["mech"]: r for r in H if r["dataset"] == ds}
    for k, m in enumerate(["ROCAP-eta200", "GEM", "GEM+remap", "PL-proj+remap", "coin"]):
        r, hm = R[m], Hh["ROCAP" if m == "ROCAP-eta200" else m]
        home = max(hm["em200"][0], hm["pooled200"][0])
        best = min(r[x] for x in ("filter", "smooth", "viterbi", "smooth2"))
        out.append([NAME[ds] if k == 0 else "", L(m)] + [f"{r[x]:,.0f}" for x in ("filter", "smooth", "viterbi", "smooth2")]
                   + [f"{best:,.0f}", pc(home), pc(r["reid_top1"], 1), f"{r['density_jsd']:.2f}", f"{r['od_l1']:.2f}"])
write("traj", "llrrrrrrrrr", ["Dataset", "Mechanism", "Filter (m)", "Smooth (m)", "Viterbi (m)", "2nd order (m)", "Best attack (m)",
      "Home found (%)", "Trip re-id. (%)", "Density JSD", "OD error"], out)

# online release
out = []
for ds in DS:
    R = {r["mech"]: r for r in load("onlinerob_*.jsonl") if r["ds"] == ds and abs(r["gamma"] - .2) < 1e-9}
    for k, m in enumerate(["ROCAP-online-robust", "ROCAP-online", "GEM", "GEM+remap", "GEM+adaptive-remap"]):
        r = R[m]; on = m.startswith("ROCAP"); inc = max(r["over_2g"], r["over_2g_alt"], r["over_2g_so"])
        out.append([NAME[ds] if k == 0 else "", L(m), f"{r['U']:,.0f}", pc(r["frac_g_eq_gamma"]) if on else "--", pc(inc), pc(r["over_2g_sox"]),
                    f"{r['smooth']:,.0f}", f"{r['secs_median']:.1f}" if on else "--"])
write("online", "llrrrrrr", ["Dataset", "Mechanism", "$U$ (m)", "Target met (%)", "Over $2\\gamma$, in class (%)", "Over $2\\gamma$, outside (%)",
      "Smoothing error (m)", "LP time (s)"], out)

# datasets (counts as in evaluation/q1/make_numbers.py)
src = open(os.path.join(HERE, "..", "q1_revision", "tab_data.tex")).read().split("\\midrule")[1].split("\\bottomrule")[0]
rows = [[c.strip() for c in l.replace("\\\\", "").split("&")] for l in src.strip().splitlines() if "&" in l]
write("data", "lrrlrr", ["Dataset", "Intersections", "Road segments", "Split date", "Users", "Trips"], rows)
print("tables written")
