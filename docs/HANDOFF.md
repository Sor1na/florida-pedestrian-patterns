# Maintenance and handoff note

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

For whoever runs, checks or extends this project next: what state it is in, what it needs, what will have to be done and when, how to recover from a failure, and what is known to be wrong or unfinished.

## 1. State at handoff

| Part | State | Verified by |
|---|---|---|
| Database (16 tables, 10 views, 3 roles) | complete | 56 constraint tests, 56 passed |
| Pipeline (11 stages, 6 gates) | complete for FARS and Census; the block-group stage is a logged no-op | six scenarios, 19 of 19 checks; real load reproduced with an identical content fingerprint |
| Experiment (prepare, tune, test) | complete; the held-out year was read once | fifteen result tables reproduced identically in the cold-start test |
| Dashboard (nine views) | built from the Week 12 design | `tests/check_dashboard_spec.py`, `tests/check_dashboard_build.py` |
| Report, executive summary, documentation | final | [`DELIVERABLES.md`](DELIVERABLES.md) |
| Continuous integration | green on synthetic inputs for everything up to Week 13; the three steps added with this package (dashboard build and check, security check, inventory check) passed on the author's machine and first run on GitHub when the package is pushed | `.github/workflows/ci.yml` |

The system is a single-machine, single-user, run-on-demand tool. Nothing is deployed, scheduled or hosted, and nothing depends on a paid service or an account.

## 2. What it needs to run

- PostgreSQL 16 and Python 3.11 or later; the packages of [`requirements.lock`](../requirements.lock). Setup and commands: [`README.md`](../README.md).
- The six pinned source files (170 MB) for a real-data run: `python tools/download_sources.py`. Everything else runs on the synthetic generator.
- No credentials. If the PostgreSQL server requires a password, it is the operator's own and is never written into the project ([`.env.example`](../.env.example)).

**What to back up.** The Git repository and the six raw files. The database is not backed up: it is rebuilt from those two in under a minute, and a dump would be a copy of restricted data.

## 3. Recurring and expected work

| When | What | How |
|---|---|---|
| NHTSA publishes the **2024 Final file** (expected during 2027) | replace the provisional year and re-read the hold-out | 1. Follow [`Week7_Pipeline_Shkirpan.md`](Week7_Pipeline_Shkirpan.md) §6.5: download under a new name, profile it, update the 2024 row of `pipeline/sources.csv` and `pipeline/expected_counts.csv`, commit, run `python pipeline/etl.py run`. 2. `python analysis/experiment.py prepare`, then `python analysis/experiment.py test --force "2024 Final file" --evidence-dir docs/evidence/week11_final2024`. Do **not** run `tune` again: the parameters stay locked. 3. Report both results side by side, rebuild the dashboard with the new evidence folder, and change "provisional" to the two release names (Week 12 §4, "What changes when the 2024 Final file arrives"). |
| A new FARS year (2025) is published | extend the window | add the file to `sources.csv` and `expected_counts.csv` after profiling it; widen the year CHECKs in `sql/01_schema.sql` and the year lists in `pipeline/etl.py`; decide in writing, before looking at it, whether 2025 becomes a second hold-out year (recommended) |
| A new Census vintage | refresh denominators | replace the file, update its pin; `county_population.vintage` records which release each row came from |
| A dependency or PostgreSQL upgrade | confirm nothing moved | `python tools/cold_start.py --real`; every comparison must stay `identical`; then regenerate `requirements.lock` with `pip freeze` |
| Before any publication or submission | confirm nothing sensitive is in the tree or the history | `python tools/security_check.py` |

## 4. When something fails

| Symptom | Where to look |
|---|---|
| the pipeline stops at a gate (G1–G6), was killed, or reports a held lock | [`Week7_Pipeline_Shkirpan.md`](Week7_Pipeline_Shkirpan.md) §6.2 (diagnose a run), §6.3 (recovery by failure), §6.4 (rejected records) |
| `etl.py status` | the last runs, rows in and out per step, failed checks, number of rejects; the run log is `logs/run_NNNN_<start>.log` |
| `experiment.py test` prints `REFUSED` | by design: the locked parameters are missing, the configuration or the fit rows changed since tuning, or the test already ran against that evidence folder. Read the message; `--force "<reason>"` is logged and is only for a new source release |
| `cold_start.py` reports `DIFFERENT` | `docs/evidence/final/cold_start/comparison.csv` names the file; the step log beside it has the full output. A difference in a result table after an upgrade is a finding to investigate, not noise to accept |
| CI is red | the `evidence` artifact of the run holds every log |
| a hash in `analysis/locked_params.json` does not match on Windows | the checkout converted line endings; `.gitattributes` now forces LF. Re-clone, or run `git rm -r --cached . && git reset --hard` |

Rolling back a load: check out the `sources.csv` and `expected_counts.csv` of the earlier commit, keep the matching raw files, and run the pipeline. The load replaces 2020–2024 in one transaction, so no manual delete is needed.

## 5. Known issues and limitations

Ordered by how much they limit what the results can be used for.

| # | Issue | Effect | What to do |
|---|---|---|---|
| 1 | **The walkability item was not built.** The EPA Smart Location Database was never downloaded; the block-group join stage logs itself as skipped; `block_group` is empty and `crash.geoid10` is NULL. | The item reads `unknown` for every row and is excluded from the mining. Gate G6 reports the block-group share as a warning, and `tests/verify_cleaning_rules.sql` fails its one block-group test on a real load (25 of 26 pass). The proposal's Objective 1 planned this item; it is **removed from the scope of the final package**. | Either build it (pin the EPA file, point-in-polygon join, the county-digit check of the cleaning plan, promote the warning to a gate) or delete the stage, the table and the warning. It needs geopandas and about 1 GB of download. |
| 2 | **2024 is the provisional Annual Report File** and is also the only hold-out year: 13.7% fewer deaths than 2023, 4.6% of them without an urban/rural code. | Every 2024 number, including the main result, may change. | Section 3, first row. |
| 3 | **County-level results are coarse.** The geographic split is tested for two county groups fixed in advance. The dashboard's county view describes 2020–2024 pooled and is not a test. | A single county's figures are descriptive; 36 of 67 counties have fewer than 20 deaths. | A second hold-out year would allow a county-group test with more than two groups. |
| 4 | **The baseline is weak by construction** (patterns were selected for lift ≥ 1.5, so independence under-predicts them), and the primary metric favours small patterns. Both are disclosed in the report (§6.2). | The size of the gap between candidate and baseline overstates the method's skill; the replication rate, the rank agreement and the permutation null carry the evidence. | A rolling-origin evaluation across 2021–2023 would add a fairer comparison; it must be labelled exploratory because 2024 has been seen. |
| 5 | **The dashboard's manual checks are not all done.** The automatic checks pass. The design's manual list (Week 12 §6.6: a full keyboard-only pass by someone other than the author, a screen-reader reading of two views, a walk-through with a planner) was not completed. | Accessibility is designed and partly verified, not certified. The countermeasure matrix has not been reviewed by a practitioner. | Run the Week 12 §6.6 list and the §2.3 walk-through questions; record the results next to `dashboard/README.md`. |
| 6 | **No licence file.** The repository is public without an open-source licence, so default copyright applies to the code and documents. | Others may read it and may not legally reuse the code. | The author decides: MIT for code and CC BY 4.0 for documents is the usual pair for coursework meant to be reused. |
| 7 | **Peak memory is higher than estimated.** One real-data run peaks at about 1.2 GB (measured), against the 0.3–0.6 GB estimated in Week 9, because whole national CSV members are parsed before the Florida filter. | None on a laptop with 8 GB; a problem on a 1 GB container. | Read the CSV members in chunks, or filter with `usecols` and a row filter while reading. |
| 8 | **Timings and versions differ by platform.** Synthetic zip files are byte-identical only with the same zlib build, so their SHA-256 differs between Windows and Linux; their content, and everything loaded from them, is identical (content fingerprint `c0656528…`). | Comparisons across machines must use the content fingerprint and the result tables, not the hashes of synthetic zips. | Nothing; `tools/cold_start.py` compares the right things. |
| 9 | **Two local traces in committed files.** `docs/evidence/week11/test_run.log` (and the two PDFs that quote it) contains the path of a temporary folder with a Windows user name, and six earlier commits carry the author's personal e-mail address in their metadata. | No secret and no data; a minor privacy point. | Left as is: the log is the record of the one test run and is not edited, and changing commit metadata would rewrite the public history. |
| 10 | **Single user, no scheduler.** An advisory lock prevents two runs on one database; there is no job schedule because the sources change at most once a year. | None at this scale. | `schtasks` or `cron` with `python pipeline/etl.py run` if ever needed (Week 8 §5). |
| 11 | **One disclosed leak of the test year into the design.** Speed and time-of-day bins were fixed in Week 6 from pooled single-variable frequencies that included 2024. | Small: the experiment measures joint structure, which the binning did not look at. | Keep the bins fixed; do not re-bin after seeing results. |
| 12 | **The dashboard build needs more than the dashboard role, and three texts of the Week 12 design were wrong.** `dashboard/build_dashboard.py` takes two `GROUP BY` counts from `v_ped_transactions` (in-scope deaths per year; deaths per value of each condition), which the read-only role `ped_dashboard` cannot read, so the build runs as the analyst or the owner. The build also found that the design said 33 unstable counties (36), 46% of person-years in the five largest counties (41%), "three in four" away from intersections (72.2%), and "unlit" for four patterns of which two carry no lighting item. The page uses the data; the Week 12 document, `dashboard/views.csv` and limitation block L4 keep the submitted wording. | None on the published numbers: the page and its data files are computed. L4 on the page still says "unlit high-speed arterial". | Add two aggregate views to `sql/04_views.sql` with a grant to `ped_dashboard`; correct the four texts in the design, `views.csv` and `limitations.csv` together (the specification check ties them). |

## 6. Conventions worth keeping

- **Evidence is committed, raw data is not.** A claim in a document points to a file under `docs/evidence/` or `docs/profile/`. Files from real data hold aggregates only; anything from synthetic inputs lives in a folder whose name ends in `_synthetic`.
- **Pins, not trust.** Inputs are pinned by SHA-256; expected totals are in `pipeline/expected_counts.csv`; experiment settings are in one committed JSON file whose hash is in every log.
- **Nothing is fixed by hand.** A rejected record changes a rule or a source file in a reviewed commit; it is never patched in the database.
- **Binning lives in views.** Changing a bin is one line in `sql/04_views.sql` and needs no reload — and, after this project's test, it needs a written reason.
- **The inventory is part of every commit.** `docs/evidence/final/deliverable_inventory.csv` lists every tracked file with its SHA-256, and CI fails when it is stale. Before committing: `git add -A`, then `python tools/deliverable_inventory.py`, then `git add` the CSV.
- **Documents are Markdown, PDFs are generated** (`python tools/md_to_pdf.py docs/<name>.md`). Edit the `.md`, regenerate the `.pdf`, commit both.
- **Texts in views are specifications.** `dashboard/views.csv` and `limitations.csv` are checked against the built page; change the CSV and the page together.

## 7. Where things are

The directory map is in the [`README.md`](../README.md); every deliverable with its purpose is in [`DELIVERABLES.md`](DELIVERABLES.md); sources and licences in [`SOURCES.md`](SOURCES.md); the rules for handling the data in [`GOVERNANCE_AND_ETHICS.md`](GOVERNANCE_AND_ETHICS.md); how to reproduce and what was reproduced in [`REPRODUCIBILITY.md`](REPRODUCIBILITY.md); the result of the security check in [`SECURITY_CHECK.md`](SECURITY_CHECK.md).

Contact: through the repository's issue tracker, https://github.com/Sor1na/florida-pedestrian-patterns/issues.
