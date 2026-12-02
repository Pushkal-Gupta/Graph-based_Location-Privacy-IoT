# AGENTS.md

## Project

Adversary-grounded location privacy on road graphs, plus MIRAGE: an optimal obfuscation
mechanism solved as one small LP per density-adaptive region. Privacy is the expected error of an
optimal Bayesian adversary (snapshot and Viterbi trajectory), in metres of graph shortest-path
distance. Every mechanism must be scored on that same scale and must not modify the graph.

## Setup

```bash
pip install -r requirements.txt
git lfs pull        # data/processed_data/device_locations.csv (~470 MB) is in LFS
```

## Commands

There is no test suite, linter or build. Run scripts from the repository root.

```bash
# data (downloads raw datasets into data/original_data/)
python3 data/processing_script/build_real_graph.py
python3 data/processing_script/process_geolife_real.py
python3 data/processing_script/process_tdrive.py

# quick checks (small samples; overwrite committed outputs)
python3 evaluation/run_adversarial.py --quick
python3 evaluation/run_mirage.py --dataset geolife_real --quick
python3 evaluation/run_real_graph.py --quick

# full results
python3 run_all.py                                   # grid simulations -> results/ -> deep analysis
python3 evaluation/run_mirage.py --dataset tdrive_real
python3 evaluation/mirage_ablation.py --dataset geolife_real
python3 evaluation/run_real_graph.py --dataset tdrive
python3 evaluation/energy_sensitivity.py
python3 evaluation/topology_dataset_comparison.py
python3 evaluation/make_figures.py                   # all paper figures from saved results
cd paper/manuscript && tectonic paper.tex
```

## Layout

- `algorithms/<mechanism>/` – one folder per mechanism: module + `*_simulation.py` driver; `mirage/mirage.py` is the LP mechanism.
- `evaluation/attacker_models.py`, `adversary_priors.py` – adversaries, priors, `MatrixDistCache`.
- `evaluation/run_*.py`, `mirage_ablation.py`, etc. – experiment drivers; outputs in `evaluation/<topic>/`.
- `evaluation/make_figures.py`, `plotstyle.py` – figure regeneration and shared style.
- `run_all.py`, `evaluation.py` – grid pipeline: `results/<algo>/` then comparison output.
- `data/processed_data/` – canonical graphs and trajectories; spec in `data/README.md`.
- `data/processing_script/` – dataset download, OSM graph build, map-matching.
- `results/<algo>/` – committed per-mechanism results.
- `paper/` – `manuscript/`, `manuscript_springer/`, `tmc_submission/`, generated `figures/`, `tables/`.

## Conventions

- Python 3; dependencies are floors in `requirements.txt`. Do not add dependencies without an issue.
- Scripts are standalone, insert their own paths into `sys.path`, use `argparse`, and force
  matplotlib's `Agg` backend. Module docstrings list inputs and outputs; keep them accurate.
- LPs use SciPy's HiGHS solver; distances use `scipy.sparse.csgraph` Dijkstra.
- Bootstrap CIs use a fixed `numpy.random.default_rng(seed)`.

## Rules / don't

- Do not change `paper/` or anything that moves a committed result (parameters, region sizes,
  budgets, seeds, adversary or prior code) without an agreed issue.
- Do not hand-edit generated figures, tables, `results/*/results.json` or `evaluation/` reports;
  regenerate them with the script that writes them.
- Do not commit `--quick` output; restore with `git checkout -- results evaluation paper`.
- Do not commit raw data, `device_locations*.csv` variants, `*_utm.npy`, or `cache/` directories.
- Mechanisms must follow the canonical data contract in `data/README.md` and leave the graph unchanged.

## Before you finish

Re-run each script your change touches (with `--quick` where it exists), confirm it completes,
and `git diff --stat` to check that only intended files changed. State in the PR whether any
committed result would change.
