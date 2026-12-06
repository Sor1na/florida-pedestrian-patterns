# dashboard/ — the built dashboard and its Week 12 specification

## The built dashboard

`index.html` is the dashboard: one self-contained file (CSS, JavaScript, data and county map inlined; no fonts, scripts or images from the network; a Content-Security-Policy forbids any connection). Open it in a browser straight from disk (`file://`); no server is needed. It implements the nine views of the Week 12 design in order (C1–C3 context, F1–F4 finding, A1–A2 action) with the filter row, the limitation blocks beside each view, "view as table" and a CSV download on every view, and the page state (list, sort, county, rule mode, highlighted combination) kept in the address after `#`, so a view can be linked from a memo.

**Rebuild** (needs the loaded database; reads aggregates only):

```
python dashboard/build_dashboard.py                      # PG* variables; e.g. PGDATABASE=ped_real
python tests/check_dashboard_build.py                    # checks the build against the design and docs/evidence/week11
```

The synthetic build that CI can run without real data (database from `python pipeline/run_scenarios.py --synthetic`):

```
PGDATABASE=ped_safety_week7 python dashboard/build_dashboard.py --profile db \
    --evidence-dir docs/evidence/week11_synthetic --out data/interim/dashboard_synthetic
python tests/check_dashboard_build.py --dir data/interim/dashboard_synthetic --evidence-dir docs/evidence/week11_synthetic
```

| Path | What it is |
|---|---|
| `build_dashboard.py` | the build: reads the database and the evidence, writes `index.html`, `data/*.csv` and the manifest |
| `src/template.html`, `src/style.css`, `src/app.js` | the page source the build inlines (edit these, not `index.html`) |
| `geo/fl_counties.json` | 67 county outlines, projected and simplified from the Census cartographic boundary file (`geo/README.md`; made by `tools/make_county_geo.py`) |
| `data/c1_deaths_by_year.csv` | C1: deaths per year, all and in scope, and the out-of-scope classes (rural, interstate or freeway, not coded) |
| `data/c2_county_rates.csv` | C2: the 67 counties with deaths, person-years, rate, unstable flag, map class and its range, county group |
| `data/c3_single_conditions.csv` | C3: in-scope deaths of the fit years per value of each of the five conditions, unknowns included |
| `data/f1_patterns.csv` | F1: both pre-registered lists with fit and 2024 counts, shares, lifts, Wilson intervals, flags and the highest-confidence rule |
| `data/f2_trust.csv` | F2: mean errors, replication, Spearman, coverage with their intervals; the permutation check |
| `data/f3_stability.csv` | F3: each combination's share, count, denominator and lift per year; in-all-fit-years flag; the year it owes its place to |
| `data/f4_county_groups.csv` | F4: 2024 share, count and lift in the five most populous counties and the other 62 |
| `data/a1_county_by_pattern.csv` | A1 and A2: deaths 2020–2024 carrying each combination, per county, per county group and statewide (67 × 20 and totals, both lists); share and Wilson interval blank below 20 in-scope deaths |
| `data/a2_countermeasures.csv` | A2: the countermeasure matrix rows of each list with the statewide share |
| `data/build_manifest.json` | build time, git commit, database, evidence directory, SHA-256 of every input and output, row counts, and which texts equal the design's wording |

Row 1 of every CSV names the columns and row 2 gives their units (skip it when loading, e.g. `pandas.read_csv(f, skiprows=[1])`). Shares are proportions with six decimals.

**Inputs.** Database views `v_county_rate` and `v_dash_pattern_county` and two GROUP BY counts on `v_ped_transactions` (in-scope deaths per year; fit-year deaths per value of each condition); no case number, person number, coordinate or person attribute is read. All deaths per year come from `docs/profile/02_unit_of_observation.csv` (or, with `--profile db`, from a GROUP BY count over `pedestrian` joined to `crash`). The evidence comes from `--evidence-dir` (default `docs/evidence/week11`). The build stops if the database and the evidence disagree (yearly in-scope counts, the 2,531 / 522 denominators, every statewide pattern count = fit + test count). Every number in a title, alternative text, annotation, limitation block or stat tile is computed from these inputs in the wording of the design; where the data do not support the design's wording the data win, and `text_equals_design` in the manifest lists which texts differ.

**Reproducible.** The same inputs give byte-identical `index.html` and CSV files; only `built_at` in the manifest changes. The date printed on the page is the build day (`--build-date` or `SOURCE_DATE_EPOCH` fixes it).

**What the page deliberately does not offer** (design §4): no year filter, no support or lift slider, no re-mining (both lists are the pre-registered ones), no filter on age, sex or alcohol, no street or corridor names, no rows that describe one death, and no ranking of a rate or share built on fewer than 20 deaths.

## The specification

The design of the dashboard is written in [`docs/Week12_Dashboard_Design_Shkirpan.md`](../docs/Week12_Dashboard_Design_Shkirpan.md). The files here are its machine-readable counterpart, so that the build in Week 13 can be checked against the design instead of against memory, and so that CI fails when the two drift apart:

```
python tests/check_dashboard_spec.py                        # 272 checks, standard library only, no database
python tests/check_dashboard_spec.py --write-countermeasures  # regenerate countermeasures.csv from the rules below
```

| File | One row is… | Used for |
|---|---|---|
| `views.csv` | one view of the dashboard (C1–C3 context, F1–F4 finding, A1–A2 action) with its stage, display order, core/cut-first status, audience tasks, title, question, comparison type, chart form, source fields, comparison, annotation text, the uncertainty element drawn beside it, the limitation blocks placed beside it, the controls that scope it, and its alternative text | design §2–3, §6.5; completion criteria 1–5 |
| `limitations.csv` | one limitation block (L1–L9): the text as it goes on the page (at most 40 words) and the views it sits beside | design §5.5; completion criterion 4 |
| `palette.csv` | one color pair: foreground, background, the WCAG 2 contrast it must reach (4.5:1 text, 3:1 marks, 2:1 the light end of an ordinal ramp), the ratio the design quotes, and, where the pair does not reach it on its own, the mitigation the design gives it | design §6.2; completion criterion 5 |
| `palette_roles.csv` | one color role (series, context gray, map ramp step, heat-table ramp step, ink, surface) with its hex; the script checks the series colors' OKLCH lightness and chroma, their separation under simulated protanopia and deuteranopia (Machado, Oliveira & Fernandes, 2009) and under normal vision, and that each ramp is one hue, monotone in lightness, with a light end that clears the surface | design §6.1; completion criterion 5 |
| `countermeasures.csv` | one roadway pattern of either pre-registered list (the 18 of the primary top-20 that contain a road-class, speed or crossing item, plus the 2 that appear only on the roadway top-20; 20 rows) with its rank on each list, against the eight FHWA proven-countermeasure families of view A2; 1 = the family addresses one of the pattern's conditions | design §3.2 A2 |

**Source-field syntax in `views.csv`.** `v_county_rate.deaths_all` is a column of a view in `sql/04_views.sql`; `crash.rur_urb` a column of a table in `sql/01_schema.sql`; `patterns_topk.csv:obs_support` a column of a CSV under `docs/evidence/week11/`, `docs/profile/` or `dashboard/`; `results_summary.json:results.top_20.mae_pp_candidate` a key path in the Week 11 summary. The check script resolves every reference, so a view cannot name a field that does not exist. No field is person-level: the dashboard role reads aggregates only (`sql/05_roles.sql`, constraint tests E1–E6).

## The eight mapping rules behind `countermeasures.csv`

The matrix is a draft for the Week 13 planner walk-through, not a finding of the mining: it says which proven-countermeasure families are *designed for* the conditions in a pattern, and nothing about what any of them would change here (design §3.2 A2, limitation blocks L1 and L2). The rules are applied by `families_for()` in `tests/check_dashboard_spec.py`; a change to the rules changes the code and the matrix together.

| Family (FHWA proven safety countermeasure) | Marked when the pattern contains… |
|---|---|
| Lighting | `light = dark, not lighted` |
| Crosswalk Visibility Enhancements | any crossing-location item (at intersection, intersection-related, not at intersection), or `road_class = local road`, or `speed_bin = 30 mph or less` |
| Pedestrian Hybrid Beacons / Rectangular Rapid Flashing Beacons | `crossing_location = not at intersection`; or an arterial (principal or minor) or a 35–50 mph speed item with no crossing-location item (uncontrolled crossings likely) |
| Medians and Pedestrian Refuge Islands | an arterial or a 45 mph-or-more speed item, and no intersection item |
| Road Diets (roadway reconfiguration) | an arterial with a 35–40 or 45–50 mph speed item |
| Appropriate Speed Limits for All Road Users / Speed Safety Cameras | `speed_bin` of 45–50 mph or 55 mph or more |
| Leading Pedestrian Interval | `crossing_location` at intersection or intersection-related |
| Walkways | `road_class` local road or collector, or `speed_bin = 30 mph or less` |

Time-of-day items map to no family (they inform when enforcement runs, not what is built), and "dark, lighted" does not mark Lighting, since lighting is present; the engineer's site review decides whether its level or uniformity is adequate.

Source for the families: Federal Highway Administration, *Proven Safety Countermeasures*, https://highways.dot.gov/safety/proven-safety-countermeasures.
