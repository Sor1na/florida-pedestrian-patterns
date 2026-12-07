# Cold-start test: summary

Written by `tools/cold_start.py` `--real`. Every step's full output is in the log named beside it; every comparison is a row of [`comparison.csv`](comparison.csv).

## Environment

- date (UTC): 2026-12-07T02:22:01+00:00
- platform: Windows-10-10.0.19045-SP0
- python: 3.14.3
- git commit: f4bafb580711adaff49c310d8ee6da010841f9cc
- git branch: main
- working tree clean before the run: True
- postgresql: PostgreSQL 16.15, compiled by Visual C++ build 1944, 64-bit
- packages pinned in requirements.lock: 35; installed at the pinned version: 35

## Steps

| Step | Result | Seconds | Log |
|---|---|---|---|
| 00_environment | ok | 0.0 | [`00_environment.log`](00_environment.log) |
| 01_static | ok | 0.7 | [`01_static.log`](01_static.log) |
| 02_database_create | ok | 0.5 | [`02_database_create.log`](02_database_create.log) |
| 02_01_build | ok | 0.5 | [`02_01_build.log`](02_01_build.log) |
| 02_02_load_valid_records | ok | 0.1 | [`02_02_load_valid_records.log`](02_02_load_valid_records.log) |
| 02_03_constraint_tests | ok | 0.3 | [`02_03_constraint_tests.log`](02_03_constraint_tests.log) |
| 02_04_sample_queries | ok | 0.1 | [`02_04_sample_queries.log`](02_04_sample_queries.log) |
| 03_scenarios | ok | 45.0 | [`03_scenarios.log`](03_scenarios.log) |
| 04_trace_normal | ok | 0.7 | [`04_trace_normal.log`](04_trace_normal.log) |
| 04_trace_edge | ok | 0.7 | [`04_trace_edge.log`](04_trace_edge.log) |
| 05_experiment_synthetic | ok | 16.9 | [`05_experiment_synthetic.log`](05_experiment_synthetic.log) |
| 06_dashboard_synthetic | ok | 1.7 | [`06_dashboard_synthetic.log`](06_dashboard_synthetic.log) |
| 07_real_sources | ok | 0.7 | [`07_real_sources.log`](07_real_sources.log) |
| 07_real_profile | ok | 52.5 | [`07_real_profile.log`](07_real_profile.log) |
| 07_real_database | ok | 1.7 | [`07_real_database.log`](07_real_database.log) |
| 07_real_pipeline | ok | 46.7 | [`07_real_pipeline.log`](07_real_pipeline.log) |
| 07_real_cleaning_rules | ok | 0.2 | [`07_real_cleaning_rules.log`](07_real_cleaning_rules.log) |
| 07_real_experiment | ok | 52.1 | [`07_real_experiment.log`](07_real_experiment.log) |
| 07_real_storage | ok | 0.5 | [`07_real_storage.log`](07_real_storage.log) |
| 07_real_dashboard | ok | 1.7 | [`07_real_dashboard.log`](07_real_dashboard.log) |

## Reproduced outputs against the committed ones

75 comparisons: 75 identical, 0 different.

| Scope | Item | Compared by | Result |
|---|---|---|---|
| synthetic | `56 constraint tests (docs/evidence/03_constraint_tests.log)` | summary line | identical |
| synthetic | `docs/evidence/03_constraint_tests.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/04_sample_queries.log` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week7_synthetic/01_first_run.log` | content fingerprint of the loaded tables (md5) | identical |
| synthetic | `docs/evidence/week7_synthetic/02_rerun_same_inputs.log` | content fingerprint of the loaded tables (md5) | identical |
| synthetic | `docs/evidence/week7_synthetic/06_restart_after_interrupt.log` | content fingerprint of the loaded tables (md5) | identical |
| synthetic | `docs/evidence/week7_synthetic/01-07 scenario logs` | automatic scenario checks | identical |
| synthetic | `docs/evidence/week8/trace_normal.log` | trace lines without run, commit and zip-hash lines (sha256/16) | identical |
| synthetic | `docs/evidence/week8/trace_edge.log` | trace lines without run, commit and zip-hash lines (sha256/16) | identical |
| synthetic | `docs/evidence/week10_synthetic/tuning_grid.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/baseline_vs_candidate.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/error_analysis.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/patterns_rules.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/patterns_rules_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/patterns_topk.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/patterns_topk_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/permutation_null.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/permutation_summary.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/sensitivity_alcohol.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/sensitivity_alcohol_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/stability_by_year.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/stability_by_year_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/subgroup_county.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/subgroup_county_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/unknown_share_by_year.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| synthetic | `docs/evidence/week11_synthetic/results_summary.json` | JSON without commit, timestamps, durations (sha256/16) | identical |
| real | `docs/profile/00_manifest_sha256.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/01_inventory.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/02_unit_of_observation.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/03_column_drift.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/04_variable_profile.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/05_keys_duplicates_consistency.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/05b_st_case_reuse.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/06_category_frequencies.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/07_code_drift.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/08_coordinates_geography.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/08b_missingness_structure_consistency.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/profile/09_census_profile.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `pipeline load, 2020-2024 (docs/evidence/week7/runs/run_0001.log)` | content fingerprint of the loaded tables (md5) | identical |
| real | `rerun on the same inputs` | content fingerprint of the loaded tables (md5) | identical |
| real | `rows loaded: crash, vehicle, pedestrian` | finalize lines of the run log | identical |
| real | `analysis/locked_params.json: min_support` | value | identical |
| real | `analysis/locked_params.json: min_lift` | value | identical |
| real | `analysis/locked_params.json: top_k` | value | identical |
| real | `analysis/locked_params.json: n_patterns_validation` | value | identical |
| real | `analysis/locked_params.json: config_sha256` | value | identical |
| real | `analysis/locked_params.json: transactions_sha256` | value | identical |
| real | `analysis/locked_params.json: rows_through_validation_sha256` | value | identical |
| real | `docs/evidence/week10/tuning_grid.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/baseline_vs_candidate.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/error_analysis.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/patterns_rules.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/patterns_rules_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/patterns_topk.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/patterns_topk_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/permutation_null.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/permutation_summary.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/sensitivity_alcohol.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/sensitivity_alcohol_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/stability_by_year.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/stability_by_year_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/subgroup_county.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/subgroup_county_roadway.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/unknown_share_by_year.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `docs/evidence/week11/results_summary.json` | JSON without commit, timestamps, durations (sha256/16) | identical |
| real | `dashboard/index.html` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/a1_county_by_pattern.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/a2_countermeasures.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/c1_deaths_by_year.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/c2_county_rates.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/c3_single_conditions.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/f1_patterns.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/f2_trust.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/f3_stability.csv` | bytes after line-ending normalisation (sha256/16) | identical |
| real | `dashboard/data/f4_county_groups.csv` | bytes after line-ending normalisation (sha256/16) | identical |

## Reported, not compared

- `tests/verify_cleaning_rules.sql` on the real load: 25 passed, 1 failed. Failed: share of crashes with a block group (target >= 90%). The block-group share fails by design while the EPA join is not built (docs/HANDOFF.md, known issue 1).

Scope *synthetic* needs nothing but this repository. Scope *real* needs the six pinned files of `pipeline/sources.csv` in `data/raw/`; its outputs are aggregates, and no person-level row is written to this folder.
