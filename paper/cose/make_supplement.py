"""Supplementary material S1 for the Word manuscript: writes content_supp.tex (read by build_docx.py --supp) and csv/*.csv.
Tables S1-S10 come from ../q1_revision/make_supplement.py, Tables S11-S13 from make_tables.py.
Usage: python make_tables.py && python make_supplement.py && python build_docx.py --supp"""
import os, re, subprocess, sys, tempfile, shutil, glob

HERE = os.path.dirname(os.path.abspath(__file__)); CSV = os.path.join(HERE, "csv")
tmp = tempfile.mkdtemp()
subprocess.run([sys.executable, os.path.join(HERE, "..", "q1_revision", "make_supplement.py"), tmp], check=True)
for f in glob.glob(os.path.join(tmp, "csv", "*.csv")): shutil.copy(f, CSV)
src = open(os.path.join(tmp, "supplement.tex")).read()


def clean(t):
    t = re.sub(r"\\hd\{((?:[^{}]|\{[^{}]*\})*)\}", lambda m: m.group(1).replace("\\\\", " "), t)
    t = t.replace("where the full $|V|^2$ LP can", "where the LP over all pairs of locations can").replace("$U^\\star$", "$U^*$").replace("\\ROCAP{}", "RoCap").replace("adapt.\\\\ remap", "adaptive remap").replace("NYC", "Manhattan")
    t = t.replace("Proposition~5", "Proposition 5").replace("150-vertex", "150-intersection").replace("per vertex", "per location")
    t = t.replace("posterior ball mass", "belief in any ball").replace("releases", "reports").replace("\\%", "%")
    t = t.replace("with $K$ initial", "with $K$ initial").replace("row-and-column generation", "row-and-column generation")
    return t


def block(key):
    part = next(t for t in re.split(r"(?=\\begin\{longtable\})", src) if "\\label{tab:%s}" % key in t)
    m = re.search(r"\\begin\{longtable\}\{(\w+)\}\n\\caption\{(.*?)\}\\label\{tab:%s\}\\\\\n\\toprule (.*?) \\\\ \\midrule \\endfirsthead.*?\\endfoot\n(.*?)\n\\end\{longtable\}" % key, part, re.S)
    spec, cap, head, body = m.groups()
    cap, head, body = clean(cap), clean(head), clean(body)
    cols = head.split(" & ")
    spec = "".join("l" if c.strip() in ("Dataset", "Mechanism", "Policy", "Dates", "Bracket") else "r" for c in cols)
    return f"\\begin{{table}}\n\\caption{{{cap}}}\n\\label{{tab:{key}}}\n\\begin{{tabular}}{{{spec}}}\n{head} \\\\\n{body}\n\\end{{tabular}}\n\\end{{table}}\n"


def extra(key, name, cap):
    return f"\\begin{{table}}\n\\caption{{{cap}}}\n\\label{{tab:{key}}}\n\\input{{tables/{name}}}\n\\end{{table}}\n"


S11 = extra("S11", "cert_full", r"Certified quality of RoCap for all main settings on full city graphs, with the columns of the corresponding table in the main text. n/r: not reported, because the instance was solved twice and the logged time does not measure either solve cleanly.")
S12 = extra("S12", "snapshot_full", r"Disclosure of a single report at equal distortion for three cap levels ($\eta=200$ m). Worst, 0 m and 200 m: largest belief in any single intersection and in any 200 m ball, for the design prior. Advantage, 200 m success and Bayes vulnerability (probability of guessing the exact intersection): averages over the evaluation period.")
S13 = extra("S13", "optgeo_full", r"Comparison with optimal GeoGI on central subgraphs of 150 intersections ($\eta=200$ m), six settings. Over $\tau$: share of reports after which the belief in some 200 m ball exceeds $\tau$, with $\tau=0.2$ for $\gamma=0.1$ and 0.5 otherwise, for an adversary with the design or the test prior.")

parts = ["\\title{Supplementary material S1 for “Certified near-optimal location obfuscation on road networks under a posterior disclosure cap”}",
"This document contains the complete results behind the tables and figures of the main text. Table numbers with the prefix S refer to this document. All runs use the road graphs, priors and time splits described in the main text. Every table is also provided as a CSV file with full precision and, in some cases, additional columns.",
"\\section{Certification}", "Table~\\ref{tab:S1} checks the certificate against exact solutions on small graphs. Table~\\ref{tab:S11} lists the certified gap of every main setting on the full graphs.", block("S1"), S11,
"\\section{Errors in the prior and drift}", "Tables~\\ref{tab:S2} to~\\ref{tab:S5} support the analysis of a changing population in Section 5.4 of the main text: updating the prior, holding the later prior, designing with a margin, and estimating the prior privately.", *[block(f"S{i}") for i in (2, 3, 4, 5)],
"\\section{Disclosure and inference at equal distortion}", "Table~\\ref{tab:S6} gives the share of highly revealing reports for every parameter value, Table~\\ref{tab:S12} extends the single-report comparison to three cap levels, Table~\\ref{tab:S13} extends the comparison with optimal GeoGI, Table~\\ref{tab:S7} compares the cap with a limit on average success, and Table~\\ref{tab:S8} gives both home-inference attacks.", block("S6"), S12, S13, block("S7"), block("S8"),
"\\section{Traffic statistics}", "Table~\\ref{tab:S9} reports traffic statistics before and after statistical correction for the known mechanism.", block("S9"),
"\\section{Online release}", "Table~\\ref{tab:S10} gives the online results for each adversary.", block("S10")]
open(os.path.join(HERE, "content_supp.tex"), "w").write("\n\n".join(parts) + "\n")
print("content_supp.tex written")
