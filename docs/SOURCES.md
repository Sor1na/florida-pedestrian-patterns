# Source inventory, licences, and access notes

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

Everything this project uses that it did not create: data, reference documents, software, figures and text. For each item: who publishes it, which release was used, how it was obtained, under what terms, and where it enters the project. The machine-readable pins of the data files are [`pipeline/sources.csv`](../pipeline/sources.csv) and [`docs/profile/00_manifest_sha256.csv`](profile/00_manifest_sha256.csv); CI fails if the two disagree.

## 1. Data that is loaded

| # | Source | Publisher, release | Retrieved | File and size | SHA-256 (first 12) | Used for |
|---|---|---|---|---|---|---|
| 1 | Fatality Analysis Reporting System (FARS), National CSV 2020 | NHTSA, Final file | 2026-09-27 | `FARS2020NationalCSV.zip`, 31.0 MB | `b2806902b3da` | crashes, vehicles, persons, pedestrian crash typing |
| 2 | FARS National CSV 2021 | NHTSA, Final file | 2026-09-27 | `FARS2021NationalCSV.zip`, 35.2 MB | `743c19a13884` | same |
| 3 | FARS National CSV 2022 | NHTSA, Final file | 2026-09-27 | `FARS2022NationalCSV.zip`, 34.7 MB | `989448d7a2f3` | same |
| 4 | FARS National CSV 2023 | NHTSA, Final file | 2026-09-27 | `FARS2023NationalCSV.zip`, 34.2 MB | `edde841eb493` | same |
| 5 | FARS National CSV 2024 | NHTSA, **Annual Report File (provisional)** | 2026-09-27 | `FARS2024NationalCSV.zip`, 32.7 MB | `5112727a8c0d` | same; the held-out test year |
| 6 | County population totals, Vintage 2025 | U.S. Census Bureau | 2026-09-27 | `co-est2025-alldata.csv`, 2.1 MB | `4f5a499d851e` | county rate denominators (July 1 resident estimates, 2020–2024) |

From each FARS zip the pipeline reads four members (`accident.csv`, `vehicle.csv`, `person.csv`, `pbtype.csv`) in place; nothing is extracted or edited by hand. Download URLs are in `pipeline/sources.csv`.

**Access.** Direct HTTPS download from `static.nhtsa.gov` and `www2.census.gov`. No account, API key, registration, data-use agreement or fee. `python tools/download_sources.py` fetches the six files into `data/raw/` and verifies each against its pinned size and SHA-256; `python tools/download_sources.py --check` verifies what is already there. The pipeline's gate G1 repeats the hash check before every run.

**Licence and terms.** Both sources are works of the United States federal government and are in the public domain in the United States (17 U.S.C. § 105). Neither publisher restricts reuse; both ask to be cited, and the citations are in section 6. NHTSA and the Census Bureau do not endorse this project, and nothing here should be read as their analysis.

**What the files contain about people.** FARS has no names, addresses, licence numbers or vehicle identification numbers in the public files. It does carry, for each death, age, sex, the date, hour and coordinates of the crash, which together can point to one person when combined with news reports. The project therefore treats person-level rows as restricted although the source is public: see [`GOVERNANCE_AND_ETHICS.md`](GOVERNANCE_AND_ETHICS.md).

**Stability of the pins.** A publisher can replace a file at the same URL. NHTSA will do so for 2024 when the Final file is released. On 2026-12-06 the Census file was downloaded again by `tools/download_sources.py` and still matched its pin. If a download no longer matches, the script keeps it as `<name>.mismatch`, the pipeline refuses to run on it, and [`Week7_Pipeline_Shkirpan.md`](Week7_Pipeline_Shkirpan.md) §6.5 is the procedure for accepting a new release.

## 2. Data that was planned and is not used

| Source | Publisher, release | Status |
|---|---|---|
| Smart Location Database v3 / National Walkability Index | U.S. EPA, 2021 (public domain) | **Not downloaded, not loaded.** The proposal planned a block-group join for a walkability item. The join was not built; the item is removed from the scope of the final package in writing ([`HANDOFF.md`](HANDOFF.md), known issue 1). The `block_group` table and the pipeline stage exist and are empty; the walkability item reads `unknown` for every row and is excluded from the mining. |

## 3. Reference data used by the dashboard only

| Source | Publisher, release | Terms | Used for |
|---|---|---|---|
| Cartographic boundary file, counties, 1:5,000,000 (`cb_2023_us_county_5m`) | U.S. Census Bureau, 2023 | public domain | the outlines of Florida's 67 counties on the county map; the derived, simplified file and its provenance are in [`dashboard/geo/`](../dashboard/geo) |

The boundary file carries no attribute used in any number; it only draws shapes.

## 4. Reference documents (definitions, code lists, method)

| Document | Used for |
|---|---|
| NHTSA, *FARS Analytical User's Manual 1975–2024* and *FARS/CRSS Coding and Validation Manual* | the meaning and valid range of every FARS code; the CHECK lists in `sql/01_schema.sql` and the labels in `sql/07_seed_codes.sql` |
| NHTSA (2025), *2023 FARS/CRSS Pedestrian Bicyclist Crash Typing Manual*, DOT HS 813 694 | PBCAT crash groups and types (`pbcat_group`, `pbcat_type`) |
| Federal Highway Administration (2021), *Proven Safety Countermeasures*, FHWA-SA-21-071 | the eight countermeasure families of the dashboard's last view and of the report's Table 11 (names only; the mapping rules are this project's and are stated as such) |
| W3C (2018), *Web Content Accessibility Guidelines 2.1* | the accessibility requirements of the dashboard |
| Tan, Steinbach, Karpatne & Kumar (2019), *Introduction to Data Mining*, 2nd ed., Pearson | methods: data quality (ch. 2), association analysis and lift (ch. 5), avoiding false discoveries (ch. 10). Cited, not reproduced |
| Han, Pei & Yin (2000); Wilson (1927); Machado, Oliveira & Fernandes (2009) | FP-Growth; the score interval; the colour-vision-deficiency simulation in `tests/check_dashboard_spec.py` |

The federal documents are public domain. The textbook and the journal articles are copyrighted; they are cited for methods, and no text, table or figure from them is reproduced in this repository.

## 5. Software

Versions are the ones that produced the committed evidence ([`requirements.lock`](../requirements.lock); the cold-start test records the versions it ran with in [`evidence/final/cold_start/00_environment.log`](evidence/final/cold_start/00_environment.log)).

| Software | Version | Licence | Role |
|---|---|---|---|
| PostgreSQL | 16.15 (Windows); 16 in CI | PostgreSQL License | the database |
| Python | 3.14.3 (Windows); 3.11 in CI | PSF License | pipeline, experiment, tools |
| pandas / NumPy / SciPy | 3.0.6 / 2.4.4 / 1.17.1 | BSD 3-Clause | reading CSV, arrays, Spearman and normal quantiles |
| pandera | 0.34.1 | MIT | record-level validation (gate G4) |
| psycopg (with psycopg-binary) | 3.3.6 | LGPL 3.0 | PostgreSQL driver; used unmodified as a library |
| mlxtend | 0.25.0 | BSD 3-Clause | FP-Growth (Raschka, 2018) |
| matplotlib | 3.11.2 | Matplotlib licence (BSD-compatible) | the static report figures only |
| Markdown, tabulate | 3.11.2, ≥ 0.9 | BSD 3-Clause, MIT | Markdown → HTML for the PDFs; tables in `PROFILE.md` |
| Mermaid | — | MIT | the `.mmd` diagram sources (ER diagrams, pipeline, dashboard sequence) |
| Microsoft Edge or Google Chrome | current | proprietary, free of charge | prints the PDFs (`tools/md_to_pdf.py`) |
| GitHub Actions (`actions/checkout`, `setup-python`, `upload-artifact`, `postgres:16` image) | v4, v5, v4 | MIT; PostgreSQL License | continuous integration |

The dashboard page uses no third-party library, font or network resource: its HTML, CSS and JavaScript are in [`dashboard/src/`](../dashboard/src).

## 6. How to cite the data

- National Highway Traffic Safety Administration. (2026). *Fatality Analysis Reporting System (FARS): National CSV files 2020–2024* (2020–2023 Final files; 2024 Annual Report File). U.S. Department of Transportation. https://static.nhtsa.gov/nhtsa/downloads/FARS/
- U.S. Census Bureau. (2026). *County population totals and components of change: 2020–2025 (Vintage 2025)*. https://www.census.gov/data/tables/time-series/demo/popest/2020s-counties-total.html
- U.S. Census Bureau. (2024). *Cartographic boundary files: counties, 2023, 1:5,000,000*. https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html

The full reference list of the project is in the final report ([`Final_Technical_Report_Shkirpan.md`](Final_Technical_Report_Shkirpan.md), References).

## 7. Figures, code and text in this repository

- **Figures.** Every diagram and chart in the repository was made for this project: the ER, pipeline and dashboard-sequence diagrams from the Mermaid sources in `docs/*.mmd`; the report figures by [`analysis/report_figures.py`](../analysis/report_figures.py) from the committed evidence files; the dashboard charts by [`dashboard/build_dashboard.py`](../dashboard/build_dashboard.py). No figure is copied from another publication. Each figure caption names the file its numbers come from.
- **Colour palette.** The hex values in [`dashboard/palette_roles.csv`](../dashboard/palette_roles.csv) come from a reference chart palette supplied by the data-visualization method of the AI assistant used in the project; `tests/check_dashboard_spec.py` recomputes its contrast ratios and colour-vision separation from the hex values.
- **Synthetic data.** Every record under `tests/`, `samples/` and behind `docs/evidence/*_synthetic/` is generated by [`tools/make_synthetic_raw.py`](../tools/make_synthetic_raw.py) or written by hand to follow the FARS code lists. None is copied from a FARS case.
- **AI assistance.** Claude (Anthropic), an AI assistant, helped draft code, tests, documentation wording and the assembly of the documents, as each weekly document and the final report state in their "Sources and AI assistance" sections. The question, scope, sources, business rules, experiment design and decisions are the author's; the author reviewed the generated material and is responsible for the content. Commits made with the assistant name it as author or co-author in the Git history.
- **This repository's own licence.** The code and documents are the author's coursework. No open-source licence file has been added, so default copyright applies; the data sources above keep their own (public-domain) status. See [`HANDOFF.md`](HANDOFF.md), known issue 6.
