# Data governance and ethics statement

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

The project counts people who died. Its sources are public, and it still handles them under stricter rules than the sources require. This page states those rules in one place, says where each one is enforced, and says what the results may and may not be used for. It consolidates decisions made in the approved proposal and in the Week 5–12 documents; nothing here is new policy.

## 1. Principles

1. **One row is one person who died.** No rule may remove a death from a count, merge two deaths, or invent a value for one.
2. **Person-level rows stay on one machine.** Only aggregates are published.
3. **Collect less.** A field that the question does not need is not loaded.
4. **Say what is not known.** Unknown codes stay visible; provisional data is labelled wherever it appears; uncertainty is shown beside the number it belongs to.
5. **Claim no more than the design supports.** Shares of deaths are not risk, and a description is not a cause.

## 2. Classification of the data

| Class | What it is | Where it may be | Examples |
|---|---|---|---|
| **Public** | published reference data and aggregates | the repository, the dashboard, the report | county names and populations, code labels, counts and shares by condition, county totals and rates |
| **Public once aggregated** | columns of the aggregate views: counts with no case key, coordinate or person attribute | the repository, the dashboard, the report, as counts | `v_county_rate.deaths_all`, `v_dash_pattern_county.deaths` |
| **Internal** | pipeline bookkeeping without case-level values | the repository when produced from synthetic inputs; from real inputs only after masking | run logs, row counts per step, validation results |
| **Restricted** | anything that identifies or describes one crash or one person | the local PostgreSQL database and the raw files only | case numbers (`st_case`), person numbers, coordinates, the trafficway name, age, sex, alcohol, the exact date and hour of a crash, `rejected_record.raw_record` |

The class of every one of the 148 documented columns (64 Restricted, 38 Internal, 30 Public, 16 Public once aggregated) is in the `sensitivity` column of [`data_dictionary.csv`](data_dictionary.csv) and is loaded into the database itself (`data_dictionary` table).

## 3. Controls, and where each is enforced

| Rule | Enforcement | Evidence |
|---|---|---|
| No real FARS row in the repository | `.gitignore` excludes `data/raw/`, `data/interim/`, `*.zip`, dumps and logs; every committed record under `tests/`, `samples/` and `docs/evidence/*_synthetic/` is synthetic; `tools/security_check.py` scans the tree and the whole Git history for raw files and for case-number patterns in the real-data evidence | [`SECURITY_CHECK.md`](SECURITY_CHECK.md) |
| Evidence from real files is masked | `--redact-keys` in `pipeline/etl.py` and `--redact` in `pipeline/trace.py` replace case numbers, CSV line numbers and rejected values | `docs/evidence/week7/` |
| The dashboard holds no person | database role `ped_dashboard` has SELECT on two aggregate views and reference tables only; the build script runs as the analyst and takes `GROUP BY` counts only, because two of its counts need a view that role cannot read ([`HANDOFF.md`](HANDOFF.md), known issue 12) | constraint tests E1–E6 in `tests/test_constraints.sql`; `sql/05_roles.sql`; `tests/check_dashboard_build.py` fails if a person-level column reaches the page or its data files |
| Published tables hold aggregates only | `dashboard/build_dashboard.py` selects counts from aggregate queries; `tests/check_dashboard_build.py` fails if an output contains a person-level column | `dashboard/data/build_manifest.json`, CI |
| RACE and HISPANIC are not loaded | the columns are not in the schema and not in the extract list of `pipeline/etl.py` | `sql/01_schema.sql`; `REQUIRED` in `pipeline/etl.py` |
| Age, sex, alcohol and hit-and-run never define a pattern | they are stratifiers in `analysis/experiment_config.json`, not item variables; the dashboard offers no filter on them | Week 10 §3.2–3.3 |
| Small numbers are not ranked | a county with fewer than 20 deaths carries `unstable_rate`; the dashboard prints counts without shares for a county with fewer than 20 in-scope deaths | `sql/04_views.sql`, dashboard views C2 and A1 |
| No street is named | the trafficway name is Restricted and appears in no view the dashboard reads | Week 12 §4 |
| No silent change of a value | no imputation; the only values turned to NULL are documented filler codes; every filter and join logs rows in and rows out | `etl_log`, `tests/verify_cleaning_rules.sql` |
| Raw files are immutable | read in place from the zips; SHA-256 checked by gate G1 before every run | `pipeline/sources.csv` |
| No secrets | the repository contains no password, token or key; database roles are `NOLOGIN`; CI uses a throwaway container with trust authentication | [`SECURITY_CHECK.md`](SECURITY_CHECK.md), [`.env.example`](../.env.example) |

## 4. Bias and representation

These follow from the measured profile of the raw files ([`Week6_Data_Cleaning_Plan_Shkirpan.md`](Week6_Data_Cleaning_Plan_Shkirpan.md) §5) and are repeated beside the findings in the report and on the dashboard.

- **Who is outside the patterns.** The analysis population is urban, non-freeway roads: 3,053 of 3,736 deaths. The 364 rural deaths, the 272 on freeways and the 47 with no urban/rural code are in every county rate and in no pattern. A rural county can have a high rate and contribute nothing to the list.
- **Unknowns are not random.** Posted speed is unknown for 18.5% of hit-and-run deaths and 2.6% of the others, so a pattern with a speed item under-represents hit-and-run deaths, which happen mostly at night.
- **Alcohol is a police-reported field** that is unknown for 38.5% of deaths (44.1% in 2024). The project makes no statement about impairment and never uses the field to describe a victim.
- **The test year is provisional.** The 2024 Annual Report File has 13.7% fewer deaths than 2023 and less complete roadway codes. Every 2024 figure carries the word "provisional".
- **No exposure data.** FARS counts deaths, not pedestrians or crossings. A large share says where deaths happened; it does not say where walking is most dangerous, and it says nothing about who walks there.
- **Geography can reverse a statewide reading.** The statewide list misdescribes the five most populous counties; the report and the dashboard show the split wherever the list is shown.

## 5. Permitted and non-permitted use

The analysis may be used to shortlist corridor types and county groups for further study, and to describe where pedestrian deaths in Florida have concentrated. It should not be used:

- **as a risk ranking** of roads, road types or counties: there is no exposure denominator;
- **as proof that a countermeasure works**: the design has no comparison group, and the countermeasure table is a checklist for an engineer's site review;
- **to rank individual roads, intersections or small counties**: counts under 20 are flagged and not ranked, and no location below the county is published;
- **to assign blame to victims**: person attributes are never pattern items;
- **without the provisional label** on any 2024 number.

## 6. Retention and disposal

| Item | Kept where | Until |
|---|---|---|
| Raw files (six, 170 MB) | the author's machine, read-only, outside Git | the end of the course; they can be downloaded again from the publishers at any time (`tools/download_sources.py`) |
| Local database with person-level rows | the author's machine | the end of the course; it is rebuilt from the raw files in under a minute, so no dump is kept and none is ever uploaded |
| Run logs from real data (`logs/`, unmasked) | the author's machine, ignored by Git | deleted with the database |
| Repository (code, synthetic data, aggregates, masked evidence) | GitHub, public | kept |

## 7. Responsibility and review

The author is the only data steward and the only person with access to the restricted data. Changes to a rule on this page are made in a commit that also changes the enforcing code or test named in section 3, so the rule and its enforcement cannot drift apart silently. The instructor and peer reviewers saw the rules in the proposal (Week 3), the cleaning plan (Week 6), the architecture memo (Week 9) and the dashboard design (Week 12).

If a reader finds a row in this repository that appears to describe a real person or a real crash, it is a defect: please open an issue on the repository without quoting the row.
