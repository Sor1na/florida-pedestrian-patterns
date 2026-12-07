# Reproducibility: environment, seeds, and the cold-start test

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

What is needed to reproduce the project, what is fixed so that two runs give the same output, and the evidence that a fresh clone in a fresh environment does reproduce the committed results.

## 1. Environment

| Component | Evidence was produced with | Also tested with |
|---|---|---|
| Operating system | Windows 10 Pro 10.0.19045 | Ubuntu 24.04 (GitHub Actions) |
| PostgreSQL | 16.15 | 16 (the `postgres:16` container in CI) |
| Python | 3.14.3 | 3.11 (CI) |
| Packages | the 35 pins of [`requirements.lock`](../requirements.lock): pandas 3.0.6, NumPy 2.4.4, SciPy 1.17.1, pandera 0.34.1, psycopg 3.3.6, mlxtend 0.25.0, matplotlib 3.11.2, Markdown 3.11.2 and their dependencies | whatever `requirements.txt` resolves to in CI (minimum versions only) |
| PDF printing | Microsoft Edge, headless | — |

Notes that matter:

- **Line endings.** `analysis/locked_params.json` pins the SHA-256 of `analysis/experiment_config.json`, and the inventory pins every file. `.gitattributes` therefore checks out every text file with LF on every platform. Before this rule, a Windows clone with `core.autocrlf=true` produced a different hash of the configuration file and the test stage refused to run; the cold-start test found this, and the rule fixes it.
- **Time zone.** Log timestamps are local time with the offset written out. Nothing computed depends on the clock.
- **Locale and encoding.** Scripts read and write UTF-8 explicitly. On Windows set `PYTHONUTF8=1` and `PGCLIENTENCODING=UTF8` ([`.env.example`](../.env.example)) so console output of `psql` and Python agrees.
- **`tabulate`** is needed only by `pipeline/profile_raw.py` to write `PROFILE.md`. It was in `requirements.txt` and missing from the lock file; the cold-start test found that, and the lock file now pins it.

## 2. What is fixed

| Source of variation | How it is fixed | Where |
|---|---|---|
| Input files | pinned by size and SHA-256; gate G1 refuses a changed file | `pipeline/sources.csv` |
| Expected totals | Florida rows per file, deaths and crashes per year; gates G3 and G5 | `pipeline/expected_counts.csv` |
| Synthetic inputs | generator seed 7 (`random.Random(seed * 10000 + year)`), fixed member order and timestamps | `tools/make_synthetic_raw.py` |
| Experiment settings | one committed JSON file; its hash is written into every log and into the locked parameters | `analysis/experiment_config.json` |
| Hyperparameters | chosen on 2023 by a written rule, then locked with the commit and the hash of the rows used | `analysis/locked_params.json` |
| Random numbers | cluster bootstrap seed **20262024** (1,000 resamples); permutation null seed **20262025** (500 shuffles; 50 in CI) | `analysis/experiment_config.json`, key `seeds` |
| Order of results | patterns ranked by lift, then support, then itemset text; lift computed with exact integer arithmetic; outputs sorted before writing | `analysis/experiment.py` |
| The held-out year | read by one stage, once; every invocation is logged; a second run needs `--force` with a reason | `docs/evidence/week11/test_runs.log` |
| Bins | fixed in SQL views before any pattern was mined | `sql/04_views.sql` |
| Dashboard build | deterministic output; the build time is recorded only in the manifest | `dashboard/build_dashboard.py`, `dashboard/data/build_manifest.json` |

No stage uses the network, the current date, or an unseeded random generator to compute a result.

## 3. The cold-start test

**Procedure.** A new clone of the repository from GitHub in a new folder, a new virtual environment installed from `requirements.lock`, the six source files downloaded again from NHTSA and the Census Bureau with `python tools/download_sources.py` (all six matched their pinned size and SHA-256), a PostgreSQL 16 server with none of the project's databases, then one command:

```
python tools/cold_start.py --real
```

[`tools/cold_start.py`](../tools/cold_start.py) records the environment, runs every static check, builds the database and runs the 56 constraint tests and the sample queries, runs the six pipeline scenarios, both record traces and the three experiment stages on synthetic inputs, builds and checks a dashboard from the synthetic load, then, with `--real`, checks the six real files against their pins, profiles them, loads them twice (run and rerun), runs the cleaning-rule tests, re-runs `prepare`, `tune` and `test` into a scratch folder, measures storage, and rebuilds the dashboard. It then compares what it produced with the files as committed (`git show HEAD:<path>`).

**How outputs are compared.**

| Kind of output | Compared by | Why |
|---|---|---|
| result tables (CSV), the built dashboard page and its data tables | bytes, after line-ending normalisation | they contain no timestamps; any difference is a real difference |
| JSON summaries | content, after removing the keys that must differ between two runs (commit, timestamps, durations, database name) | the numbers must be equal; the run metadata cannot be |
| run logs | the facts they exist to record: constraint-test totals, the content fingerprint of the loaded tables, the scenario checks | every line carries a timestamp, and paths and server builds differ by machine |
| record traces | all lines except the header and the lines that name the run, the commit and the zip hash | same reason |

**Evidence.** [`evidence/final/cold_start/SUMMARY.md`](evidence/final/cold_start/SUMMARY.md) (environment, one row per step, one row per comparison), [`comparison.csv`](evidence/final/cold_start/comparison.csv) (the committed and the reproduced value side by side), and one log per step. Paths of the machine are replaced by `<repo>`, `<python>` and `<home>`; the real-data logs are written with `--redact-keys`.

**Result.** All 20 steps ran, and all 75 comparisons are `identical` (26 on synthetic inputs, 49 on the real files). The test ran on commit `f4bafb5`, cloned from GitHub; the commit after it adds this evidence and updates documents, and changes no code, input or result file. The run was on December 6, 2026 local time (the log stamps it in UTC, December 7). In particular:

| What | Committed | Reproduced on 2026-12-06 |
|---|---|---|
| Raw-data profile: twelve tables | `docs/profile/*.csv` (measured 2026-09-28) | all twelve identical |
| Real load: content fingerprint of the five data tables | `785c4dcfe4f357904b944ee0003a51a1` (run of 2026-10-11) | the same, for the run and for the rerun |
| Real load: rows | 3,690 crashes, 4,200 vehicles, 3,736 pedestrian deaths | the same |
| Hash of the exported transactions (3,053 rows) | `1894047c890e…` | the same |
| Hash of the 2020–2023 rows that tuning read | `dc54a893fd08…` | the same |
| Tuning: selected parameters | minimum support 0.03, minimum lift 1.5, 29 patterns on validation | the same; the nine-point grid table is identical |
| Test on 2024: fifteen result tables | `docs/evidence/week11/*.csv` | all fifteen identical |
| Test on 2024: summary | MAE 0.82 pp candidate, 2.57 pp baseline, 17 of 20 replicated, Spearman 0.92, permutation p = 0.002 | identical after removing commit, timestamps and durations |
| Dashboard | `dashboard/index.html` and the tables in `dashboard/data/` | identical |
| Synthetic load: content fingerprint | `c0656528b64a4e34ba381d7f356635ef` (Linux, PostgreSQL 16.14) | the same on Windows, PostgreSQL 16.15 |
| Synthetic scenarios | 19 of 19 automatic checks | the same |
| Constraint tests | 56 tests, 56 passed, 0 failed | the same; the result table is identical |
| Synthetic experiment: sixteen result tables | `docs/evidence/week10_synthetic/`, `week11_synthetic/` | all identical |

The committed pipeline evidence on synthetic inputs (Weeks 7–8) was produced on Linux with PostgreSQL 16.14 and is reproduced here on Windows with 16.15, so that part of the comparison is also a cross-platform one. The real-data rows compare runs on the same machine, on source files downloaded again on the day of the test, five to ten weeks apart (profile September 28, pipeline October 11, experiment November 1), in a newly created Python environment.

**Reported, not compared.** `tests/verify_cleaning_rules.sql` on the real load: 25 of 26 tests pass; the one that fails is the block-group share, which cannot pass while the walkability join does not exist ([`HANDOFF.md`](HANDOFF.md), known issue 1).

**The re-run of the test stage is not a second look at the test year.** It uses the committed code, the committed configuration and parameters chosen by the same rule on the same rows, writes into a scratch folder, changes no decision, and its only use is the comparison above. `docs/evidence/week11/test_runs.log` still shows one started and one completed run.

## 4. Measurements that replace the Week 9 estimates

The Week 9 architecture memo labelled four figures as estimates. Three are now measured on the real load, after the run and the rerun of the cold start (PostgreSQL 16.15, Windows 10; [`evidence/final/cold_start/07_real_storage.log`](evidence/final/cold_start/07_real_storage.log)):

| Quantity | Week 9 estimate | Measured |
|---|---|---|
| Database on disk | under 10 MB added by data and indexes | 13 MB in total after a run and a rerun, most of it the built schema, its seeds and the system catalogs; the four data tables with their indexes are 3.4 MB (crash 1,024 kB, pedestrian 912 kB, typing 752 kB, vehicle 680 kB). About half of that is the row versions the rerun replaced, which PostgreSQL reclaims at the next vacuum: after a single load the same four tables measured 1.8 MB (a separate measurement, not in the log) |
| Full scan of `v_ped_transactions` (3,053 rows, five joins) | under 50 ms | about 12 ms |
| Peak memory of `pipeline/etl.py run` | 0.3–0.6 GB | **about 1.2 GB** (peak working set of the Python process, read from the operating system while the run was in progress). The estimate was low by a factor of two: whole national CSV members are parsed before the Florida filter. It does not change the architecture decision; it is listed as known issue 7. |
| EPA block-group join | 1–3 minutes | not measured: the join was not built |

One run on the real files takes 22–25 seconds end to end, as in Week 7.

## 5. Reproducing a single piece

| To reproduce | Run | Compare with |
|---|---|---|
| the raw-data profile | `python pipeline/profile_raw.py` | `docs/profile/*.csv` (`git diff` should be empty) |
| the constraint tests | `psql -d <db> -f tests/test_constraints.sql` | `docs/evidence/03_constraint_tests.csv` |
| the pipeline scenarios | `python pipeline/run_scenarios.py --synthetic` | the fingerprint and CHECK lines of `docs/evidence/week7_synthetic/` |
| the experiment on real data | `python tools/cold_start.py --real` | `comparison.csv`, scope `real` |
| the report figures | `python analysis/report_figures.py` | `docs/figures/` |
| the dashboard | `python dashboard/build_dashboard.py` then `python tests/check_dashboard_build.py` | `dashboard/data/build_manifest.json` (hashes of inputs and outputs) |
| a PDF | `python tools/md_to_pdf.py docs/<name>.md` | page content; PDF bytes differ between runs because the browser stamps the creation time |
| the file inventory | `python tools/deliverable_inventory.py --check` | `docs/evidence/final/deliverable_inventory.csv` |

## 6. Limits of the reproduction

- The cold start ran on the machine that produced the real-data evidence. The synthetic half has also run on GitHub's Linux runners at every push; the real half has not been run on a second machine, because the real files are not in the repository. Anyone can do it: the files are public and `tools/download_sources.py` verifies them.
- Bit-identical floating-point results across different NumPy or SciPy builds are not guaranteed in general. They held here across two environments built five weeks apart from the same lock file. After an upgrade, a `DIFFERENT` row in the last decimal of a bootstrap interval would be expected behaviour; a different pattern list would not.
- PDFs and PNG figures are not compared byte for byte.
