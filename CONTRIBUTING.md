# Contributing

This repository accompanies the MIRAGE paper. It measures location privacy as the expected error
of an optimal Bayesian adversary on a road graph, and implements MIRAGE, an optimal graph-native
obfuscation mechanism, alongside six heuristic baselines. It is research code behind a submitted
paper, so some parts are open to change and some are not.

## What is welcome

- Bug fixes in `algorithms/`, `evaluation/` or `data/processing_script/`.
- Reproductions: re-running the pipeline on another machine, another Python or SciPy version, or
  another city's OSM graph, and reporting how close the numbers come. Open an issue with the
  commands you ran and the output files you got.
- New baseline mechanisms in their own folder under `algorithms/`, following the structure of the
  existing ones (a mechanism module plus a `*_simulation.py` driver).
- Documentation fixes in the README, `algorithms/README.md`, `data/README.md` and the per-algorithm
  READMEs.

## Discuss in an issue first

Open an issue and wait for agreement before you change any of these:

- **Reported results.** Anything that changes a number in `results/`, `evaluation/` output files,
  `paper/tables/` or the README: mechanism parameters, region sizes, distortion budgets, seeds,
  adversary models, priors, metrics.
- **Paper and manuscript files.** Everything in `paper/`: `manuscript/`, `manuscript_springer/`,
  `tmc_submission/`, and the generated figures and tables.
- **The canonical data contract** in `data/README.md` (graph and trajectory formats, invariants).
  Mechanisms must not modify the graph.
- **The adversary and metric code** in `evaluation/attacker_models.py` and
  `evaluation/adversary_priors.py`, which every result depends on.
- Large refactors.

## Setup

```bash
pip install -r requirements.txt
```

`data/processed_data/device_locations.csv` is stored with Git LFS (about 470 MB); run
`git lfs install` before cloning, or `git lfs pull` afterwards. Raw GeoLife, T-Drive and Porto data
are not redistributed. The processing scripts fetch and build them:

```bash
python3 data/processing_script/build_real_graph.py
python3 data/processing_script/process_geolife_real.py
python3 data/processing_script/process_tdrive.py
```

## Checking a change

There is no test suite. Check a change by re-running the scripts it affects and comparing their
output with the committed files. Several evaluation scripts have a `--quick` mode with a small
sample, meant for this:

```bash
python3 evaluation/run_adversarial.py --quick
python3 evaluation/run_mirage.py --dataset geolife_real --quick
python3 evaluation/run_real_graph.py --quick
```

`--quick` writes to the same output paths as a full run. Do not commit its output; restore the
committed files with `git checkout -- results evaluation paper` before you commit. If your change
is meant to leave results unchanged, a full re-run of the affected script should reproduce the
committed numbers.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Keep the PR small and focused on one thing.
3. Re-run the affected scripts as above.
4. In the PR description, say what changed, which scripts you ran, whether any committed output
   changed, and link the issue.

Rules specific to this repository:

- Do not commit raw or large data. `data/original_data/` downloads, map-matched
  `device_locations*.csv` files, `*_utm.npy` and `cache/` directories are gitignored.
- Do not edit figures or tables by hand. Regenerate figures with
  `python3 evaluation/make_figures.py`, which reads saved results and writes to `paper/figures/`
  and `paper/manuscript*/figures/`.
- Distortion and adversary error are both graph shortest-path distances in metres. Keep new code
  on that scale so mechanisms stay comparable.

## Reporting bugs

Open an issue with:

- your OS, Python version, and the numpy, scipy, networkx and osmnx versions;
- the exact command, including `--dataset` and `--quick` if used;
- the full output or traceback;
- for a result that does not match, the file and number you expected and the number you got.

## License

By contributing, you agree that your contributions will be licensed under the same license as
this project (see [LICENSE](LICENSE)).
