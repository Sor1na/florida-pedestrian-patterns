#!/usr/bin/env python3
"""Build the Week 13 dashboard: one self-contained HTML page and the aggregate tables behind it.

Implements the design in docs/Week12_Dashboard_Design_Shkirpan.md (views C1-C3, F1-F4,
A1-A2; machine-readable twin in dashboard/views.csv and dashboard/limitations.csv).

    python dashboard/build_dashboard.py                       # PG* variables, writes dashboard/
    python dashboard/build_dashboard.py --dsn "dbname=ped_real" --out dashboard
    python dashboard/build_dashboard.py --profile db --evidence-dir docs/evidence/week11_synthetic \
        --out data/interim/dashboard_synthetic                 # synthetic build (CI)

Inputs, aggregates only:
  database   v_county_rate (67 rows), v_dash_pattern_county (counts per county and
             five-item cell), and two GROUP BY queries on v_ped_transactions: in-scope
             deaths per year, and in-scope deaths of the fit years per value of each of
             the five item variables. No query selects a case number, a person number,
             a coordinate or a person attribute, and no output row describes one death.
             With --profile db a third GROUP BY query counts all pedestrian deaths per
             year by scope class (pedestrian joined to crash, the C1 source fields of
             the design); by default those yearly counts come from the Week 6 profile.
  evidence   --evidence-dir (default docs/evidence/week11): patterns_topk*.csv,
             patterns_rules*.csv, stability_by_year*.csv, subgroup_county*.csv,
             sensitivity_alcohol.csv, unknown_share_by_year.csv, permutation_summary.csv,
             results_summary.json
  profile    --profile (default docs/profile/02_unit_of_observation.csv): all deaths
             per year and the out-of-scope classes (rural, freeway, not coded)
  spec       dashboard/views.csv, dashboard/limitations.csv, dashboard/palette_roles.csv,
             dashboard/countermeasures.csv
  map        dashboard/geo/fl_counties.json (see dashboard/geo/README.md)
  page       dashboard/src/template.html, style.css, app.js (inlined by this script)

Outputs in --out (default dashboard/):
  index.html                  the page; CSS, JS, data and map inlined; no network requests
  data/*.csv                  the aggregate table behind each view (row 1 column names,
                              row 2 units); the page embeds these exact files
  data/build_manifest.json    build time, git commit, database, inputs and outputs with SHA-256

Every number in a title, an alternative text, an annotation, a limitation block or a
stat tile is computed here from the inputs, in the wording of the design. The build
stops when the database and the evidence disagree (per-year in-scope counts, the fit
and test denominators, every statewide pattern count). Apart from the manifest the
output is deterministic: the same inputs give byte-identical files (the page shows the
build date, which --build-date or SOURCE_DATE_EPOCH fixes).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "dashboard"
SRC = DASH / "src"
ITEM_VARS = ["road_class", "speed_bin", "light", "crossing_location", "time_of_day"]
LISTS = ["primary", "roadway"]
UNSTABLE_BELOW = 20                      # proposal section 9; design L7
Z95 = 1.959963984540054                  # normal quantile 0.975 (Wilson interval, as analysis/experiment.py)
PERSON_LEVEL = {"st_case", "per_no", "veh_no", "latitude", "longitud", "age", "sex", "tway_id",
                "drinking", "inj_sev", "str_veh", "geoid10"}

# --------------------------------------------------------------- formatting
def fx(x: float, d: int) -> str:
    """Round half up on the shortest decimal representation (the same rule as fx() in app.js)."""
    q = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    s = format(q, "f")
    return "0" + s[2:] if s.startswith("-0") and set(s[2:].replace(".", "")) <= {"0"} else s


def pct(x: float, d: int = 1) -> str:
    return fx(x * 100, d) + "%"


def num(n: int) -> str:
    return f"{int(n):,}"


ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def words(n: int) -> str:
    n = int(n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    return num(n)


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def join_and(parts: list[str]) -> str:
    parts = list(parts)
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


FRACTIONS = [(0.1, "one in ten"), (0.2, "one in five"), (0.25, "one in four"), (0.3, "three in ten"),
             (1 / 3, "one in three"), (0.4, "two in five"), (0.5, "half"), (0.6, "three in five"),
             (2 / 3, "two in three"), (0.7, "seven in ten"), (0.75, "three in four"), (0.8, "four in five"),
             (0.9, "nine in ten")]


def fraction_words(share: float) -> str:
    return min(FRACTIONS, key=lambda f: (abs(f[0] - share), f[0]))[1]


def times_words(ratio: float) -> str:
    r = int(Decimal(repr(ratio)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {2: "twice as close", 3: "three times closer", 4: "four times closer", 5: "five times closer"}.get(
        r, f"{fx(ratio, 1)} times closer")


# ------------------------------------------------------------------ labels
VALUE_LABEL = {
    "35-40 mph": "35–40 mph", "45-50 mph": "45–50 mph",
    "not at intersection": "not at an intersection", "at intersection": "at an intersection",
    "morning (6-9)": "morning (6–9 h)", "midday (10-15)": "midday (10–15 h)", "evening (16-19)": "evening (16–19 h)",
    "night (20-23)": "night (20–23 h)", "late night (0-5)": "late night (0–5 h)",
}
SHORT_LABEL = {"dark, lighted": "dark and lighted", "dark, not lighted": "dark and not lighted",
               "morning (6-9)": "morning", "midday (10-15)": "midday", "evening (16-19)": "evening",
               "night (20-23)": "night", "late night (0-5)": "late night"}
VAR_LABEL = {"road_class": "road class", "speed_bin": "posted speed", "light": "lighting",
             "crossing_location": "crossing location", "time_of_day": "time of day"}
NATURAL_ORDER = {      # ordinal variables keep their order; nominal ones are ranked by count
    "speed_bin": ["30 mph or less", "35-40 mph", "45-50 mph", "55 mph or more", "no statutory limit"],
    "time_of_day": ["late night (0-5)", "morning (6-9)", "midday (10-15)", "evening (16-19)", "night (20-23)"],
}
CROSSING_PHRASE = {"not at intersection": "away from an intersection", "at intersection": "at an intersection",
                   "intersection-related": "near an intersection", "non-trafficway": "off the trafficway"}
TIME_PHRASE = {"night (20-23)": "at night", "late night (0-5)": "late at night", "midday (10-15)": "at midday",
               "morning (6-9)": "in the morning", "evening (16-19)": "in the evening"}
LIGHT_ADJ = {"dark, lighted": "lighted", "dark, not lighted": "unlit", "dark, lighting unknown": "dark"}
LIGHT_SUFFIX = {"daylight": "in daylight", "dawn or dusk": "at dawn or dusk"}
SPEED_ADJ = {"30 mph or less": "30 mph-or-less", "35-40 mph": "35–40 mph", "45-50 mph": "45–50 mph",
             "55 mph or more": "55 mph-plus", "no statutory limit": "no-limit"}
HIGH_SPEED_ARTERIAL = {"road_class": "principal arterial", "speed_bin": "55 mph or more"}   # design F4, L4


def vlabel(v: str) -> str:
    return VALUE_LABEL.get(v, v)


def parse_itemset(itemset: str) -> list[tuple[str, str]]:
    out = []
    for part in itemset.split(" & "):
        var, value = part.split("=", 1)
        out.append((var.strip(), value.strip()))
    return out


def combo_label(items) -> str:
    return " · ".join(vlabel(v) for _, v in items)


def noun_phrase(items) -> str:
    d = dict(items)
    adj = [LIGHT_ADJ[d["light"]]] if d.get("light") in LIGHT_ADJ else []
    if "speed_bin" in d:
        adj.append(SPEED_ADJ.get(d["speed_bin"], vlabel(d["speed_bin"])))
    noun = d.get("road_class", "road")
    suffix = []
    if "crossing_location" in d:
        suffix.append(CROSSING_PHRASE.get(d["crossing_location"], vlabel(d["crossing_location"])))
    if d.get("light") in LIGHT_SUFFIX:
        suffix.append(LIGHT_SUFFIX[d["light"]])
    if "time_of_day" in d:
        suffix.append(TIME_PHRASE.get(d["time_of_day"], vlabel(d["time_of_day"])))
    return " ".join(["the"] + adj + [noun] + suffix)


# ---------------------------------------------------------------- helpers
def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def truthy(v) -> bool:
    return str(v).strip().lower() in {"true", "t", "1", "yes"}


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def half_up(x: float) -> int:
    return int(Decimal(repr(float(x))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


class BuildError(SystemExit):
    pass


def fail(msg: str):
    raise BuildError(f"build stopped: {msg}")


def git_commit() -> tuple[str | None, bool]:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                    capture_output=True, text=True).stdout.strip())
        return sha, dirty
    except (OSError, subprocess.CalledProcessError):
        return None, False


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


# ---------------------------------------------------------------- database
def conninfo(args) -> str:
    if args.dsn:
        return args.dsn
    return "" if os.environ.get("PGDATABASE") else "dbname=ped_safety"


def read_database(args, last_fit_year: int) -> dict:
    import psycopg
    with psycopg.connect(conninfo(args)) as conn:
        dbname = conn.info.dbname
        counties = conn.execute(
            "SELECT county_fips, county_name, deaths_all, deaths_in_scope, person_years, rate_per_100k_per_year, unstable_rate "
            "FROM v_county_rate ORDER BY county_fips").fetchall()
        cells = conn.execute(
            "SELECT county_fips, road_class, speed_bin, light, crossing_location, time_of_day, deaths "
            "FROM v_dash_pattern_county ORDER BY county_fips, road_class, speed_bin, light, crossing_location, time_of_day"
        ).fetchall()
        per_year = conn.execute("SELECT year, count(*) FROM v_ped_transactions GROUP BY year ORDER BY year").fetchall()
        items = conn.execute(
            "SELECT road_class, speed_bin, light, crossing_location, time_of_day, count(*) FROM v_ped_transactions "
            "WHERE year <= %s GROUP BY GROUPING SETS ((road_class), (speed_bin), (light), (crossing_location), (time_of_day))",
            (last_fit_year,)).fetchall()
        scope = None
        if args.profile == "db":
            scope = conn.execute(
                "SELECT p.year, count(*), "
                "count(*) FILTER (WHERE c.rur_urb = 2 AND c.func_sys NOT IN (1, 2)), "
                "count(*) FILTER (WHERE c.rur_urb = 1), "
                "count(*) FILTER (WHERE c.rur_urb = 2 AND c.func_sys IN (1, 2)) "
                "FROM pedestrian p JOIN crash c ON c.year = p.year AND c.st_case = p.st_case "
                "GROUP BY p.year ORDER BY p.year").fetchall()
    item_counts: dict[str, dict[str, int]] = {v: {} for v in ITEM_VARS}
    for row in items:
        for i, var in enumerate(ITEM_VARS):
            if row[i] is not None:
                item_counts[var][row[i]] = int(row[5])
    return {
        "database": dbname,
        "counties": [dict(fips=f"{int(r[0]):03d}", name=r[1], deaths_all=int(r[2]), deaths_in_scope=int(r[3]),
                          person_years=int(r[4]), rate=float(r[5]), unstable=bool(r[6])) for r in counties],
        "cells": [dict(fips=f"{int(r[0]):03d}", items=dict(zip(ITEM_VARS, r[1:6])), deaths=int(r[6])) for r in cells],
        "per_year": {int(y): int(n) for y, n in per_year},
        "item_counts": item_counts,
        "scope": None if scope is None else {int(r[0]): dict(all=int(r[1]), in_scope=int(r[2]), rural=int(r[3]),
                                                            freeway=int(r[4]), not_coded=int(r[1]) - int(r[2]) - int(r[3]) - int(r[4]))
                                             for r in scope},
    }


# --------------------------------------------------------------- the build
class Build:
    def __init__(self, args):
        self.args = args
        self.ev = Path(args.evidence_dir).resolve()
        self.out = Path(args.out).resolve()
        self.inputs: list[Path] = []

    def ev_csv(self, name: str) -> list[dict[str, str]]:
        p = self.ev / name
        if not p.exists():
            fail(f"evidence file missing: {p}")
        self.inputs.append(p)
        return read_csv(p)

    def spec_csv(self, name: str) -> list[dict[str, str]]:
        p = DASH / name
        self.inputs.append(p)
        return read_csv(p)

    # .............................................................. load
    def load(self):
        p = self.ev / "results_summary.json"
        self.inputs.append(p)
        self.summary = json.loads(p.read_text(encoding="utf-8"))
        split = self.summary["split"]
        self.fit_years = [int(y) for y in split["final_fit_years"]]
        self.test_year = int(split["test_year"])
        self.years = self.fit_years + [self.test_year]
        lp = self.summary["locked_params"]
        self.floor, self.min_lift, self.k = float(lp["min_support"]), float(lp["min_lift"]), int(lp["top_k"])
        self.n_fit, self.n_test = int(self.summary["n_fit_rows"]), int(self.summary["n_test_rows"])

        self.db = read_database(self.args, max(self.fit_years))
        self.topk = {"primary": self.ev_csv("patterns_topk.csv"), "roadway": self.ev_csv("patterns_topk_roadway.csv")}
        self.rules = {"primary": self.ev_csv("patterns_rules.csv"), "roadway": self.ev_csv("patterns_rules_roadway.csv")}
        self.stab = {"primary": self.ev_csv("stability_by_year.csv"), "roadway": self.ev_csv("stability_by_year_roadway.csv")}
        self.sub = {"primary": self.ev_csv("subgroup_county.csv"), "roadway": self.ev_csv("subgroup_county_roadway.csv")}
        self.alcohol = self.ev_csv("sensitivity_alcohol.csv")
        self.unknown = self.ev_csv("unknown_share_by_year.csv")
        self.perm = self.ev_csv("permutation_summary.csv")
        self.views = self.spec_csv("views.csv")
        self.lims = self.spec_csv("limitations.csv")
        self.roles = self.spec_csv("palette_roles.csv")
        self.matrix = self.spec_csv("countermeasures.csv")
        gp = DASH / "geo" / "fl_counties.json"
        self.inputs.append(gp)
        self.geo = json.loads(gp.read_text(encoding="utf-8"))

        if self.args.profile == "db":
            self.scope = self.db["scope"]
            self.scope_source = "database (pedestrian joined to crash, counts per year)"
        else:
            pp = Path(self.args.profile).resolve()
            self.inputs.append(pp)
            self.scope = {}
            for r in read_csv(pp):
                if r["year"].isdigit():
                    allv = int(r["fl_pedestrian_fatalities"])
                    ins = int(r["ped_fatalities_urban_nonfreeway_subset"])
                    rural, fwy = int(r["ped_fatalities_rural"]), int(r["ped_fatalities_urban_freeway"])
                    self.scope[int(r["year"])] = dict(all=allv, in_scope=ins, rural=rural, freeway=fwy,
                                                      not_coded=allv - ins - rural - fwy)
            self.scope_source = rel(pp)

    # ....................................................... consistency
    def reconcile(self):
        db = self.db
        for y in self.years:
            if y not in db["per_year"]:
                fail(f"no in-scope deaths for {y} in v_ped_transactions")
            if y not in self.scope:
                fail(f"no all-deaths count for {y} in {self.scope_source}")
            if self.scope[y]["in_scope"] != db["per_year"][y]:
                fail(f"{y}: {self.scope_source} has {self.scope[y]['in_scope']} in-scope deaths, "
                     f"v_ped_transactions has {db['per_year'][y]}")
        tot_all = sum(c["deaths_all"] for c in db["counties"])
        if tot_all != sum(self.scope[y]["all"] for y in self.years):
            fail(f"v_county_rate holds {tot_all} deaths, {self.scope_source} {sum(self.scope[y]['all'] for y in self.years)}")
        if sum(c["deaths_in_scope"] for c in db["counties"]) != sum(db["per_year"].values()):
            fail("v_county_rate in-scope total differs from v_ped_transactions")
        if sum(db["per_year"][y] for y in self.fit_years) != self.n_fit:
            fail(f"evidence n_fit_rows {self.n_fit} differs from the database fit-year count")
        if db["per_year"][self.test_year] != self.n_test:
            fail(f"evidence n_test_rows {self.n_test} differs from the database {self.test_year} count")
        if sum(sum(v.values()) for v in [db["item_counts"]["road_class"]]) != self.n_fit:
            fail("item counts do not add up to the fit-year deaths")
        if len(db["counties"]) != 67 or set(c["fips"] for c in db["counties"]) != set(self.geo["counties"]):
            fail("v_county_rate counties and the map counties differ")

    # .......................................................... patterns
    def patterns(self):
        self.pat: dict[str, list[dict]] = {}
        for lst in LISTS:
            rules = {}
            for r in sorted(self.rules[lst], key=lambda r: (-float(r["confidence"]), -float(r["rule_lift"]),
                                                             r["antecedent"], r["consequent"])):
                rules.setdefault(r["itemset"], r)
            stab = {r["itemset"]: r for r in self.stab[lst]}
            rows = []
            for t in self.topk[lst]:
                items = parse_itemset(t["itemset"])
                for k, (lo, hi) in [(int(t["obs_count"]), (float(t["obs_wilson_low"]), float(t["obs_wilson_high"])))]:
                    wl, wh = wilson(k, self.n_test)
                    if abs(wl - lo) > 2e-6 or abs(wh - hi) > 2e-6:
                        fail(f"Wilson interval of {lst} #{t['rank']} does not reproduce the evidence")
                rule = rules.get(t["itemset"])
                rows.append(dict(
                    list=lst, rank=int(t["rank"]), itemset=t["itemset"], items=items, length=int(t["length"]),
                    fit_count=int(t["fit_count"]), fit_support=float(t["fit_support"]), fit_lift=float(t["fit_lift"]),
                    obs_count=int(t["obs_count"]), obs_support=float(t["obs_support"]), obs_lift=float(t["obs_lift"]),
                    wl=float(t["obs_wilson_low"]), wh=float(t["obs_wilson_high"]),
                    replicated=truthy(t["replicated"]), by_construction=truthy(t["expected_by_construction"]),
                    rule=rule, stab=stab.get(t["itemset"])))
            if len(rows) != self.k:
                fail(f"{lst} list has {len(rows)} patterns, locked top_k is {self.k}")
            self.pat[lst] = rows

    # ............................................................ counties
    def county_counts(self):
        db = self.db
        by_py = sorted(db["counties"], key=lambda c: (-c["person_years"], int(c["fips"])))
        self.big5 = [c["fips"] for c in by_py[:5]]
        self.cty = {c["fips"]: c for c in db["counties"]}
        n_other = len(db["counties"]) - 5
        self.areas = [("state", "Statewide (all 67 counties)"), ("big5", "The five most populous counties"),
                      ("other", f"The other {n_other} counties")] + \
                     [(c["fips"], c["name"] + " County") for c in sorted(db["counties"], key=lambda c: c["name"])]
        self.area_fips = {"state": set(self.cty), "big5": set(self.big5), "other": set(self.cty) - set(self.big5)}
        for f in self.cty:
            self.area_fips[f] = {f}
        # pattern counts per county
        self.pcount: dict[str, dict[str, list[int]]] = {}
        for lst in LISTS:
            per = {f: [0] * len(self.pat[lst]) for f in self.cty}
            for cell in db["cells"]:
                for i, p in enumerate(self.pat[lst]):
                    if all(cell["items"].get(var) == val for var, val in p["items"]):
                        per[cell["fips"]][i] += cell["deaths"]
            self.pcount[lst] = per
            for i, p in enumerate(self.pat[lst]):
                state = sum(per[f][i] for f in per)
                if state != p["fit_count"] + p["obs_count"]:
                    fail(f"{lst} #{p['rank']}: v_dash_pattern_county gives {state} deaths, evidence "
                         f"{p['fit_count']} + {p['obs_count']}")
        # sub-group evidence must use the same five counties' 2024 size
        big = [r for r in self.sub["primary"] if r["group"] == "five most populous"]
        self.n_big24 = int(big[0]["n_rows"])
        self.n_other24 = int([r for r in self.sub["primary"] if r["group"] != "five most populous"][0]["n_rows"])
        if self.n_big24 + self.n_other24 != self.n_test:
            fail("subgroup_county.csv group sizes do not add up to the test year")

    def area_stats(self, area: str) -> dict:
        fs = self.area_fips[area]
        cs = [self.cty[f] for f in fs]
        d_all = sum(c["deaths_all"] for c in cs)
        py = sum(c["person_years"] for c in cs)
        rate = float(fx(100000 * d_all / py, 2)) if len(cs) > 1 else cs[0]["rate"]
        return dict(deaths_all=d_all, deaths_in_scope=sum(c["deaths_in_scope"] for c in cs), person_years=py,
                    rate=rate, unstable=d_all < UNSTABLE_BELOW)

    # ................................................................ CSVs
    def tables(self):
        T: dict[str, tuple[list[str], list[str], list[list]]] = {}
        y0, y1 = self.years[0], self.years[-1]
        f0, f1 = self.fit_years[0], self.fit_years[-1]
        # C1
        rows = []
        for y in self.years:
            s = self.scope[y]
            rows.append([y, "Annual Report File (provisional)" if y == self.test_year else "Final", s["all"], s["in_scope"],
                         s["all"] - s["in_scope"], s["rural"], s["freeway"], s["not_coded"],
                         "yes" if y == self.test_year else "no"])
        T["c1_deaths_by_year.csv"] = (
            ["year", "fars_release", "deaths_all", "deaths_in_scope", "deaths_out_of_scope", "rural", "interstate_or_freeway",
             "urban_rural_not_coded", "provisional"],
            ["calendar year", "text", "count of pedestrian deaths", "count, urban non-freeway", "count", "count, rural roads",
             "count, urban interstates and freeways", "count, urban/rural status not coded", "yes/no"], rows)
        # C2
        rates = sorted(c["rate"] for c in self.db["counties"])
        import numpy as np
        breaks = [float(fx(float(b), 2)) for b in np.quantile(rates, [0.2, 0.4, 0.6, 0.8])]
        self.breaks = breaks
        cls = {f: 1 + sum(c["rate"] > b for b in breaks) for f, c in self.cty.items()}
        self.cls = cls
        rng = {k: (min(c["rate"] for f, c in self.cty.items() if cls[f] == k),
                   max(c["rate"] for f, c in self.cty.items() if cls[f] == k)) for k in range(1, 6) if k in cls.values()}
        self.class_range = rng
        rows = []
        for c in sorted(self.db["counties"], key=lambda c: (-c["deaths_all"], c["name"])):
            k = cls[c["fips"]]
            rows.append([c["fips"], c["name"], "five most populous" if c["fips"] in self.big5 else "other counties",
                         c["deaths_all"], c["deaths_in_scope"], c["person_years"], fx(c["rate"], 2),
                         "yes" if c["unstable"] else "no", k, fx(rng[k][0], 2), fx(rng[k][1], 2)])
        T["c2_county_rates.csv"] = (
            ["county_fips", "county_name", "county_group", "deaths_all", "deaths_in_scope", "person_years",
             "rate_per_100k_per_year", "unstable_rate", "rate_class", "class_rate_min", "class_rate_max"],
            ["FIPS county code (state 12)", "text", "five most populous by person-years / other counties",
             f"count of pedestrian deaths {y0}-{y1}, all roads", f"count {y0}-{y1}, urban non-freeway",
             f"sum of July 1 resident estimates {y0}-{y1} (Census Vintage 2025)", "deaths per 100,000 residents per year",
             f"yes = fewer than {UNSTABLE_BELOW} deaths", "map class 1-5 (quintiles of the 67 rates)",
             "deaths per 100,000 per year", "deaths per 100,000 per year"], rows)
        # C3
        rows = []
        for var in ITEM_VARS:
            counts = self.db["item_counts"][var]
            known = [v for v in counts if v != "unknown"]
            if var in NATURAL_ORDER:
                order = [v for v in NATURAL_ORDER[var] if v in known] + sorted(v for v in known if v not in NATURAL_ORDER[var])
            else:
                order = sorted(known, key=lambda v: (-counts[v], v))
            order.append("unknown")
            for i, v in enumerate(order, 1):
                k = counts.get(v, 0)
                rows.append([var, v, i, k, f"{k / self.n_fit:.6f}", self.n_fit])
        T["c3_single_conditions.csv"] = (
            ["variable", "value", "display_order", "deaths", "share", "denominator"],
            ["item variable", "item value", "order on the chart", f"count of in-scope deaths {f0}-{f1}",
             f"proportion of in-scope deaths {f0}-{f1}", f"in-scope deaths {f0}-{f1}"], rows)
        # F1
        rows = []
        for lst in LISTS:
            for p in self.pat[lst]:
                r = p["rule"]
                rows.append([lst, p["rank"], p["itemset"], p["length"], p["fit_count"], f"{p['fit_support']:.6f}",
                             f"{p['fit_lift']:.6f}", self.n_fit, p["obs_count"], f"{p['obs_support']:.6f}",
                             f"{p['wl']:.6f}", f"{p['wh']:.6f}", f"{p['obs_lift']:.6f}", self.n_test,
                             "yes" if p["replicated"] else "no", "yes" if p["by_construction"] else "no",
                             r["antecedent"] if r else "", r["consequent"] if r else "",
                             f"{float(r['confidence']):.6f}" if r else ""])
        T["f1_patterns.csv"] = (
            ["list", "rank", "itemset", "length", "fit_count", "fit_support", "fit_lift", "fit_denominator", "obs_count",
             "obs_support", "obs_wilson_low", "obs_wilson_high", "obs_lift", "obs_denominator", "replicated",
             "expected_by_construction", "rule_antecedent", "rule_consequent", "rule_confidence"],
            ["primary or roadway top-20", "rank by lift on the list", "items", "number of items",
             f"count of in-scope deaths {f0}-{f1}", f"proportion of in-scope deaths {f0}-{f1}",
             "ratio observed / independence-expected", f"in-scope deaths {f0}-{f1}", f"count of in-scope deaths {self.test_year}",
             f"proportion of in-scope deaths {self.test_year}", "Wilson 95% lower bound (proportion)",
             "Wilson 95% upper bound (proportion)", "ratio", f"in-scope deaths {self.test_year} (provisional)",
             f"yes = {self.test_year} share >= {fx(self.floor * 100, 0)}% and lift > 1", "yes = daylight with a daytime hour",
             "items", "item", "proportion 0-1 (highest-confidence rule of the pattern)"], rows)
        # F2
        rows = []
        for lst, key in [("primary", "results"), ("roadway", "roadway_topk")]:
            res = self.summary[key][f"top_{self.k}"]
            ci = res["ci95"]
            for m in ["mae_pp_candidate", "mae_pp_baseline", "mae_pp_difference", "replication_rate", "spearman_rank", "coverage"]:
                lo, hi = ci.get(m, ["", ""])
                rows.append([lst, m, f"{res[m]:.6f}", f"{lo:.6f}" if lo != "" else "", f"{hi:.6f}" if hi != "" else "",
                             "", "", "", "", ""])
        for s in self.perm:
            rows.append(["both", "permutation_" + s["statistic"], f"{float(s['observed']):.6f}", "", "",
                         f"{float(s['null_mean']):.6f}", f"{float(s['null_p95']):.6f}", int(s["count_null_ge_observed"]),
                         int(s["n_resamples"]), f"{float(s['p_value_one_sided']):.6f}"])
        T["f2_trust.csv"] = (
            ["list", "measure", "value", "ci95_low", "ci95_high", "null_mean", "null_p95", "count_null_ge_observed",
             "n_resamples", "p_value_one_sided"],
            ["primary, roadway or both", "statistic", "mae and difference in percentage points; rates and coverage as proportions",
             "cluster-bootstrap 95% lower bound", "cluster-bootstrap 95% upper bound", "mean over shuffles",
             "95th percentile over shuffles", "count of shuffles", "count", "one-sided p-value"], rows)
        # F3
        n_year = {y: self.db["per_year"][y] for y in self.years}
        rows = []
        self.one_year = {}
        for lst in LISTS:
            for p in self.pat[lst]:
                s = p["stab"]
                sup = {y: float(s[f"support_{y}"]) for y in self.years}
                cnt = {y: half_up(sup[y] * n_year[y]) for y in self.years}
                owes = ""
                pooled_n = sum(n_year[y] for y in self.fit_years)
                for y in self.fit_years:                 # pooled share falls under the floor without this one year
                    rest = sum(cnt[x] for x in self.fit_years if x != y) / (pooled_n - n_year[y])
                    if rest < self.floor and sum(cnt[x] for x in self.fit_years) / pooled_n >= self.floor:
                        owes = str(y) if not owes else owes
                self.one_year[(lst, p["rank"])] = owes
                p["sup"], p["cnt"], p["owes"], p["present_all"] = sup, cnt, owes, truthy(s["present_in_all_fit_years"])
                row = [lst, p["rank"], p["itemset"]]
                for y in self.years:
                    row += [f"{sup[y]:.6f}", cnt[y], n_year[y], f"{float(s[f'lift_{y}']):.6f}"]
                row += ["yes" if p["present_all"] else "no", owes]
                rows.append(row)
        cols, units = ["list", "rank", "itemset"], ["primary or roadway top-20", "rank on the list", "items"]
        for y in self.years:
            prov = " (provisional)" if y == self.test_year else ""
            cols += [f"support_{y}", f"count_{y}", f"denominator_{y}", f"lift_{y}"]
            units += [f"proportion of in-scope deaths {y}{prov}", f"count (share x denominator, rounded)",
                      f"in-scope deaths {y}", "ratio"]
        cols += ["present_in_all_fit_years", "owes_place_to_year"]
        units += [f"yes = at or above {fx(self.floor * 100, 0)}% in every fit year",
                  "fit year without which the pooled share falls under the floor"]
        T["f3_stability.csv"] = (cols, units, rows)
        # F4
        rows = []
        for lst in LISTS:
            pr = {p["itemset"]: p for p in self.pat[lst]}
            for s in self.sub[lst]:
                n = int(s["n_rows"])
                sup = float(s["observed_support"])
                k = half_up(sup * n)
                wl, wh = wilson(k, n)
                p = pr[s["itemset"]]
                p.setdefault("grp", {})["big" if s["group"] == "five most populous" else "other"] = dict(
                    n=n, k=k, share=sup, lift=float(s["observed_lift"]))
                rows.append([lst, int(s["pattern_rank"]), s["itemset"], s["group"], n, k, f"{sup:.6f}", f"{wl:.6f}",
                             f"{wh:.6f}", f"{float(s['observed_lift']):.6f}", f"{float(s['predicted_candidate']):.6f}"])
        T["f4_county_groups.csv"] = (
            ["list", "rank", "itemset", "county_group", "group_deaths", "deaths_with_pattern", "share", "wilson_low",
             "wilson_high", "lift", "statewide_fit_share"],
            ["primary or roadway top-20", "rank on the list", "items", "five most populous / other counties",
             f"in-scope deaths {self.test_year} in the group", "count", f"proportion of the group's in-scope deaths {self.test_year}",
             "Wilson 95% lower bound", "Wilson 95% upper bound", "ratio (group's own single-item shares)",
             f"proportion of in-scope deaths {f0}-{f1} statewide"], rows)
        # A1
        rows = []
        self.a1 = {}
        for lst in LISTS:
            for area, name in self.areas:
                st = self.area_stats(area)
                n = st["deaths_in_scope"]
                few = n < UNSTABLE_BELOW
                out = []
                for i, p in enumerate(self.pat[lst]):
                    k = sum(self.pcount[lst][f][i] for f in self.area_fips[area])
                    if few:
                        share = wl = wh = None
                    else:
                        share, (wl, wh) = k / n if n else 0.0, wilson(k, n)
                    out.append(dict(k=k, share=share, wl=wl, wh=wh))
                    rows.append([lst, area, name, n, p["rank"], k, "" if few else f"{share:.6f}",
                                 "" if few else f"{wl:.6f}", "" if few else f"{wh:.6f}", f"{p['fit_support']:.6f}",
                                 "yes" if few else "no"])
                self.a1[(lst, area)] = dict(n=n, rows=out, stats=st, name=name)
        T["a1_county_by_pattern.csv"] = (
            ["list", "area", "area_name", "area_deaths_in_scope", "rank", "deaths_with_pattern", "share", "wilson_low",
             "wilson_high", "statewide_fit_share", "too_few_to_rank"],
            ["primary or roadway top-20", "state, big5, other or county FIPS", "text", f"in-scope deaths {y0}-{y1}",
             "rank on the list", f"count of in-scope deaths {y0}-{y1}", "proportion of the area's in-scope deaths (blank below 20)",
             "Wilson 95% lower bound (blank below 20)", "Wilson 95% upper bound (blank below 20)",
             f"proportion of in-scope deaths {f0}-{f1} statewide", f"yes = fewer than {UNSTABLE_BELOW} in-scope deaths"], rows)
        # A2
        fam = ["lighting", "crosswalk_visibility", "phb_rrfb", "medians_refuge", "road_diet", "speed_management", "lpi", "walkways"]
        self.families = fam
        mx = {m["itemset"]: m for m in self.matrix}
        rows = []
        for lst in LISTS:
            for p in self.pat[lst]:
                m = mx.get(p["itemset"])
                if m is None or (lst == "primary" and not m["primary_rank"]) or (lst == "roadway" and not m["roadway_rank"]):
                    continue
                rows.append([lst, p["rank"], p["itemset"], f"{p['fit_support']:.6f}"] + [int(m[f]) for f in fam])
        T["a2_countermeasures.csv"] = (
            ["list", "rank", "itemset", "statewide_fit_share"] + fam,
            ["primary or roadway top-20", "rank on the list", "items", f"proportion of in-scope deaths {f0}-{f1} statewide"]
            + ["1 = the family addresses one of the pattern's conditions (candidate, not an estimate)"] * len(fam), rows)
        self.T = T

    # ................................................................ text
    def texts(self):
        y0, y1 = self.years[0], self.years[-1]
        f0, f1 = self.fit_years[0], self.fit_years[-1]
        ty = self.test_year
        sc = self.scope
        tot_all = sum(sc[y]["all"] for y in self.years)
        tot_in = sum(sc[y]["in_scope"] for y in self.years)
        V: dict = {}
        fyears = f"{f0}–{f1}"
        # C1
        rural = sum(sc[y]["rural"] for y in self.years)
        fwy = sum(sc[y]["freeway"] for y in self.years)
        unc = sum(sc[y]["not_coded"] for y in self.years)
        prev = sc[ty - 1]["all"]
        change = (sc[ty]["all"] - prev) / prev
        unc_ty = sc[ty]["not_coded"]
        max_final = max(sc[y]["not_coded"] / sc[y]["all"] for y in self.fit_years)
        self.c1_numbers = dict(change=change, unc_ty_share=unc_ty / sc[ty]["all"])
        V["C1"] = dict(
            title=f"{num(tot_all)} pedestrians died on Florida roads in {y0}–{y1}; {num(tot_in)} of them on urban, "
                  f"non-freeway roads, which is what the patterns describe",
            alt=f"Stacked columns of Florida pedestrian deaths per year, {y0} to {y1}: "
                f"{join_and([num(sc[y]['all']) for y in self.years])}, of which "
                f"{join_and([num(sc[y]['in_scope']) for y in self.years])} were on urban, non-freeway roads. "
                f"{ty} is provisional.",
            annotation=f"Rural roads ({num(rural)} deaths), interstates and freeways ({num(fwy)}) and {num(unc)} deaths whose "
                       f"urban or rural status was not coded are outside the analysis population. {ty} is the provisional "
                       f"Annual Report File: {pct(abs(change))} {'fewer' if change < 0 else 'more'} deaths than {ty - 1}, and "
                       f"{num(unc_ty)} of its deaths ({pct(unc_ty / sc[ty]['all'])}) have no urban/rural code, against at most "
                       f"{pct(max_final)} in a Final year. The Final file will replace it.")
        # C2
        big = [self.cty[f] for f in self.big5]
        names = join_and([c["name"] for c in big])
        py_share = sum(c["person_years"] for c in big) / sum(c["person_years"] for c in self.db["counties"])
        big24 = self.n_big24 / self.n_test
        n_unst = sum(c["unstable"] for c in self.db["counties"])
        top_rate = sorted(self.db["counties"], key=lambda c: (-c["rate"], c["name"]))[:5]
        dc = sorted(self.db["counties"], key=lambda c: -c["deaths_all"])
        concentrate = set(c["fips"] for c in dc[:5]) & set(self.big5)
        if top_rate[0]["fips"] not in self.big5 and any(c["unstable"] for c in top_rate) and len(concentrate) >= 3:
            c2_title = "Deaths concentrate in the large counties; rates are highest in some small ones, where they are also least stable"
        else:
            c2_title = (f"Deaths concentrate in the large counties; the highest rate is in {top_rate[0]['name']} "
                        f"({fx(top_rate[0]['rate'], 2)} per 100,000 a year)")
        n_cty = len(self.db["counties"])
        V["C2"] = dict(
            title=c2_title,
            alt=f"Map of Florida's {n_cty} counties shaded by pedestrian deaths per 100,000 residents per year, {y0}–{y1}, "
                f"with {n_unst} low-count counties marked unstable, beside ranked bars of deaths by county: {names} hold "
                f"{pct(big24)} of {ty} in-scope deaths.",
            annotation=f"{names} hold {pct(py_share, 0)} of Florida's {y0}–{y1} person-years and {pct(big24)} of the {ty} "
                       f"in-scope deaths. {cap(words(n_unst))} of the {n_cty} counties recorded fewer than {UNSTABLE_BELOW} "
                       f"pedestrian deaths in five years; their rates are flagged unstable and should not be ranked. Rates use "
                       f"all {num(tot_all)} deaths; the patterns from F1 on use the {num(tot_in)} urban, non-freeway deaths, so a "
                       f"rural county can have a high rate and contribute no pattern.")
        self.c2_numbers = dict(py_share=py_share, big24=big24, n_unstable=n_unst)
        # C3
        ic = self.db["item_counts"]

        def top(var):
            v = max((v for v in ic[var] if v != "unknown"), key=lambda v: (ic[var][v], v))
            return v, ic[var][v] / self.n_fit
        rc, sp, li, cr, td = (top(v) for v in ITEM_VARS)
        sp_unknown = ic["speed_bin"].get("unknown", 0) / self.n_fit
        V["C3"] = dict(
            title=f"One condition at a time: {fraction_words(rc[1])} of the deaths were on {rc[0]}s, "
                  f"{fraction_words(sp[1])} on {vlabel(sp[0])} roads, {fraction_words(cr[1])} "
                  f"{CROSSING_PHRASE.get(cr[0], vlabel(cr[0]))}",
            alt=f"Five bar charts of the share of {fyears} urban, non-freeway deaths by road class, posted speed, lighting, "
                f"crossing location and time of day. Largest values: {rc[0]} {pct(rc[1])}, {vlabel(sp[0])} {pct(sp[1])}, "
                f"{SHORT_LABEL.get(li[0], li[0])} {pct(li[1])}, {vlabel(cr[0])} {pct(cr[1])}, "
                f"{SHORT_LABEL.get(td[0], td[0])} {pct(td[1])}; speed unknown {pct(sp_unknown)}.",
            annotation="These single-condition shares are what a planner could already read from FARS tables, and they are "
                       "the baseline the patterns are measured against: under independence, a combination's expected share "
                       "is the product of its conditions' shares. Deaths with an unknown value stay in every denominator; no "
                       f"reported pattern contains an unknown. Speed is unknown for {pct(sp_unknown)} of deaths, mostly "
                       "hit-and-runs.")
        self.speed_unknown = sp_unknown
        # F1-F4 per list
        for vid in ["F1", "F2", "F3", "F4", "A2"]:
            V[vid] = {}
        floor_pct = fx(self.floor * 100, 0) + "%"
        for lst in LISTS:
            P = self.pat[lst]
            K = len(P)
            res = self.summary["results" if lst == "primary" else "roadway_topk"][f"top_{self.k}"]
            rep = [p for p in P if p["replicated"]]
            recurred = [p for p in P if p["obs_count"] > 0]
            largest = max((p for p in P if not p["by_construction"]), key=lambda p: (p["fit_support"], -p["rank"]))
            nonrep = [p for p in P if not p["replicated"]]
            lift_intact = [p for p in nonrep if p["obs_support"] < self.floor and p["obs_lift"] >= self.min_lift]
            weakened = [p for p in nonrep if p["obs_support"] < self.floor and p["obs_lift"] < self.min_lift]
            lost_lift = [p for p in nonrep if p["obs_support"] >= self.floor]
            sent = []
            if lift_intact:
                ranks = join_and([f"#{p['rank']}" for p in lift_intact])
                cnt = join_and([num(p["obs_count"]) for p in lift_intact])
                sent.append(f"{'Pattern' if len(lift_intact) == 1 else 'Patterns'} {ranks} fell under the {floor_pct} floor "
                            f"with {'its' if len(lift_intact) == 1 else 'their'} lift intact ({cnt} deaths)")
            if weakened:
                sent.append(f"{join_and(['#' + str(p['rank']) for p in weakened])} weakened in both share and lift")
            if lost_lift:
                sent.append(f"{join_and(['#' + str(p['rank']) for p in lost_lift])} kept {floor_pct} but lost lift above one")
            nonrep_text = (cap("; ".join(sent)) + ". ") if sent else ""
            bc = [p for p in P if p["by_construction"]]
            if bc:
                times = []
                for p in bc:                                         # in rank order, each time of day once
                    t = SHORT_LABEL.get(dict(p["items"]).get("time_of_day", ""), "a daytime hour")
                    if t not in times:
                        times.append(t)
                times = " or ".join([", ".join(times[:-1]), times[-1]] if len(times) > 1 else times)
                bc_text = (f"{join_and(['#' + str(p['rank']) for p in bc])} pair{'s' if len(bc) == 1 else ''} daylight with "
                           f"{times}: true because of the sun, flagged, and not a roadway finding. ")
            else:
                bc_text = ""
            sixteen = half_up(self.floor * self.n_test)
            if len(recurred) == K:
                f1_title = f"{cap(words(K))} combinations named from {fyears} recurred in {ty}; {words(len(rep))} of them at or above the {floor_pct} floor"
            else:
                f1_title = (f"{cap(words(len(recurred)))} of {words(K)} combinations named from {fyears} recurred in {ty}; "
                            f"{words(len(rep))} of them at or above the {floor_pct} floor")
            V["F1"][lst] = dict(
                title=f1_title,
                alt=f"Dumbbell chart of {words(K)} condition combinations: share of {fyears} deaths against share of {ty} deaths "
                    f"with 95% intervals. {cap(words(len(rep)))} of {words(K)} recurred at or above {floor_pct} with lift above "
                    f"one; {noun_phrase(largest['items'])} is the largest, {pct(largest['fit_support'])} then "
                    f"{pct(largest['obs_support'])}.",
                annotation=f"{cap(words(len(rep)))} of the {words(K)} recurred in {ty} at or above the {floor_pct} floor with "
                           f"lift above one, and the order by lift {'held' if res['spearman_rank'] >= 0.7 else 'moved'} "
                           f"(Spearman {fx(res['spearman_rank'], 2)}). The largest roadway pattern is "
                           f"{noun_phrase(largest['items'])}: {pct(largest['fit_support'])} of deaths in {fyears}, "
                           f"{pct(largest['obs_support'])} [{fx(largest['wl'] * 100, 1)}, {fx(largest['wh'] * 100, 1)}] in {ty}. "
                           f"{nonrep_text}{bc_text}A {floor_pct} share of {ty} is {num(sixteen)} deaths.")
            # F2
            ci = res["ci95"]
            perm = {s["statistic"]: s for s in self.perm}["n_patterns"]
            n_obs, n_res = half_up(float(perm["observed"])), int(perm["n_resamples"])
            n_ge = int(perm["count_null_ge_observed"])
            mae_c, mae_b, diff = res["mae_pp_candidate"], res["mae_pp_baseline"], res["mae_pp_difference"]
            excl = ci["mae_pp_difference"][1] < 0 or ci["mae_pp_difference"][0] > 0
            ratio = mae_b / mae_c if mae_c else float("inf")
            if ratio >= 1.5:
                closer = f"The list is {times_words(ratio)} to {ty} than assuming the conditions are unrelated"
            else:
                closer = f"The list is about as close to {ty} as assuming the conditions are unrelated"
            shuffled = ("nothing like it appears when the data are shuffled" if n_ge == 0
                        else f"a list like it appears in {n_ge} of {n_res} shuffles")
            k_rep = half_up(res["replication_rate"] * K)
            V["F2"][lst] = dict(
                title=f"{closer}, and {shuffled}",
                alt=f"Three figures: the list's mean {ty} error {fx(mae_c, 2)} percentage points, interval {fx(ci['mae_pp_candidate'][0], 2)} "
                    f"to {fx(ci['mae_pp_candidate'][1], 2)}, against {fx(mae_b, 2)} for independence; replication {k_rep} of {K}; "
                    f"{n_obs} patterns in the real data and {'none' if n_ge == 0 else n_ge} in {n_res} shuffles, "
                    f"p {fx(float(perm['p_value_one_sided']), 3)}.",
                annotation=f"The {words(K)} shares predicted from {fyears} missed the {ty} shares by {fx(mae_c, 2)} pp on average; "
                           f"the assumption that the conditions are unrelated missed by {fx(mae_b, 2)} pp; the difference, "
                           f"{fx(abs(diff), 2)} pp, has an interval that {'excludes' if excl else 'includes'} zero. When each "
                           f"condition's column is shuffled on its own, which keeps every single-condition share and destroys the "
                           f"links between them, the miner finds on average {fx(float(perm['null_mean']), 3)} patterns at these "
                           f"thresholds and {'never' if n_ge == 0 else str(n_ge) + ' times'} {n_obs}"
                           f"{'' if n_ge == 0 else ' or more'}. The list covers {pct(res['coverage'], 0)} of {ty} deaths; the other "
                           f"{pct(1 - float(fx(res['coverage'], 2)), 0)} carry none of the {words(K)} combinations.",
                tiles=dict(mae_c=mae_c, mae_b=mae_b, ci_c=ci["mae_pp_candidate"], ci_b=ci["mae_pp_baseline"],
                           diff=diff, ci_d=ci["mae_pp_difference"], rep=k_rep, K=K, ci_rep=ci["replication_rate"],
                           n_obs=n_obs, null_mean=float(perm["null_mean"]), null_p95=float(perm["null_p95"]),
                           n_ge=n_ge, n_res=n_res, p=float(perm["p_value_one_sided"]), spearman=res["spearman_rank"],
                           coverage=res["coverage"]))
            # F3
            present = [p for p in P if p["present_all"]]
            owes = [p for p in P if p["owes"]]
            ex = max((p for p in present if not p["by_construction"]), key=lambda p: (p["length"], p["fit_lift"]), default=None)
            lifts = ""
            if ex is not None:
                ls = [fx(float(ex["stab"][f"lift_{y}"]), 2) for y in self.fit_years]
                lv = [float(ex["stab"][f"lift_{y}"]) for y in self.fit_years]
                narrow = (max(lv) - min(lv)) <= 0.35 * (sum(lv) / len(lv))
                lifts = (f", and their lifts moved within {'narrow' if narrow else 'wide'} bands (#{ex['rank']}: {join_and(ls).replace(' and ', ', ')}, "
                         f"then {fx(float(ex['stab'][f'lift_{ty}']), 2)} in {ty})")
            one_txt, alt_one = "", ""
            if owes:
                o = max(owes, key=lambda p: (max(p["sup"][y] for y in self.fit_years), -p["rank"]))
                yy = int(o["owes"])
                others = [y for y in self.fit_years if y != yy]
                seq = f"{pct(o['sup'][yy])}, then " if yy == self.fit_years[0] else f"{pct(o['sup'][yy])} in {yy}; "
                seq += ", ".join(pct(o["sup"][y]) for y in others)
                one_txt = (f"Pattern #{o['rank']} owes its place to {yy} ({seq}) and "
                           f"{'did not replicate' if not o['replicated'] else 'still replicated'}; a pattern that depends on one "
                           f"year should not be quoted with its pooled share. ")
                below_after = all(o["sup"][y] < self.floor for y in others)
                tail = ("after" if yy == self.fit_years[0] else "in the other fit years") if below_after else \
                       "in no more than one other fit year"
                alt_one = f"; combination {o['rank']} was {pct(o['sup'][yy])} in {yy} and under {floor_pct} {tail}" \
                    if below_after else f"; combination {o['rank']} owes its pooled share to {yy}"
            mid = [p for p in P if self.floor <= p["fit_support"] < 0.05]
            moves = [abs(p["sup"][b] - p["sup"][a]) for p in mid for a, b in zip(self.fit_years, self.fit_years[1:])]
            move = sum(moves) / len(moves) if moves else 0.0
            same = abs(move * 100 - res["mae_pp_candidate"]) < 0.5
            move_txt = (f"A 3–5% share moves by about ±{fx(move * 100, 0)} pp from year to year, which is also the size of the "
                        f"{ty} error: the list is about as accurate as one year is of the next." if same else
                        f"A 3–5% share moves by about ±{fx(move * 100, 1)} pp from year to year, against a {ty} error of "
                        f"{fx(res['mae_pp_candidate'], 2)} pp.") if moves else ""
            n_owes = len(owes)
            V["F3"][lst] = dict(
                title=f"{cap(words(len(present)))} of the {words(K)} were present in every year; "
                      f"{words(n_owes)} {'owes its' if n_owes == 1 else 'owe their'} place to one year",
                alt=f"Heat table of each combination's share of deaths in {join_and([str(y) for y in self.fit_years]).replace(' and ', ', ')}"
                    f" and provisional {ty}. {cap(words(len(present)))} of {words(K)} were at or above {floor_pct} in every fit "
                    f"year{alt_one}.",
                annotation=f"{cap(words(len(present)))} of the {words(K)} were at or above {floor_pct} in all "
                           f"{words(len(self.fit_years))} fit years{lifts}. {one_txt}{move_txt}")
            # F4
            n_other_cty = len(self.db["counties"]) - 5
            hsa = [p for p in P if all(dict(p["items"]).get(k) == v for k, v in HIGH_SPEED_ARTERIAL.items())]
            hsa = sorted(hsa, key=lambda p: p["rank"])
            gap = lambda p: p["grp"]["big"]["share"] - p["grp"]["other"]["share"]
            rev = max((p for p in P if not p["by_construction"]), key=lambda p: (gap(p), -p["rank"]))
            below_big = [p for p in P if p["grp"]["big"]["lift"] < 1 <= p["grp"]["other"]["lift"]]
            below_other = [p for p in P if p["grp"]["other"]["lift"] < 1 <= p["grp"]["big"]["lift"]]
            below_both = [p for p in P if p["grp"]["other"]["lift"] < 1 and p["grp"]["big"]["lift"] < 1]
            hsa_ok = bool(hsa) and all(gap(p) < 0 for p in hsa) and gap(rev) > 0
            bs = [p["grp"]["big"]["share"] for p in hsa]
            os_ = [p["grp"]["other"]["share"] for p in hsa]
            if hsa_ok:
                f4_title = (f"The high-speed arterial patterns are a small share of deaths in the five largest counties and a large "
                            f"share elsewhere; {noun_phrase(rev['items'])} is the reverse")
                f4_alt_mid = (f"The 55 mph-plus principal arterial combinations are {fx(min(bs) * 100, 0)} to {fx(max(bs) * 100, 0)}% "
                              f"in the large counties and {fx(min(os_) * 100, 0)} to {fx(max(os_) * 100, 0)}% elsewhere; "
                              f"{noun_phrase(rev['items'])} is {pct(rev['grp']['big']['share'])} against "
                              f"{pct(rev['grp']['other']['share'])}.")
                ann = (f"The high-speed arterial combinations (55 mph or more on a principal arterial: "
                       f"{join_and(['#' + str(p['rank']) for p in hsa]).replace(' and ', ', ')}) are "
                       f"{join_and([pct(x) for x in bs])} of {ty} deaths in the five largest counties, against "
                       f"{join_and([pct(x) for x in os_])} in the rest of the state. {cap(noun_phrase(rev['items']))} "
                       f"(#{rev['rank']}) is the reverse: {pct(rev['grp']['big']['share'])} in the large counties, "
                       f"{pct(rev['grp']['other']['share'])} elsewhere. ")
            else:
                f4_title = f"Combination shares differ between the five largest counties and the other {n_other_cty}"
                f4_alt_mid = "The table lists both shares for every combination."
                ann = ""
            if below_big:
                ann += (f"{cap(words(len(below_big)))} pattern{'s' if len(below_big) > 1 else ''} "
                        f"({join_and(['#' + str(p['rank']) for p in below_big]).replace(' and ', ', ')}) "
                        f"fall{'s' if len(below_big) == 1 else ''} below lift 1 in the large counties while staying above it "
                        f"elsewhere; ")
            if below_other:
                ann += (f"{join_and(['#' + str(p['rank']) for p in below_other])} fall{'s' if len(below_other) == 1 else ''} below lift 1 elsewhere while staying "
                        f"above it in the large counties; ")
            ann += ("none reverses in both groups, so this is not Simpson's paradox, but the shares shift enough to change a "
                    "county's priorities: the pooled list is right about the state and wrong about where each pattern lives."
                    if not below_both else
                    f"{join_and(['#' + str(p['rank']) for p in below_both])} fall{'s' if len(below_both) == 1 else ''} below lift 1 in both groups.")
            V["F4"][lst] = dict(
                title=f4_title,
                alt=f"Dumbbell chart of each combination's {ty} share in the five most populous counties against the other "
                    f"{n_other_cty}. {f4_alt_mid}",
                annotation=cap(ann))
            if lst == "primary":
                self.l4 = (bs, os_)
            V["A2"][lst] = dict(
                alt="Table of the roadway combinations of the selected list against eight FHWA proven countermeasure families, "
                    "marking which families address each combination's conditions, with the combination's statewide and "
                    "county shares.")
        V["A2"]["title"] = "From combination to candidate countermeasure family"
        # A1
        V["A1"] = {}
        for lst in LISTS:
            P = self.pat[lst]
            K = len(P)
            V["A1"][lst] = {}
            for area, name in self.areas:
                a = self.a1[(lst, area)]
                n, st = a["n"], a["stats"]
                header = (f"{name}: {num(n)} urban, non-freeway deaths in {y0}–{y1}; all {num(st['deaths_all'])} pedestrian "
                          f"deaths, {fx(st['rate'], 2)} per 100,000 residents per year"
                          f"{' (unstable: fewer than 20 deaths)' if st['unstable'] else ''}.")
                if n < UNSTABLE_BELOW:
                    V["A1"][lst][area] = dict(
                        title=f"{name}: {num(n)} urban, non-freeway deaths in {y0}–{y1}, too few to rank",
                        alt=f"Dot plot of the {words(K)} combinations in {name}: fewer than {UNSTABLE_BELOW} deaths ({num(n)}): "
                            f"counts shown, shares not ranked.",
                        annotation=f"{name}: {num(n)} urban, non-freeway deaths in {y0}–{y1}, too few to rank; counts are shown "
                                   f"without shares.",
                        header=header)
                    continue
                order = sorted(range(K), key=lambda i: (-a["rows"][i]["k"], P[i]["rank"]))[:2]
                parts = []
                for j, i in enumerate(order):
                    r, p = a["rows"][i], P[i]
                    lead = f"“{combo_label(p['items'])}” (#{p['rank']})"
                    parts.append(f"{lead} {'accounts for ' if j == 0 else 'for '}{num(r['k'])}"
                                 f"{' of them' if j == 0 else ''} ({pct(r['share'])} [{fx(r['wl'] * 100, 1)}, "
                                 f"{fx(r['wh'] * 100, 1)}]), against {pct(p['fit_support'])} statewide")
                V["A1"][lst][area] = dict(
                    title=f"{name}: the {words(K)} combinations by share and count, against the statewide figures",
                    alt=f"Dot plot of the {words(K)} combinations in {name}: share of its {num(n)} urban, non-freeway deaths "
                        f"{y0}–{y1} with 95% intervals, against the statewide {fyears} share.",
                    annotation=f"{name}: {num(n)} urban, non-freeway deaths in {y0}–{y1}. {cap(parts[0])}; {parts[1]}.",
                    header=header)
        # limitations (templated where the design's text carries numbers)
        L = {r["id"]: r["text"] for r in self.lims}
        alc_unknown = float([r for r in self.alcohol if r["group"] == "all deaths"][0]["alcohol_unknown_share"])
        noalc = [r for r in self.alcohol if r["group"] == "no alcohol reported"]
        n_noalc = int(noalc[0]["n_rows"]) if noalc else 0
        keep = sum(float(r["observed_lift"]) > 1 for r in noalc)
        bs, os_ = self.l4
        rendered = {
            "L1": L["L1"], "L2": L["L2"], "L7": L["L7"], "L9": L["L9"],
            "L3": f"{ty} is the provisional Annual Report File: {pct(abs(self.c1_numbers['change']))} "
                  f"{'fewer' if self.c1_numbers['change'] < 0 else 'more'} deaths than {ty - 1} and "
                  f"{pct(self.c1_numbers['unc_ty_share'])} of them uncodable to the analysis population. Every {ty} figure will "
                  f"be re-read when the Final file is loaded.",
            "L4": ("The statewide list is right about the state and wrong about where each pattern lives: unlit high-speed "
                   f"arterial patterns are {fx(min(bs) * 100, 0)}–{fx(max(bs) * 100, 0)}% of deaths in the five largest counties "
                   f"and {fx(min(os_) * 100, 0)}–{fx(max(os_) * 100, 0)}% elsewhere. Check the county view before quoting a "
                   "pattern.") if bs else L["L4"],
            "L5": "Deaths with an unknown value stay in every denominator and no pattern contains an unknown. Speed is unknown "
                  f"for {pct(self.speed_unknown, 0)} of deaths, most of them hit-and-runs, so patterns with a speed item "
                  "under-represent hit-and-run deaths.",
            "L6": f"The patterns describe urban, non-freeway roads only: {num(tot_in)} of {num(tot_all)} deaths. County rates use "
                  "all deaths, so a rural county can have a high rate and contribute no pattern.",
            "L8": f"Alcohol involvement is unknown for {pct(alc_unknown, 0)} of {ty} deaths, so no claim about impairment is "
                  f"made. Among the {num(n_noalc)} deaths with no alcohol reported, "
                  f"{'all ' + words(len(noalc)) if keep == len(noalc) else words(keep) + ' of ' + words(len(noalc))} "
                  f"combinations keep lift above one.",
        }
        mae = self.summary["results"][f"top_{self.k}"]["mae_pp_candidate"]
        takeaway = (f"On Florida's urban, non-freeway roads, {words(self.k)} combinations of road class, speed limit, lighting, "
                    f"crossing location and time of day described pedestrian deaths in {fyears} and held in {ty} (within "
                    f"{fx(mae, 1)} percentage points of their shares on average), but which combinations matter most differs "
                    f"between the five largest counties and the other {len(self.db['counties']) - 5}, so countermeasure "
                    "priorities should be set county by county rather than from one statewide list.")
        self.V, self.L, self.takeaway = V, rendered, takeaway

    # ............................................................ compare
    def spec_comparison(self) -> dict:
        """Which built texts equal the design's wording (views.csv, limitations.csv) for the default state."""
        out = {}
        spec = {v["view_id"]: v for v in self.views}
        for vid, v in spec.items():
            built = self.V[vid]
            if vid in ("F1", "F2", "F3", "F4"):
                built = built["primary"]
            elif vid == "A1":
                built = None
            elif vid == "A2":
                built = dict(title=self.V["A2"]["title"], alt=self.V["A2"]["primary"]["alt"])
            for field in ("title", "alt_text", "annotation"):
                key = "alt" if field == "alt_text" else field
                if built is None or key not in built:
                    continue
                out[f"{vid}.{key}"] = built[key] == v[field] or built[key] == v[field].replace(" (see 'What changes when the 2024 Final file arrives')", "")
        for lid, text in self.L.items():
            out[lid] = text == {r["id"]: r["text"] for r in self.lims}[lid]
        return out

    # ................................................................ page
    def page(self) -> str:
        palette = {}
        for r in self.roles:
            palette[r["role"]] = r["hex"].lower()
        hexes = sorted({r["hex"].lower() for r in self.roles})
        css = (SRC / "style.css").read_text(encoding="utf-8")
        js = (SRC / "app.js").read_text(encoding="utf-8")
        tpl = (SRC / "template.html").read_text(encoding="utf-8")
        for p in (SRC / "style.css", SRC / "app.js", SRC / "template.html"):
            self.inputs.append(p)
        csv_text = {name: self.csv_text(name) for name in sorted(self.T)}
        data = {
            "csv": csv_text,
            "text": {"views": self.V, "limitations": self.L, "takeaway": self.takeaway},
            "geo": {"viewBox": self.geo["viewBox"], "counties": {k: {"d": v["d"]} for k, v in sorted(self.geo["counties"].items())}},
            "meta": {"years": self.years, "fit_years": self.fit_years, "test_year": self.test_year, "floor": self.floor,
                     "n_fit": self.n_fit, "n_test": self.n_test, "n_big": self.n_big24, "n_other": self.n_other24,
                     "big5": self.big5, "breaks": self.breaks, "unstable_below": UNSTABLE_BELOW,
                     "areas": [[a, n] for a, n in self.areas], "families": self.families},
        }
        blob = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        stage_title = {"context": "Context: how many deaths, where, and one condition at a time",
                       "finding": f"Finding: the {words(self.k)} combinations, how far to trust them, and where they live",
                       "action": "Action: the combinations in your county, and candidate countermeasure families"}
        parts, current = [], None
        for v in sorted(self.views, key=lambda v: int(v["order"])):
            if v["stage"] != current:
                if current is not None:
                    parts.append("</div>")
                current = v["stage"]
                parts.append(f'<div class="stage" id="stage-{current}"><h2>{esc(stage_title[current])}</h2>')
            parts.append(self.view_html(v))
        parts.append("</div>")
        views = "\n".join(parts)
        y0, y1 = self.years[0], self.years[-1]
        repl = {
            "{{YEARS}}": f"{y0}–{y1}",
            "{{TAKEAWAY}}": esc(self.takeaway),
            "{{AREA_OPTIONS}}": self.area_options(),
            "{{VIEWS}}": views,
            "{{SOURCE_NOTE}}": self.source_note(),
            "{{BUILD_DATE}}": self.build_date,
            "{{EVIDENCE_DIR}}": esc(rel(self.ev)),
            "{{L9}}": esc(self.L["L9"]),
            "{{STYLE}}": css,
            "{{SCRIPT}}": js,
            "{{DATA}}": blob,
        }
        html = tpl
        for k, v in repl.items():
            if k not in html:
                fail(f"template placeholder {k} missing")
            html = html.replace(k, v)
        left = re.findall(r"\{\{[A-Z0-9_]+\}\}", html)
        if left:
            fail(f"unfilled placeholders {left}")
        return html

    def area_options(self) -> str:
        groups, counties = self.areas[:3], self.areas[3:]
        o = '<optgroup label="All or groups of counties">' + "".join(
            f'<option value="{a}"{" selected" if a == "state" else ""}>{esc(n)}</option>' for a, n in groups) + "</optgroup>"
        o += '<optgroup label="One county">' + "".join(f'<option value="{a}">{esc(n)}</option>' for a, n in counties) + "</optgroup>"
        return o

    def source_note(self) -> str:
        return ("<strong>Source.</strong> National Highway Traffic Safety Administration, Fatality Analysis Reporting System "
                "(FARS), National CSV files: 2020, 2021, 2022 and 2023 Final files and the 2024 Annual Report File (provisional), "
                "downloaded 2026-09-27 and pinned by SHA-256 (<code>pipeline/sources.csv</code>). Pedestrian deaths are person "
                "records coded pedestrian (PER_TYP 5) with a fatal injury (INJ_SEV 4) in Florida crashes (STATE 12). Population: "
                "U.S. Census Bureau, Vintage 2025 county resident population estimates, July 1 of each year. Patterns were mined "
                "on 2020–2023 and tested once on 2024 by a pre-registered experiment (<code>docs/Week10_Experiment_Design_Shkirpan.pdf</code>, "
                f"<code>docs/Week11_Evaluation_Shkirpan.pdf</code>); the numbers on this page are in <code>{esc(rel(self.ev))}/</code>. "
                "County outlines: U.S. Census Bureau, 2023 cartographic boundary file (1:5,000,000). Prepared by Yelysei Shkirpan, "
                f"Eastern Florida State College, capstone project; this page was built on {self.build_date}. No person-level data "
                "is on this page or in its downloads.")

    # one view section (static default state; app.js re-renders charts and state-dependent parts)
    def view_html(self, v: dict) -> str:
        vid = v["view_id"]
        txt = self.V[vid]
        if vid in ("F1", "F2", "F3", "F4"):
            txt = txt["primary"]
        elif vid == "A1":
            txt = txt["primary"]["state"]
        elif vid == "A2":
            txt = dict(title=self.V["A2"]["title"], alt=self.V["A2"]["primary"]["alt"],
                       annotation=v["annotation"])
        lims = [x.strip() for x in v["limitation_ids"].split(";")]
        stage = v["stage"]
        lim_html = "".join(f'<aside class="limitation" data-limitation="{l}" aria-label="Limitation {l}"><p><span class="lim-id">{l}</span> '
                           f'{esc(self.L[l])}</p></aside>' for l in lims)
        if vid == "F4":
            lim_html += ('<aside class="limitation" data-limitation="note" aria-label="Note"><p>The split is two groups fixed '
                         'before the test, not 67 counties; the county view (A1) is for one county.</p></aside>')
        if vid == "A1":
            lim_html += ('<aside class="limitation" data-limitation="note" aria-label="Note"><p>The twenty combinations were '
                         'chosen statewide, so a county may have a large share of deaths under a combination that is not on the '
                         'list.</p></aside>')
        if vid == "F2":
            lim_html += ('<aside class="limitation" data-limitation="note" aria-label="Method note"><p>The independence '
                         'baseline is handicapped by construction (Week 11 §6): it cannot predict any association, so the gap '
                         'between the two errors is not the whole evidence; the shuffle test and the year-by-year view (F3) '
                         'are the rest.</p></aside>')
        csv_name = DOWNLOAD[vid]
        table = self.static_table(vid)
        header = ""
        if vid == "A1":
            header = f'<p class="area-header" id="a1-header">{esc(self.V["A1"]["primary"]["state"]["header"])}</p>'
        chart_extra = ""
        if vid == "C2":
            chart_extra = ('<div class="map-route"><label for="county-listbox">Counties by name: the arrow keys show a county on '
                           'the map, Enter selects it for the county views</label>'
                           '<select id="county-listbox" size="6">' + "".join(
                               f'<option value="{c["fips"]}">{esc(c["name"])}</option>'
                               for c in sorted(self.db["counties"], key=lambda c: c["name"])) + "</select></div>")
        if vid == "A2":
            chart = ""          # A2 is itself a table
        else:
            chart = (f'<div class="chart" id="chart-{vid}" role="group" tabindex="0" aria-label="{esc(txt["title"])}" '
                     f'aria-describedby="alt-{vid}"><noscript><p>The chart needs JavaScript; the table below holds every '
                     f'number.</p></noscript></div>{chart_extra}'
                     f'<div class="readout" id="tip-{vid}" role="status" aria-live="polite"></div>')
        toggle = "" if vid == "A2" else (f'<button type="button" class="table-toggle" aria-expanded="false" '
                                         f'aria-controls="table-wrap-{vid}">View as table</button>')
        hidden = "" if vid == "A2" else " hidden"
        return f"""<section class="view stage-{stage}" id="view-{vid}" data-view="{vid}" data-limitations="{' '.join(lims)}" aria-labelledby="title-{vid}">
<h3 id="title-{vid}"><span class="view-id">{vid}</span> <span class="title-text">{esc(txt['title'])}</span></h3>
{header}<p class="alt" id="alt-{vid}">{esc(txt['alt'])}</p>
{chart}
<p class="annotation" id="annotation-{vid}">{esc(txt['annotation'])}</p>
<div class="table-controls">{toggle}<button type="button" class="download" data-file="{csv_name}">Download CSV ({csv_name})</button></div>
<div class="table-wrap" id="table-wrap-{vid}" role="region" tabindex="0" aria-labelledby="caption-{vid}"{hidden}>{table}</div>
<div class="limitations">{lim_html}</div>
<p class="source-short">Source: FARS {self.years[0]}–{self.years[-1]} ({self.test_year} provisional); Census Vintage 2025. Shares of urban, non-freeway pedestrian deaths.</p>
</section>"""

    # ......................................................... static tables
    def static_table(self, vid: str) -> str:
        cap_id = f"caption-{vid}"
        y0, y1 = self.years[0], self.years[-1]
        fy = f"{self.fit_years[0]}–{self.fit_years[-1]}"
        ty = self.test_year
        if vid == "C1":
            cols = [("Year", "l"), ("Release", "l"), ("All deaths", "r"), ("In scope (urban, non-freeway)", "r"),
                    ("Rural", "r"), ("Interstate or freeway", "r"), ("Urban/rural not coded", "r")]
            rows = []
            for y in self.years:
                s = self.scope[y]
                rows.append([(str(y), y), ("Annual Report File (provisional)" if y == ty else "Final", None),
                             (num(s["all"]), s["all"]), (num(s["in_scope"]), s["in_scope"]), (num(s["rural"]), s["rural"]),
                             (num(s["freeway"]), s["freeway"]), (num(s["not_coded"]), s["not_coded"])])
            return table_html(cap_id, f"Pedestrian deaths per year, Florida, {y0}–{y1} (counts)", cols, rows)
        if vid == "C2":
            cols = [("County", "l"), (f"Deaths {y0}–{y1} (all roads)", "r"), ("In-scope deaths", "r"),
                    ("Person-years", "r"), ("Rate per 100,000 per year", "r"), ("Map class", "r"), ("Flag", "l")]
            rows = []
            for c in sorted(self.db["counties"], key=lambda c: (-c["deaths_all"], c["name"])):
                k = self.cls[c["fips"]]
                rows.append([(c["name"], c["name"]), (num(c["deaths_all"]), c["deaths_all"]),
                             (num(c["deaths_in_scope"]), c["deaths_in_scope"]), (num(c["person_years"]), c["person_years"]),
                             (fx(c["rate"], 2), c["rate"]), (f"{k} ({fx(self.class_range[k][0], 2)}–{fx(self.class_range[k][1], 2)})", k),
                             ("unstable" if c["unstable"] else "", int(c["unstable"]))])
            return table_html(cap_id, f"Pedestrian deaths and rates by county, {y0}–{y1}; rate = all deaths per 100,000 "
                                      f"residents per year; unstable = fewer than {UNSTABLE_BELOW} deaths", cols, rows)
        if vid == "C3":
            cols = [("Condition", "l"), ("Value", "l"), (f"Deaths {fy}", "r"), (f"Share of {num(self.n_fit)} in-scope deaths", "r")]
            rows = []
            for r in self.T["c3_single_conditions.csv"][2]:
                var, val, order, k, share, _ = r
                rows.append([(VAR_LABEL[var], None), (vlabel(val), None), (num(k), k), (pct(float(share)), float(share))])
            return table_html(cap_id, f"Share of in-scope deaths {fy} by each condition, one condition at a time", cols, rows,
                              sortable=False)
        if vid == "F1":
            return f1_table(cap_id, self.pat["primary"], self.n_fit, self.n_test, fy, ty, False)
        if vid == "F2":
            return f2_table(cap_id, self.V["F2"]["primary"]["tiles"], ty)
        if vid == "F3":
            return f3_table(cap_id, self.pat["primary"], self.years, ty, {y: self.db["per_year"][y] for y in self.years})
        if vid == "F4":
            return f4_table(cap_id, self.pat["primary"], ty, self.n_big24, self.n_other24, fy, len(self.db["counties"]) - 5)
        if vid == "A1":
            return a1_table(cap_id, self.pat["primary"], self.a1[("primary", "state")], fy, f"{y0}–{y1}", False)
        if vid == "A2":
            return a2_table(cap_id, self.pat["primary"], self.T["a2_countermeasures.csv"][2], "primary",
                            self.a1[("primary", "state")], fy, False)
        raise KeyError(vid)

    # ............................................................... write
    def csv_text(self, name: str) -> str:
        cols, units, rows = self.T[name]
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(cols)
        w.writerow(units)
        w.writerows(rows)
        return buf.getvalue()

    def write(self):
        data_dir = self.out / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        outputs = []
        for name in sorted(self.T):
            p = data_dir / name
            p.write_text(self.csv_text(name), encoding="utf-8", newline="\n")
            outputs.append(p)
        html = self.page()
        idx = self.out / "index.html"
        idx.write_text(html, encoding="utf-8", newline="\n")
        outputs.insert(0, idx)
        commit, dirty = git_commit()
        ts = self.args.timestamp or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        manifest = {
            "built_at": ts,
            "build_date_on_page": self.build_date,
            "git_commit": commit,
            "git_dirty": dirty,
            "database": self.db["database"],
            "evidence_dir": rel(self.ev),
            "yearly_all_deaths_from": self.scope_source,
            "five_most_populous_fips": self.big5,
            "inputs": {rel(p): sha256(p) for p in sorted(set(self.inputs), key=lambda p: rel(p))},
            "outputs": {rel(p) if self.out == DASH else p.relative_to(self.out).as_posix(): sha256(p) for p in outputs},
            "row_counts": {name: len(self.T[name][2]) for name in sorted(self.T)},
            "database_reads": {"v_county_rate": len(self.db["counties"]), "v_dash_pattern_county": len(self.db["cells"]),
                               "v_ped_transactions per year": len(self.db["per_year"]),
                               "v_ped_transactions per item value": sum(len(v) for v in self.db["item_counts"].values())},
            "text_equals_design": self.spec_comparison(),
        }
        # outputs keyed relative to the output directory so the check works wherever the build went
        manifest["outputs"] = {p.relative_to(self.out).as_posix(): sha256(p) for p in outputs}
        (data_dir / "build_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                                      encoding="utf-8", newline="\n")
        return idx, manifest


# ------------------------------------------------------------ html helpers
DOWNLOAD = {"C1": "c1_deaths_by_year.csv", "C2": "c2_county_rates.csv", "C3": "c3_single_conditions.csv",
            "F1": "f1_patterns.csv", "F2": "f2_trust.csv", "F3": "f3_stability.csv", "F4": "f4_county_groups.csv",
            "A1": "a1_county_by_pattern.csv", "A2": "a2_countermeasures.csv"}
FAMILY_LABEL = ["Lighting", "Crosswalk visibility enhancements", "Pedestrian hybrid beacons / RRFB",
                "Medians and refuge islands", "Road diets", "Speed limits and speed safety cameras",
                "Leading pedestrian interval", "Walkways"]


def esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def table_html(cap_id, caption, cols, rows, sortable=True, row_keys=None) -> str:
    """cols: [(label, align)]; rows: [[(text, sort value or None), ...]]. Same markup as table() in app.js."""
    h = [f'<table><caption id="{cap_id}">{esc(caption)}</caption><thead><tr>']
    for i, (label, align) in enumerate(cols):
        inner = (f'<button type="button" class="sort" data-col="{i}">{esc(label)}</button>' if sortable else esc(label))
        h.append(f'<th scope="col" class="{align}">{inner}</th>')
    h.append("</tr></thead><tbody>")
    for ri, r in enumerate(rows):
        key = f' data-key="{esc(row_keys[ri])}"' if row_keys else ""
        h.append(f"<tr{key}>")
        for i, (text, v) in enumerate(r):
            tag = "th" if i == 0 or (row_keys and i == 1) else "td"
            scope = ' scope="row"' if tag == "th" else ""
            dv = "" if v is None else f' data-v="{esc(v)}"'
            h.append(f'<{tag}{scope} class="{cols[i][1]}"{dv}>{esc(text)}</{tag}>')
        h.append("</tr>")
    h.append("</tbody></table>")
    return "".join(h)


def row_label(p, rule: bool) -> str:
    r = p["rule"]
    if rule and r:
        ante = " and ".join(vlabel(v) for _, v in parse_itemset(r["antecedent"]))
        cons = " and ".join(vlabel(v) for _, v in parse_itemset(r["consequent"]))
        return f"If {ante}, then {cons} (confidence {fx(float(r['confidence']), 2)})"
    return combo_label(p["items"])


def f1_table(cap_id, P, n_fit, n_test, fy, ty, rule) -> str:
    cols = [("#", "r"), ("Combination", "l"), (f"Share {fy}", "r"), (f"Deaths {fy}", "r"), (f"Lift {fy}", "r"),
            (f"Share {ty} (provisional)", "r"), (f"Deaths {ty}", "r"), ("95% interval", "r"), (f"Lift {ty}", "r"),
            ("Replicated", "l"), ("Flag", "l")]
    rows = [[(str(p["rank"]), p["rank"]), (row_label(p, rule), None), (pct(p["fit_support"]), p["fit_support"]),
             (f"{num(p['fit_count'])} of {num(n_fit)}", p["fit_count"]), (fx(p["fit_lift"], 2), p["fit_lift"]),
             (pct(p["obs_support"]), p["obs_support"]), (f"{num(p['obs_count'])} of {num(n_test)}", p["obs_count"]),
             (f"[{fx(p['wl'] * 100, 1)}, {fx(p['wh'] * 100, 1)}]", p["wl"]), (fx(p["obs_lift"], 2), p["obs_lift"]),
             ("replicated" if p["replicated"] else "not replicated", int(p["replicated"])),
             ("by construction" if p["by_construction"] else "", int(p["by_construction"]))] for p in P]
    return table_html(cap_id, f"The {words(len(P))} combinations: share of in-scope deaths {fy} (the prediction) and {ty} "
                              f"(observed, Wilson 95% interval); lift = observed over independence-expected share",
                      cols, rows, row_keys=[p["itemset"] for p in P])


def f2_table(cap_id, t, ty) -> str:
    cols = [("Figure", "l"), ("Value", "r"), ("95% interval or null", "r")]
    rows = [[(f"Mean {ty} error of the list", None), (f"{fx(t['mae_c'], 2)} pp", t["mae_c"]),
             (f"[{fx(t['ci_c'][0], 2)}, {fx(t['ci_c'][1], 2)}]", None)],
            [(f"Mean {ty} error assuming the conditions are unrelated", None), (f"{fx(t['mae_b'], 2)} pp", t["mae_b"]),
             (f"[{fx(t['ci_b'][0], 2)}, {fx(t['ci_b'][1], 2)}]", None)],
            [("Difference (list minus independence)", None), (f"{fx(t['diff'], 2)} pp", t["diff"]),
             (f"[{fx(t['ci_d'][0], 2)}, {fx(t['ci_d'][1], 2)}]", None)],
            [("Replication", None), (f"{t['rep']} of {t['K']}", t["rep"]),
             (f"[{fx(t['ci_rep'][0], 2)}, {fx(t['ci_rep'][1], 2)}]", None)],
            [("Rank agreement by lift (Spearman)", None), (fx(t["spearman"], 2), t["spearman"]), ("", None)],
            [(f"Share of {ty} deaths carrying at least one combination", None), (pct(t["coverage"], 0), t["coverage"]),
             ("", None)],
            [("Patterns found in the real data (permutation check)", None), (str(t["n_obs"]), t["n_obs"]),
             (f"null mean {fx(t['null_mean'], 3)}, 95th percentile {fx(t['null_p95'], 0)}; {t['n_ge']} of {t['n_res']} "
              f"shuffles reached it; p = {fx(t['p'], 3)}", None)]]
    return table_html(cap_id, "How much to trust the list: errors in percentage points of share, cluster-bootstrap 95% "
                              "intervals, and the permutation check", cols, rows, sortable=False)


def f3_table(cap_id, P, years, ty, n_year) -> str:
    cols = [("#", "r"), ("Combination", "l")]
    for y in years:
        cols += [(f"{y}{' provisional' if y == ty else ''} share (deaths of {num(n_year[y])})", "r"), (f"Lift {y}", "r")]
    cols += [("In all four fit years", "l"), ("Owes its place to", "l")]
    rows = []
    for p in P:
        r = [(str(p["rank"]), p["rank"]), (combo_label(p["items"]), None)]
        for y in years:
            lift = float(p["stab"][f"lift_{y}"])
            r += [(f"{pct(p['sup'][y])} ({num(p['cnt'][y])})", p["sup"][y]), (fx(lift, 2), lift)]
        r += [("yes" if p["present_all"] else "no", int(p["present_all"])), (p["owes"], p["owes"] or None)]
        rows.append(r)
    return table_html(cap_id, "Share of each year's in-scope deaths carrying the combination (deaths in brackets), and lift",
                      cols, rows, row_keys=[p["itemset"] for p in P])


def f4_table(cap_id, P, ty, n_big, n_other, fy, n_other_cty) -> str:
    cols = [("#", "r"), ("Combination", "l"), (f"Five most populous: share of {num(n_big)}", "r"), ("Deaths", "r"),
            ("Lift", "r"), (f"Other {n_other_cty}: share of {num(n_other)}", "r"), ("Deaths", "r"), ("Lift", "r"),
            (f"Statewide share {fy}", "r")]
    rows = []
    for p in P:
        b, o = p["grp"]["big"], p["grp"]["other"]
        rows.append([(str(p["rank"]), p["rank"]), (combo_label(p["items"]), None), (pct(b["share"]), b["share"]),
                     (num(b["k"]), b["k"]), (fx(b["lift"], 2), b["lift"]), (pct(o["share"]), o["share"]),
                     (num(o["k"]), o["k"]), (fx(o["lift"], 2), o["lift"]), (pct(p["fit_support"]), p["fit_support"])])
    return table_html(cap_id, f"{ty} share of in-scope deaths in the five most populous counties and in the other "
                              f"{n_other_cty} (provisional year)", cols, rows, row_keys=[p["itemset"] for p in P])


def a1_table(cap_id, P, a, fy, yrs, rule) -> str:
    n = a["n"]
    few = n < UNSTABLE_BELOW
    cols = [("#", "r"), ("Combination", "l"), (f"Deaths {yrs}", "r"), (f"Share of {num(n)}", "r"), ("95% interval", "r"),
            (f"Statewide share {fy}", "r")]
    rows = []
    for p, r in zip(P, a["rows"]):
        rows.append([(str(p["rank"]), p["rank"]), (row_label(p, rule), None), (num(r["k"]), r["k"]),
                     ("too few to rank", None) if few else (pct(r["share"]), r["share"]),
                     ("", None) if few else (f"[{fx(r['wl'] * 100, 1)}, {fx(r['wh'] * 100, 1)}]", r["wl"]),
                     (pct(p["fit_support"]), p["fit_support"])])
    return table_html(cap_id, f"{a['name']}: in-scope deaths {yrs} carrying each combination, share with Wilson 95% interval"
                              f"{' (fewer than 20 deaths: shares not shown)' if few else ''}", cols, rows,
                      row_keys=[p["itemset"] for p in P])


def a2_table(cap_id, P, mrows, lst, a, fy, rule) -> str:
    by_rank = {p["rank"]: (p, a["rows"][i]) for i, p in enumerate(P)}
    few = a["n"] < UNSTABLE_BELOW
    cols = [("#", "r"), ("Combination", "l"), (f"Statewide share {fy}", "r"), ("Selected area: share (deaths)", "r")] + \
           [(f, "c") for f in FAMILY_LABEL]
    rows, keys = [], []
    for m in mrows:
        if m[0] != lst:
            continue
        p, r = by_rank[m[1]]
        area = (f"too few to rank ({num(r['k'])})", None) if few else (f"{pct(r['share'])} ({num(r['k'])})", r["share"])
        rows.append([(str(p["rank"]), p["rank"]), (row_label(p, rule), None), (pct(p["fit_support"]), p["fit_support"]), area]
                    + [("●" if m[4 + i] else "", m[4 + i]) for i in range(8)])
        keys.append(p["itemset"])
    return table_html(cap_id, f"Candidate countermeasure families (● = designed for one of the conditions); area: {a['name']}",
                      cols, rows, row_keys=keys)


# --------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dsn", help="libpq connection string (default: PG* environment variables, database ped_safety)")
    ap.add_argument("--evidence-dir", default=str(ROOT / "docs" / "evidence" / "week11"),
                    help="Week 11 evidence directory (default docs/evidence/week11)")
    ap.add_argument("--profile", default=str(ROOT / "docs" / "profile" / "02_unit_of_observation.csv"),
                    help="all deaths per year by scope class: the Week 6 profile CSV (default), or 'db' to count them in the "
                         "database (pedestrian joined to crash; used for the synthetic build)")
    ap.add_argument("--out", default=str(DASH), help="output directory (default dashboard/)")
    ap.add_argument("--build-date", help="date printed on the page (default: SOURCE_DATE_EPOCH, else today)")
    ap.add_argument("--timestamp", help="build time written to the manifest (default: now)")
    args = ap.parse_args()

    b = Build(args)
    if args.build_date:
        b.build_date = args.build_date
    elif os.environ.get("SOURCE_DATE_EPOCH"):
        b.build_date = datetime.fromtimestamp(int(os.environ["SOURCE_DATE_EPOCH"]), timezone.utc).date().isoformat()
    else:
        b.build_date = datetime.now().date().isoformat()
    b.load()
    b.reconcile()
    b.patterns()
    b.county_counts()
    b.tables()
    b.texts()
    idx, manifest = b.write()
    size = idx.stat().st_size
    print(f"database {manifest['database']}; evidence {manifest['evidence_dir']}; yearly totals from {manifest['yearly_all_deaths_from']}")
    print(f"wrote {idx} ({size:,} bytes) and {len(b.T)} tables in {b.out / 'data'}")
    diffs = [k for k, v in manifest["text_equals_design"].items() if not v]
    print(f"texts equal to the design wording: {len(manifest['text_equals_design']) - len(diffs)} of "
          f"{len(manifest['text_equals_design'])}" + (f"; differ: {', '.join(diffs)}" if diffs else ""))


if __name__ == "__main__":
    main()
