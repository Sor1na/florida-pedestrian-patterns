# Deliverable inventory

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

Every required item of the final package, the file that delivers it, and the evidence that it works. Section 2 maps the grading criteria to the same files; section 3 lists the tests. A machine-readable list of every tracked file with its size and SHA-256 is [`evidence/final/deliverable_inventory.csv`](evidence/final/deliverable_inventory.csv) (written by `python tools/deliverable_inventory.py`, verified by `--check`). Paths are relative to the repository root.

## 1. Required items

| # | Required | Delivered by | Evidence that it holds |
|---|---|---|---|
| 1 | Final technical report and executive summary | `docs/Final_Technical_Report_Shkirpan.pdf` (source `.md`); `docs/Executive_Summary_Shkirpan.pdf` (source `.md`) | every number cites a file under `docs/evidence/` or `docs/profile/`; Appendix C of the report maps topics to evidence |
| 2 | README: purpose, audience, directory map, setup, execution, expected outputs | `README.md` | the commands in it are the ones `tools/cold_start.py` ran |
| 3a | Source inventory, licence and access notes | `docs/SOURCES.md`; pins in `pipeline/sources.csv` and `docs/profile/00_manifest_sha256.csv`; `tools/download_sources.py` | CI compares the two pin files; the download tool fetched all six files from the publishers again on 2026-12-06 and every hash matched |
| 3b | Data dictionary | `docs/data_dictionary.md`, `docs/data_dictionary.csv` (148 columns: definition, source, allowable values, null meaning, sensitivity); loaded into the database by `sql/08_load_data_dictionary.sql` | view `v_dq_undocumented_column` returns no rows (gate G6) |
| 3c | Governance and ethics statement | `docs/GOVERNANCE_AND_ETHICS.md` | each rule names the code or test that enforces it |
| 4a | ER diagram | `docs/erd_conceptual.png` (`.svg`, `.mmd`); logical: `docs/erd_logical.png`, `docs/erd_logical_pipeline.png` | — |
| 4b | Schema documentation | `docs/Week5_Database_Design_Shkirpan.pdf`; report §3 and Appendix B; `docs/data_dictionary.md` | — |
| 4c | Database creation script | `sql/00_build_all.sql` (runs `01`–`08` in one transaction) | `docs/evidence/01_build.log`; rebuilt in the cold start |
| 4d | Constraints | `sql/01_schema.sql` (keys, NOT NULL, CHECK, EXCLUDE), `sql/02_cardinality_triggers.sql`, `sql/05_roles.sql` | `tests/test_constraints.sql`: 56 tests, 56 passed (`docs/evidence/03_constraint_tests.log`, `.csv`) |
| 4e | Representative queries | `queries/sample_queries.sql` (six queries tied to the question) | `docs/evidence/04_sample_queries.log` |
| 5a | Pipeline code | `pipeline/etl.py`, `pipeline/run_scenarios.py`, `pipeline/trace.py`, `pipeline/profile_raw.py` | `docs/Week7_Pipeline_Shkirpan.pdf` |
| 5b | Configuration template without secrets | `.env.example`; `pipeline/sources.csv`, `pipeline/expected_counts.csv`; `analysis/experiment_config.json` | `docs/SECURITY_CHECK.md` |
| 5c | Validation | six gates G1–G6 in `pipeline/etl.py`; `tests/verify_cleaning_rules.sql` | `docs/evidence/week7_synthetic/` (six scenarios, 19 of 19 checks); `docs/evidence/week7/` (real files, masked) |
| 5d | Transformation log | tables `etl_run`, `etl_log`, `validation_result`, `source_file`, `rejected_record`; one log file per run | `docs/evidence/week7/runs/`, `docs/evidence/week7_synthetic/runs/`; record traces in `docs/evidence/week8/` |
| 5e | Recovery instructions | `docs/Week7_Pipeline_Shkirpan.md` §6 (run, diagnose, recovery by failure, rejected records, new source version); `docs/HANDOFF.md` §4 | scenarios 3–6: two deliberate failures, a killed run, the restart |
| 6a | Analysis and data-mining code | `analysis/experiment.py` | CI runs all three stages |
| 6b | Experiment definition | `docs/Week10_Experiment_Design_Shkirpan.pdf`; `analysis/experiment_config.json`; `analysis/locked_params.json` | `docs/evidence/week10/` (tuning never read 2024) |
| 6c | Baseline | statistical independence, report §4.3; `docs/evidence/week11/baseline_vs_candidate.csv` | — |
| 6d | Evaluation | `docs/Week11_Evaluation_Shkirpan.pdf`; report §5; `docs/evidence/week11/results_summary.json` and fifteen tables | reproduced identically in the cold start |
| 6e | Error analysis | report §5.4; `docs/evidence/week11/error_analysis.csv`, `stability_by_year.csv`, `subgroup_county.csv`, `sensitivity_alcohol.csv` | — |
| 7 | Final dashboard with sources, units, uncertainty, limitations, accessibility | `dashboard/index.html` (nine views); built by `dashboard/build_dashboard.py` from `dashboard/src/`; aggregate tables in `dashboard/data/`; design in `docs/Week12_Dashboard_Design_Shkirpan.pdf`; static figures in `docs/figures/` | `tests/check_dashboard_spec.py` (272 checks of the design), `tests/check_dashboard_build.py` (the built page against the design and the evidence); `dashboard/data/build_manifest.json` |
| 8 | Dependency file, software versions, random seeds, environment notes | `requirements.txt`, `requirements.lock`; `docs/REPRODUCIBILITY.md` §1–2; seeds in `analysis/experiment_config.json` | `docs/evidence/final/cold_start/00_environment.log` |
| 9 | Cold-start test evidence and comparison of reproduced outputs | `tools/cold_start.py`; `docs/REPRODUCIBILITY.md` §3 | `docs/evidence/final/cold_start/SUMMARY.md`, `comparison.csv`, one log per step |
| 10a | Maintenance and handoff note, known issues | `docs/HANDOFF.md` | — |
| 10b | Security check | `tools/security_check.py`; `docs/SECURITY_CHECK.md` | `docs/evidence/final/security_check.log`; CI |
| 10c | Deliverable inventory | this file; `tools/deliverable_inventory.py` | `docs/evidence/final/deliverable_inventory.csv` |

## 2. Grading criteria

| Criterion | Where to look first | Then |
|---|---|---|
| Problem, audience, and value | report: executive summary and §1 | `README.md` (purpose, audience); `docs/Week12_Dashboard_Design_Shkirpan.pdf` §1 (the planner's four tasks) |
| Data sourcing, governance, and quality | report §2 | `docs/SOURCES.md`; `docs/GOVERNANCE_AND_ETHICS.md`; `docs/Week6_Data_Cleaning_Plan_Shkirpan.pdf`; `docs/profile/` |
| Database design and implementation | report §3.1–3.2, Appendix B | `docs/Week5_Database_Design_Shkirpan.pdf`; `sql/`; `tests/test_constraints.sql`; `queries/sample_queries.sql`; `docs/data_dictionary.md` |
| Pipeline reliability and lineage | report §3.3 | `docs/Week7_Pipeline_Shkirpan.pdf`; `pipeline/`; `docs/evidence/week7*/`; `docs/evidence/week8/` (traces) |
| Analysis, modeling, and evaluation | report §4–5 | `docs/Week10_Experiment_Design_Shkirpan.pdf`; `docs/Week11_Evaluation_Shkirpan.pdf`; `analysis/`; `docs/evidence/week10/`, `week11/` |
| Results and visualization | report §5; `dashboard/index.html` | `docs/Week12_Dashboard_Design_Shkirpan.pdf`; `dashboard/README.md`; `docs/figures/` |
| Final technical report | `docs/Final_Technical_Report_Shkirpan.pdf` | `docs/Executive_Summary_Shkirpan.pdf` |
| Reproducibility and documentation | `docs/REPRODUCIBILITY.md` | `README.md`; `tools/cold_start.py`; `docs/evidence/final/cold_start/`; `requirements.lock`; `.github/workflows/ci.yml` |
| Quality assurance, security, and ethics | report §7; `docs/SECURITY_CHECK.md`; `docs/GOVERNANCE_AND_ETHICS.md` | section 3 below; `docs/evidence/final/security_check.log` |
| Professional organization and handoff | `README.md`; this file | `docs/HANDOFF.md`; `WEEKLY_LOG.md`; `CITATION.cff` |

## 3. Tests

| Test | Covers | Needs | Result in the cold start |
|---|---|---|---|
| `tests/check_samples.py` | the three business rules on the five sample records | Python | all rules hold |
| `tests/check_code_domains.py` | every CHECK list equals the code labels | Python | agree |
| `tests/check_dashboard_spec.py` | the dashboard design: fields exist, order, tasks, chart forms, uncertainty and limitation beside every finding, alternative text, palette contrast and colour-vision separation | Python | 272 checks pass |
| pin check (in CI and `cold_start.py`) | `pipeline/sources.csv` equals the profile manifest | Python | match |
| `tests/test_constraints.sql` | keys, relationships, allowed values, "one or more" rules, access control | PostgreSQL + fixture | 56 of 56 |
| `queries/sample_queries.sql` | six representative queries run and return the fixture's known answers | PostgreSQL + fixture | output identical to the committed log |
| `pipeline/run_scenarios.py --synthetic` | first run, rerun without duplicates, tampered file stopped, bad records quarantined, killed run, restart | PostgreSQL | 19 of 19 checks; fingerprint `c0656528…` |
| `pipeline/trace.py --pick normal / edge` | one record from its CSV line to the county rate | the scenario load | identical to the committed traces |
| `analysis/experiment.py prepare / tune / test` | the experiment runs end to end; tuning cannot read the test year; the test refuses without locked parameters | the scenario load | sixteen tables identical |
| `tests/check_dashboard_build.py` | the built page: nine views in order, alternative text, tables, limitation blocks, palette, no external request, no person-level field, numbers equal the evidence, the under-20 guard | a built dashboard | pass |
| `tests/verify_cleaning_rules.sql` | 26 post-load tests of the five cleaning rules | a real load | 25 pass; the block-group share fails by design (known issue 1) |
| `tools/security_check.py` | credentials, forbidden files, case-level values, in the tree and the whole history | git | 0 blocking findings |
| `tools/cold_start.py --real` | all of the above, plus the reproduction of the real-data outputs | PostgreSQL, the six raw files | every comparison identical |
| `tools/deliverable_inventory.py --check` | the committed inventory matches the tracked files | git | match |

GitHub Actions runs the rows that need no real data on every pull request and every push to `main`.

## 4. What is not in the package, and why

| Item | Reason |
|---|---|
| The raw FARS and Census files | 170 MB of public files that anyone can download; pinned by hash; person-level rows are kept out of the repository by the ethics rules |
| A database dump | it would be a copy of restricted rows, and the database rebuilds from the raw files in under a minute |
| Unmasked run logs from real data | they contain case numbers |
| The recorded Week 8 demonstration | submitted in Canvas |
| The walkability item | not built; removed from scope (`docs/HANDOFF.md`, known issue 1) |
| A hosted dashboard | the dashboard is one self-contained HTML file that opens from disk; hosting is a repository setting, not part of the package |
