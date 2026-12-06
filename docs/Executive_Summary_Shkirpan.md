# Built for Cars, Deadly for Walkers

**Executive summary: the roadway conditions behind Florida's pedestrian deaths, 2020–2024**

Yelysei Shkirpan · Capstone Project, B.S. Data Science · Eastern Florida State College · December 6, 2026 · https://github.com/Sor1na/florida-pedestrian-patterns

**The problem.** From 2020 through 2024, 3,736 pedestrians were killed in Florida crashes; 3,053 of them on urban roads that are not freeways. Safety planners at FDOT and at Florida's metropolitan planning organizations fund countermeasures by road type and county. Tables of one condition at a time tell them that half of the deaths are on principal arterials and that most happen in the dark. They do not tell them which conditions occur *together*, or where.

**The question.** Which combinations of road class, posted speed, lighting, crossing location and time of day most often characterize these deaths, and which counties concentrate them?

**What was built.** A PostgreSQL database that stores every death as published by NHTSA (16 tables, 56 constraint tests). A pipeline with six validation gates that loads five FARS years and the Census estimates in about 25 seconds and can be rerun or interrupted safely. A pre-registered experiment that mines combinations on 2020–2023 and tests them once on 2024, a year the method never saw. A dashboard of nine views for the planner.

**What was found.**

| | |
|---|---|
| The combinations hold | Twenty combinations named from 2020–2023 predicted their shares of 2024 deaths to within **0.82 percentage points** on average (95% interval 0.66–1.52). Assuming the five conditions are unrelated missed by 2.57 (2.04–3.24). **Seventeen of twenty** recurred. |
| It is not chance | When each condition is shuffled on its own, no such list appears (p = 0.002, 500 shuffles). |
| The largest | Lighted principal arterials posted 45–50 mph, at night: 8.6% of deaths in 2020–2023, 8.0% in 2024. |
| The strongest roadway associations | Local roads posted 30 mph or less (4.8 times the share expected if the conditions were unrelated), and principal arterials posted 55 mph or more, dark and unlit, away from intersections (4.6 times). |
| **Where differs** | In the five most populous counties the combinations on principal arterials posted 55 mph or more are **1–3%** of deaths; in the other 62 counties **5–9%**. The lighted 45–50 mph arterial at night is the reverse: 9.4% against 6.9%. |

![The twenty combinations: predicted share, observed 2024 share with its interval, and the independence baseline](figures/week13/fig5_patterns_predicted_vs_2024.png)

**What it means for a planner.** Use the list to screen corridor types, and read it by county group before quoting it: in the large counties start with lighted 45–50 mph arterials at night; elsewhere, with unlit roads at 55 mph or more. The report links each combination to candidate FHWA countermeasure families as a checklist for site review.

**What it does not mean.** These are shares of deaths, not risk per pedestrian: FARS has no count of people walking. The design is descriptive and estimates no effect of any countermeasure. The test year is one provisional file that NHTSA will revise. Counties with fewer than 20 deaths are not ranked. The planned walkability measure was not built.

**Why it can be trusted, and checked.** Inputs are pinned by SHA-256; the experiment's settings and parameters were committed before the test year was read; person-level rows never leave the local database. On December 6, 2026 a fresh clone in a new environment rebuilt the database, the load, the experiment and the dashboard, and every reproduced result table was identical to the committed one. A scan of the whole Git history found no credential and no restricted data.

**Where to go next.** The full report is `docs/Final_Technical_Report_Shkirpan.pdf`; the dashboard is `dashboard/index.html`; every deliverable and its evidence is listed in `docs/DELIVERABLES.md`.

<!-- md2pdf-css: thead { display: none; } body { font-size: 8.6pt; line-height: 1.33; } h1 { font-size: 17pt; } img { max-height: 66mm; display: block; margin: 0 auto; } table { font-size: 8pt; } td, th { word-break: normal; overflow-wrap: break-word; } p { margin-bottom: 0.55em; } -->
