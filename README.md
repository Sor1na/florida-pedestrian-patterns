# Built for Cars, Deadly for Walkers

**Mining the roadway conditions behind Florida's pedestrian deaths, 2020–2024**

Yelysei Shkirpan · Capstone Project, B.S. Data Science · Eastern Florida State College · Fall 2026 · final package, December 2026

## Purpose

From 2020 through 2024, 3,736 pedestrians were killed in Florida crashes; 3,053 of them on urban roads that are not freeways. This project answers one question from the approved proposal:

> *Which combinations of roadway class, posted speed limit, lighting, crossing location, and time of day most frequently characterize fatal pedestrian crashes on Florida's urban roads from 2020 through 2024, and which counties concentrate the most deaths under each pattern?*

It does so with a PostgreSQL database of every death, a validated and rerunnable pipeline, a pre-registered association-mining experiment tested once on a held-out year, and a dashboard. Every number in the report can be traced to a file in this repository, and the whole chain can be rebuilt from a fresh clone.

**Audience.** Safety planners at FDOT's State Safety Office and Florida's metropolitan planning organizations, who decide each year which FHWA proven countermeasures (lighting, crossings, medians, speed management) to fund, on which kinds of road and in which counties. Secondary readers: the instructor and peer reviewers, who check that each claim is backed by evidence.

**The answer in four lines.** Twenty condition combinations named from 2020–2023 predicted their shares of the 2024 deaths to within 0.82 percentage points on average (95% interval 0.66–1.52), against 2.57 for the assumption that the five conditions are unrelated; 17 of the 20 recurred. The largest roadway combination is the lighted 45–50 mph principal arterial at night (8.6% of deaths in 2020–2023, 8.0% in 2024). The statewide list hides a geographic split: the combinations on principal arterials posted 55 mph or more are 1–3% of deaths in the five most populous counties and 5–9% elsewhere. These are shares of deaths, not risk; the design is descriptive; 2024 is a provisional file.

## Start here

| If you want to… | Open |
|---|---|
| read the result in one page | [`docs/Executive_Summary_Shkirpan.pdf`](docs/Executive_Summary_Shkirpan.pdf) ([Markdown](docs/Executive_Summary_Shkirpan.md)) |
| read the full argument | [`docs/Final_Technical_Report_Shkirpan.pdf`](docs/Final_Technical_Report_Shkirpan.pdf) ([Markdown](docs/Final_Technical_Report_Shkirpan.md)) |
| use the dashboard | download or clone the repository and open [`dashboard/index.html`](dashboard/index.html) in a browser (one self-contained file, works offline) |
| see every deliverable and where it is | [`docs/DELIVERABLES.md`](docs/DELIVERABLES.md) |
| rebuild everything and compare with the committed outputs | [Run it](#run-it) below, then [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md) |
| take the project over | [`docs/HANDOFF.md`](docs/HANDOFF.md) |

## Directory map

```
README.md                    this page
WEEKLY_LOG.md                the week-by-week record (Weeks 4-13), as it was written
requirements.txt / .lock     Python packages: minimum versions / the exact versions that produced the evidence
.env.example                 configuration template (connection variables; no secrets)
CITATION.cff                 how to cite the project

sql/                         the database: 00_build_all.sql runs 01 schema, 02 triggers, 03 indexes, 04 views,
                             05 roles, 06-07 seeds, 08 data dictionary
queries/sample_queries.sql   six representative queries tied to the project question
pipeline/                    etl.py (eleven stages, six validation gates), run_scenarios.py (run, rerun, failures,
                             recovery), trace.py (one record end to end), profile_raw.py (raw-data profile),
                             sources.csv (pinned inputs with SHA-256), expected_counts.csv (reconciliation totals)
analysis/                    experiment.py (prepare, tune, test), experiment_config.json (pre-registered settings),
                             locked_params.json (parameters locked before the test year was read), report_figures.py
dashboard/                   index.html (the dashboard), build_dashboard.py and src/ (how it is built), data/ (the
                             aggregate tables behind every view), geo/ (county outlines), *.csv (the design specification)
tests/                       constraint tests, fixtures, cleaning-rule tests, checks of samples, code lists,
                             dashboard specification and dashboard build
tools/                       cold_start.py (rebuild and compare), download_sources.py, security_check.py,
                             make_synthetic_raw.py, md_to_pdf.py, deliverable_inventory.py and smaller helpers
samples/                     five synthetic test records of the Week 4 model
docs/                        the final report and executive summary; SOURCES, GOVERNANCE_AND_ETHICS,
                             REPRODUCIBILITY, HANDOFF, SECURITY_CHECK, DELIVERABLES; the data dictionary;
                             ER and pipeline diagrams; the weekly documents (Week4 ... Week13)
docs/profile/                measured profile of the raw files (counts only)
docs/evidence/               logs and result files behind every claim; *_synthetic = from synthetic inputs,
                             week7, week10, week11 = from the real files (aggregates, masked), final = this package
docs/figures/                the report's figures
.github/workflows/ci.yml     continuous integration: rebuilds and tests everything on synthetic inputs
```

Not in the repository, on purpose: `data/raw/` (the six source files, 170 MB), the local database, and run logs from real data. No real FARS row, password, token or key is committed ([`docs/SECURITY_CHECK.md`](docs/SECURITY_CHECK.md)).

## Requirements

- PostgreSQL 16 with its command-line tools (`psql`, `createdb`, `dropdb`) on the PATH. Evidence was produced on 16.15 (Windows 10) and 16 (Ubuntu, CI).
- Python 3.11 or later. Evidence was produced on 3.14.3; CI runs 3.11.
- For the PDFs only: Microsoft Edge or Google Chrome.
- About 1.5 GB of free memory and 200 MB of disk for the real files.

## Setup

```
git clone https://github.com/Sor1na/florida-pedestrian-patterns.git
cd florida-pedestrian-patterns
python -m venv .venv
.venv\Scripts\activate                 # Linux/macOS: source .venv/bin/activate
pip install -r requirements.lock       # the exact versions; or: pip install -r requirements.txt
```

Connection settings are the standard PostgreSQL environment variables (`PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`); [`.env.example`](.env.example) lists them and shows how to load them in bash and PowerShell. No password is stored anywhere in the project: if your server asks for one, type it at the prompt or let libpq read your own password file. On a default Windows installation set `PGUSER=postgres`.

## Run it

### A. Everything, without the real data (about two minutes)

```
python tools/cold_start.py
```

Creates three throwaway databases (`ped_cold_*`), builds the schema, runs the 56 constraint tests and the sample queries, runs the six pipeline scenarios on synthetic inputs (a run, a rerun, two deliberate failures, a killed run, its restart), traces two records, runs the experiment, builds and checks a dashboard, and compares what it produced with the committed files. It rewrites evidence logs in place, so run it in a fresh clone. This is also what CI does on every pull request.

### B. With the real data

```
python tools/download_sources.py                                    # six public files into data/raw/, verified by SHA-256
createdb ped_safety
psql -d ped_safety -v ON_ERROR_STOP=1 -f sql/00_build_all.sql       # schema, views, roles, seeds (drops and recreates schema public)
python pipeline/etl.py run                                          # eleven stages, six gates; safe to run again
python pipeline/etl.py status                                       # last runs, rows in and out per step, failed checks, rejects
psql -d ped_safety -f tests/verify_cleaning_rules.sql               # 26 post-load tests of the cleaning rules
psql -d ped_safety -f queries/sample_queries.sql                    # six representative queries
python dashboard/build_dashboard.py                                 # rebuilds dashboard/index.html and dashboard/data/
python tests/check_dashboard_build.py                               # checks the built page against the evidence
python analysis/report_figures.py                                   # the report's static figures
python tools/md_to_pdf.py docs/Final_Technical_Report_Shkirpan.md   # how every PDF in docs/ is made
```

The experiment is deliberately not in this list. Its `test` stage read the held-out year once, on 2026-11-01, and refuses to run again against the committed evidence. To verify it, reproduce it into a scratch folder and compare:

```
python tools/cold_start.py --real      # everything in A, plus the real load and a re-run of prepare, tune, test
```

`sql/00_build_all.sql` drops and recreates the `public` schema: point it only at a database made for this project.

## Expected outputs

| Command | What you should see |
|---|---|
| `python tools/cold_start.py` | every step `ok`; `comparisons: N identical, 0 different`; a summary in `docs/evidence/final/cold_start/SUMMARY.md` |
| `psql … -f tests/test_constraints.sql` (inside the cold start) | `56 tests, 56 passed, 0 failed`: 49 invalid records rejected by the named constraint, 7 valid edge cases accepted |
| `python pipeline/run_scenarios.py --synthetic` (inside the cold start) | `scenario checks: 19 passed, 0 failed`; content fingerprint `c0656528b64a…` after the first run, the rerun and the restart |
| `python pipeline/etl.py run` on the real files | `RUN n SUCCEEDED` in about 25 seconds; 3,690 crashes, 4,200 vehicles, 3,736 pedestrian deaths, 3,736 typing records, 335 county-year populations; 94 checks, of which one is a warning (block-group share, see known issues); `fingerprint of the data tables after the run: 785c4dcfe4f357904b944ee0003a51a1` |
| `tests/verify_cleaning_rules.sql` on the real load | 25 passed, 1 failed; the one failure is the block-group share, which cannot pass until the walkability join exists |
| `python tools/cold_start.py --real` | additionally: the same fingerprint as above; tuning selects minimum support 0.03 and minimum lift 1.5; all fifteen result tables identical to `docs/evidence/week11/`; the rebuilt dashboard identical to `dashboard/` |
| `python dashboard/build_dashboard.py` | `dashboard/index.html`, nine aggregate tables in `dashboard/data/` and `build_manifest.json` with the hash of every input and output |
| `python tests/check_dashboard_spec.py` / `check_dashboard_build.py` | `All checks passed` (272 checks of the design; the build check prints its own total) |

The headline numbers a correct rebuild reproduces: 695 / 819 / 780 / 774 / 668 deaths by year; 3,053 in the analysis population; candidate error 0.82 pp against 2.57 pp for the baseline; 17 of 20 patterns replicated; permutation p = 0.002.

## Tests and continuous integration

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every pull request and every push to `main`, against a fresh PostgreSQL 16, with synthetic inputs only: the sample-record and code-list checks, the dashboard specification check, the pin check of the real inputs against the profile manifest, the database build with its 56 constraint tests, the six pipeline scenarios, both record traces, the three experiment stages, the dashboard build with its check, the security check, and the check that the file inventory matches the tracked files. What each test covers and where its evidence is: [`docs/DELIVERABLES.md`](docs/DELIVERABLES.md), section 3.

## Data, ethics, and limits in brief

- **Sources.** NHTSA FARS National CSV files 2020–2024 (2024 is the provisional Annual Report File) and U.S. Census Bureau Vintage 2025 county population estimates: public-domain federal data, pinned by SHA-256. Inventory, licences and access: [`docs/SOURCES.md`](docs/SOURCES.md).
- **Ethics.** FARS describes real deaths. Person-level rows stay in the local database; the repository and the dashboard hold aggregates and synthetic records only; race and ethnicity are not loaded; age, sex and alcohol never define a pattern; counts under 20 are not ranked. The full statement: [`docs/GOVERNANCE_AND_ETHICS.md`](docs/GOVERNANCE_AND_ETHICS.md).
- **Limits.** Shares of deaths, not risk per pedestrian (no exposure data). Descriptive, not causal. One provisional hold-out year. Urban, non-freeway roads only. The planned walkability item was not built. Known issues and what to do when the 2024 Final file appears: [`docs/HANDOFF.md`](docs/HANDOFF.md).

## Citing and AI assistance

Shkirpan, Y. (2026). *Built for Cars, Deadly for Walkers: Mining the roadway conditions behind Florida's pedestrian deaths, 2020–2024* [Capstone project, Eastern Florida State College]. https://github.com/Sor1na/florida-pedestrian-patterns

Data citations are in [`docs/SOURCES.md`](docs/SOURCES.md), section 6; machine-readable citation metadata in [`CITATION.cff`](CITATION.cff).

I used Claude (Anthropic), an AI assistant, to help draft code, tests and documentation wording and to assemble this final package; each document states where. The question, scope, sources, business rules, experiment design and decisions come from my approved proposal and my weekly work. I reviewed the generated material and I am responsible for the content.
