#!/usr/bin/env python3
"""Check a built dashboard (dashboard/build_dashboard.py output) against the design and the evidence.

Standard library only; no database needed. Verifies, for the directory given by --dir:

  1. index.html exists and makes no network request: no http(s) or protocol-relative URL in a
     src or href of script, link, img, iframe, source, audio, video or object, no CSS url() or
     @import of a remote file, no fetch / XMLHttpRequest / WebSocket / import() in the script;
  2. the nine views are present in the order of dashboard/views.csv, each a section with an h3
     sentence title, a non-empty alternative-text paragraph before the chart, a chart group whose
     aria-label is the title and whose aria-describedby points at that paragraph (A2 is itself a
     table), an annotation, a table with a caption and scoped th headers, a download button for
     its CSV, the short source line and the limitation blocks listed in views.csv; the stage
     headings run context -> finding -> action;
  3. every limitation block carries the text of dashboard/limitations.csv with its numbers
     masked, and exactly that text when the build used docs/evidence/week11 (the real evidence);
  4. the CSS variables and every hex color in the page are colors of dashboard/palette_roles.csv
     or dashboard/palette.csv, and each role's variable carries the role's hex value;
  5. no title or alternative text, in the page or in any list or county variant embedded in it,
     uses the words the design forbids ("most dangerous", "risk", "prevent", "cause");
  6. the CSV texts embedded in the page are byte-for-byte the files in data/;
  7. the F1, F2, F3 and F4 tables equal the evidence files (recomputed from --evidence-dir, by
     default the directory named in the manifest), the static F1 table prints the evidence values,
     and the statewide A1 counts equal fit_count + obs_count of the evidence;
  8. every share column has its count column; in A1 no share or interval is present for an area
     with fewer than 20 in-scope deaths, and every such area's texts say "too few to rank";
  9. no column name in any output is a person-level field and no output mentions one;
 10. the SHA-256 of every output file equals the manifest.

    python tests/check_dashboard_build.py
    python tests/check_dashboard_build.py --dir data/interim/dashboard_synthetic --evidence-dir docs/evidence/week11_synthetic

Prints PASS/FAIL per check and a total; exit code 1 on any failure.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "dashboard"
FORBIDDEN = ["most dangerous", "risk", "prevent", "cause"]
PERSON_FIELDS = {"st_case", "per_no", "veh_no", "latitude", "longitud", "age", "sex", "tway_id", "drinking",
                 "inj_sev", "str_veh", "geoid10", "age_group", "alcohol_stratum", "hit_and_run"}
LISTS = {"primary": ("patterns_topk.csv", "stability_by_year.csv", "subgroup_county.csv", "results", "patterns_rules.csv"),
         "roadway": ("patterns_topk_roadway.csv", "stability_by_year_roadway.csv", "subgroup_county_roadway.csv",
                     "roadway_topk", "patterns_rules_roadway.csv")}
UNSTABLE_BELOW = 20


class Report:
    def __init__(self) -> None:
        self.passed = 0
        self.failures: list[str] = []

    def check(self, ok: bool, message: str) -> None:
        print(("  PASS  " if ok else "  FAIL  ") + message)
        if ok:
            self.passed += 1
        else:
            self.failures.append(message)


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def data_csv(text: str) -> tuple[list[str], list[str], list[dict[str, str]]]:
    rows = list(csv.reader(io.StringIO(text)))
    cols, units = rows[0], rows[1]
    return cols, units, [dict(zip(cols, r)) for r in rows[2:]]


def close(a, b, tol=5e-7) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except ValueError:
        return False


def fx(x: float, d: int) -> str:
    from decimal import ROUND_HALF_UP, Decimal
    return format(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP), "f")


NUMBER_WORDS = ("zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
                "sixteen|seventeen|eighteen|nineteen|twenty")


def mask(s: str) -> str:
    """Numbers (digits or words up to twenty) become #, so a text can be compared with the design's wording."""
    s = re.sub(r"\d[\d,.]*", "#", s)
    s = re.sub(rf"\b({NUMBER_WORDS})\b", "#", s)
    return re.sub(r"(all #|# of #)", "#", s)


# ------------------------------------------------------------------ HTML model
class Page(HTMLParser):
    """Collects the elements the checks need, with their text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []          # every start tag with attributes
        self.sections: list[dict] = []
        self.stack: list[tuple[str, dict]] = []
        self.capture: list[list] = []                    # [tag, attrs, text parts, depth]
        self.h2: list[str] = []
        self.style = ""
        self.scripts: list[str] = []
        self._in = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag in ("style", "script"):
            self._in = (tag, a)
            return
        if tag == "section" and "view" in a.get("class", ""):
            self.sections.append(dict(attrs=a, items=[], tables=[], lims=[], buttons=[], th=[], captions=[], order=[]))
        sec = self.sections[-1] if self.sections and self.stack_has_section() else None
        if sec is not None:
            sec["order"].append((tag, a))
            if tag == "aside":
                sec["lims"].append(a.get("data-limitation"))
            if tag == "button":
                sec["buttons"].append(a)
            if tag == "th":
                sec["th"].append(a)
            if tag == "table":
                sec["tables"].append(a)
        if tag in ("h2", "h3", "p", "caption", "aside", "td", "th"):
            self.capture.append([tag, a, [], sec])
        if tag != "br" and tag not in ("meta", "input", "link", "img", "line", "path", "rect", "circle"):
            self.stack.append((tag, a))

    def stack_has_section(self) -> bool:
        return any(t == "section" for t, _ in self.stack) or (self.stack and self.stack[-1][0] == "section")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._in = None
            return
        for i in range(len(self.capture) - 1, -1, -1):
            if self.capture[i][0] == tag:
                t, a, parts, sec = self.capture.pop(i)
                text = " ".join("".join(parts).split())
                if t == "h2":
                    self.h2.append(text)
                elif sec is not None:
                    sec["items"].append((t, a, text))
                for c in self.capture:
                    c[2].append(" " + text + " ")
                break
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._in:
            if self._in[0] == "style":
                self.style += data
            elif self._in[1].get("type") != "application/json":
                self.scripts.append(data)
            else:
                self.json_text = data
            return
        if self.capture:
            self.capture[-1][2].append(data)


# ---------------------------------------------------------------------- checks
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=str(DASH), help="built dashboard directory (default dashboard/)")
    ap.add_argument("--evidence-dir", help="evidence to recompute F1-F4 from (default: the one named in the manifest)")
    args = ap.parse_args()
    d = Path(args.dir).resolve()
    r = Report()

    idx, man_path = d / "index.html", d / "data" / "build_manifest.json"
    print("0. Files")
    r.check(idx.exists(), f"{idx.name} exists in {d}")
    r.check(man_path.exists(), "data/build_manifest.json exists")
    if not idx.exists() or not man_path.exists():
        finish(r)
    html = idx.read_text(encoding="utf-8")
    man = json.loads(man_path.read_text(encoding="utf-8"))
    ev = Path(args.evidence_dir).resolve() if args.evidence_dir else (ROOT / man["evidence_dir"]).resolve()
    real = ev == (ROOT / "docs" / "evidence" / "week11").resolve()
    print(f"   built from database {man['database']}, evidence {man['evidence_dir']}; checking against {ev}")

    page = Page()
    page.feed(html)
    data = json.loads(page.json_text)
    views_spec = sorted(read_csv(DASH / "views.csv"), key=lambda v: int(v["order"]))
    lims_spec = {l["id"]: l["text"] for l in read_csv(DASH / "limitations.csv")}

    # 1 ------------------------------------------------------------------ network
    print("1. No network requests")
    remote = re.compile(r"^\s*(https?:)?//", re.I)
    bad = [(t, a) for t, a in page.tags if t in ("script", "link", "img", "iframe", "source", "audio", "video", "embed", "object", "track")
           for k in ("src", "href", "data", "srcset") if a.get(k) and remote.match(a[k])]
    r.check(not bad, "no script, link, img, iframe or media element loads a remote URL" + (f": {bad[:3]}" if bad else ""))
    r.check(not re.search(r"url\(\s*['\"]?(https?:)?//", page.style, re.I) and "@import" not in page.style,
            "the stylesheet imports nothing and loads no remote url()")
    js = "\n".join(page.scripts)
    hits = [w for w in ("fetch(", "XMLHttpRequest", "WebSocket", "import(", "sendBeacon", "EventSource") if w in js]
    r.check(not hits, "the script makes no fetch, XMLHttpRequest, WebSocket, beacon or dynamic import" + (f": {hits}" if hits else ""))
    r.check(sum(1 for t, a in page.tags if t == "script" and a.get("type") != "application/json") == 1
            and not any(t == "script" and a.get("src") for t, a in page.tags), "one inline script, no external script")
    r.check(not any(t == "link" and "stylesheet" in a.get("rel", "") for t, a in page.tags), "no external stylesheet")

    # 2 ------------------------------------------------------------------ views
    print("2. Nine views in the designed order, each complete")
    ids = [s["attrs"].get("data-view") for s in page.sections]
    r.check(ids == [v["view_id"] for v in views_spec], f"views in order {ids}")
    stages = [h.split(":")[0].lower() for h in page.h2 if ":" in h][:3]
    r.check(stages == ["context", "finding", "action"], f"stage headings run context -> finding -> action ({stages})")
    for v, s in zip(views_spec, page.sections):
        vid = v["view_id"]
        items = s["items"]
        h3 = [t for tag, a, t in items if tag == "h3"]
        title = h3[0].replace(vid, "", 1).strip() if h3 else ""
        r.check(bool(title) and len(title.split()) >= 4, f"{vid} has an h3 sentence title")
        alt = [t for tag, a, t in items if tag == "p" and a.get("id") == f"alt-{vid}"]
        r.check(bool(alt and alt[0].strip()), f"{vid} has a non-empty alternative-text paragraph")
        order = [(t, a) for t, a in s["order"]]
        pos_alt = next((i for i, (t, a) in enumerate(order) if a.get("id") == f"alt-{vid}"), None)
        if vid != "A2":
            chart = next(((i, a) for i, (t, a) in enumerate(order) if a.get("id") == f"chart-{vid}"), (None, {}))
            r.check(chart[0] is not None and pos_alt is not None and pos_alt < chart[0],
                    f"{vid} chart follows its finding paragraph")
            ca = chart[1]
            r.check(ca.get("role") == "group" and ca.get("tabindex") == "0" and ca.get("aria-describedby") == f"alt-{vid}"
                    and " ".join(ca.get("aria-label", "").split()) == title,
                    f"{vid} chart is one tab stop (role group) named by its title and described by the paragraph")
        ann = [t for tag, a, t in items if tag == "p" and a.get("id") == f"annotation-{vid}"]
        r.check(bool(ann and ann[0].strip()), f"{vid} has an annotation")
        caps = [t for tag, a, t in items if tag == "caption"]
        col_th = [a for a in s["th"] if a.get("scope") == "col"]
        r.check(len(s["tables"]) == 1 and bool(caps and caps[0]) and len(col_th) >= 3
                and all(a.get("scope") in ("col", "row") for a in s["th"]),
                f"{vid} has a table with a caption and scoped th headers")
        dl = [a for a in s["buttons"] if "download" in a.get("class", "")]
        r.check(len(dl) == 1 and dl[0].get("data-file") in data["csv"] and (d / "data" / dl[0]["data-file"]).exists(),
                f"{vid} has a Download CSV button for {dl[0].get('data-file') if dl else '?'}")
        want = [x.strip() for x in v["limitation_ids"].split(";")]
        got = [l for l in s["lims"] if l != "note"]
        r.check(got == want, f"{vid} carries limitation blocks {want} beside it (found {got})")
        short = [t for tag, a, t in items if tag == "p" and "source-short" in a.get("class", "")]
        r.check(bool(short) and short[0].startswith("Source: FARS"), f"{vid} has the short source line")

    # 3 ------------------------------------------------------------------ limitation text
    print("3. Limitation text")
    lim_text = {}
    for s in page.sections:
        for tag, a, t in s["items"]:
            if tag == "aside" and a.get("data-limitation", "note") != "note":
                lim_text.setdefault(a["data-limitation"], set()).add(t.split(" ", 1)[1] if " " in t else t)
    for lid, spec in lims_spec.items():
        texts = lim_text.get(lid, set())
        if lid == "L9":
            texts = texts | {data["text"]["limitations"]["L9"]}
        r.check(len(texts) == 1 and mask(next(iter(texts))) == mask(spec),
                f"{lid} text has the design's wording (numbers masked)")
        if real:
            r.check(texts == {spec}, f"{lid} text equals limitations.csv exactly (real evidence)")
    r.check("L9" in html and data["text"]["limitations"]["L9"] in html, "L9 is also in the methods footer")

    # 4 ------------------------------------------------------------------ colors
    print("4. Colors only from the palette")
    roles = read_csv(DASH / "palette_roles.csv")
    allowed = {x["hex"].lower() for x in roles}
    for p in read_csv(DASH / "palette.csv"):
        allowed |= {p["foreground"].lower(), p["background"].lower()}
    found = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", html)}
    r.check(found <= allowed, f"every hex color in the page is a palette color ({len(found)} used)"
            + (f"; not in the palette: {sorted(found - allowed)}" if found - allowed else ""))
    r.check(not re.search(r"#[0-9a-fA-F]{3}\b(?![0-9a-fA-F])", page.style) and not re.search(r"\brgba?\(|\bhsla?\(", html),
            "no short hex, rgb() or hsl() colors")
    css_vars = {k: v.lower() for k, v in re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", page.style)}
    expect = {"series-1": "series 1", "series-2": "series 2", "context": "context gray", "ink": "primary ink",
              "ink-2": "secondary ink", "surface": "surface"}
    for var, role in expect.items():
        hexv = next(x["hex"].lower() for x in roles if x["role"].startswith(role))
        r.check(css_vars.get(var) == hexv, f"--{var} = {hexv} ({role})")
    ramp = [x["hex"].lower() for x in roles if x["kind"] == "ramp_map"]
    heat = [x["hex"].lower() for x in roles if x["kind"] == "ramp_heat"]
    r.check([css_vars.get(f"ramp-{i}") for i in range(1, 6)] == ramp, "--ramp-1..5 equal the map ramp")
    r.check([css_vars.get(f"heat-{i}") for i in range(1, 5)] == heat, "--heat-1..4 equal the heat-table ramp")
    r.check("color-scheme: light" in page.style and "prefers-reduced-motion" in page.style and "@media print" in page.style,
            "color-scheme light, reduced-motion and print rules are declared")
    r.check(bool(re.search(r":focus-visible\s*\{[^}]*outline:\s*2px solid var\(--ink\);\s*outline-offset:\s*2px", page.style)),
            "focus ring: 2 px primary ink with a 2 px offset")

    # 5 ------------------------------------------------------------------ forbidden words
    print("5. Forbidden words absent from titles and alternative text")
    texts = []
    V = data["text"]["views"]

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("title", "alt") and isinstance(v, str):
                    texts.append((path + "." + k, v))
                else:
                    walk(v, path + "." + k)
    walk(V)
    for s in page.sections:
        for tag, a, t in s["items"]:
            if tag == "h3" or (tag == "p" and a.get("id", "").startswith("alt-")):
                texts.append((s["attrs"]["data-view"] + " page", t))
    pat = re.compile(r"\b(most dangerous|risks?|prevent\w*|caus\w*)\b", re.I)
    bad = [(p, pat.search(t).group(0)) for p, t in texts if pat.search(t)]
    r.check(not bad, f"{len(texts)} titles and alternative texts avoid {FORBIDDEN}" + (f": {bad[:4]}" if bad else ""))

    # 6 ------------------------------------------------------------------ embedded data
    print("6. Embedded data equal the files in data/")
    files = sorted(p.name for p in (d / "data").glob("*.csv"))
    r.check(sorted(data["csv"]) == files, f"the page embeds exactly the {len(files)} CSV files")
    for name in files:
        r.check(data["csv"].get(name) == (d / "data" / name).read_text(encoding="utf-8"), f"embedded {name} is byte-identical")
    T = {name: data_csv(data["csv"][name]) for name in data["csv"]}
    for name, (cols, units, rows) in T.items():
        r.check(len(units) == len(cols) and all(u.strip() for u in units), f"{name} has a units row for every column")

    # 7 ------------------------------------------------------------------ evidence
    print(f"7. F1-F4 equal the evidence in {ev.relative_to(ROOT) if ev.is_relative_to(ROOT) else ev}")
    summary = json.loads((ev / "results_summary.json").read_text(encoding="utf-8"))
    k = int(summary["locked_params"]["top_k"])
    f1 = T["f1_patterns.csv"][2]
    f3 = T["f3_stability.csv"][2]
    f4 = T["f4_county_groups.csv"][2]
    f2 = {(x["list"], x["measure"]): x for x in T["f2_trust.csv"][2]}
    for lst, (topk_f, stab_f, sub_f, key, rules_f) in LISTS.items():
        topk = read_csv(ev / topk_f)
        mine = [x for x in f1 if x["list"] == lst]
        ok = len(mine) == len(topk) == k and all(
            m["itemset"] == t["itemset"] and m["rank"] == t["rank"] and m["fit_count"] == t["fit_count"]
            and m["obs_count"] == t["obs_count"]
            and all(close(m[c], t[c]) for c in ("fit_support", "fit_lift", "obs_support", "obs_lift", "obs_wilson_low", "obs_wilson_high"))
            and (m["replicated"] == "yes") == (t["replicated"].lower() == "true")
            and (m["expected_by_construction"] == "yes") == (t["expected_by_construction"].lower() == "true")
            for m, t in zip(mine, topk))
        r.check(ok, f"F1 {lst}: {len(mine)} patterns equal {topk_f} (counts, shares, lifts, Wilson bounds, flags)")
        n_fit, n_test = int(summary["n_fit_rows"]), int(summary["n_test_rows"])
        r.check(all(x["fit_denominator"] == str(n_fit) and x["obs_denominator"] == str(n_test) for x in mine),
                f"F1 {lst}: denominators {n_fit} and {n_test} equal results_summary.json")
        rules = read_csv(ev / rules_f)
        best = {}
        for x in sorted(rules, key=lambda x: (-float(x["confidence"]), -float(x["rule_lift"]), x["antecedent"], x["consequent"])):
            best.setdefault(x["itemset"], x)
        r.check(all((m["rule_antecedent"], m["rule_consequent"]) == ((best[m["itemset"]]["antecedent"], best[m["itemset"]]["consequent"])
                     if m["itemset"] in best else ("", "")) for m in mine),
                f"F1 {lst}: rule-as-sentence uses the highest-confidence rule of {rules_f}")
        res = summary[key][f"top_{k}"]
        ok = all(close(f2[(lst, m)]["value"], res[m], 5e-7) for m in
                 ("mae_pp_candidate", "mae_pp_baseline", "mae_pp_difference", "replication_rate", "spearman_rank", "coverage"))
        ok &= all(close(f2[(lst, m)]["ci95_low"], res["ci95"][m][0]) and close(f2[(lst, m)]["ci95_high"], res["ci95"][m][1])
                  for m in res["ci95"])
        r.check(ok, f"F2 {lst}: errors, replication, Spearman, coverage and intervals equal results_summary.json[{key}]")
        stab = {x["itemset"]: x for x in read_csv(ev / stab_f)}
        mine3 = [x for x in f3 if x["list"] == lst]
        years = [int(c.split("_")[1]) for c in T["f3_stability.csv"][0] if c.startswith("support_")]
        ok = len(mine3) == k and all(
            all(close(m[f"support_{y}"], stab[m["itemset"]][f"support_{y}"]) and close(m[f"lift_{y}"], stab[m["itemset"]][f"lift_{y}"])
                and int(m[f"count_{y}"]) == round(float(m[f"support_{y}"]) * int(m[f"denominator_{y}"])) for y in years)
            and (m["present_in_all_fit_years"] == "yes") == (stab[m["itemset"]]["present_in_all_fit_years"].lower() == "true")
            for m in mine3)
        r.check(ok, f"F3 {lst}: yearly shares, lifts, counts and the all-years flag equal {stab_f}")
        sub = read_csv(ev / sub_f)
        mine4 = [x for x in f4 if x["list"] == lst]
        ok = len(mine4) == len(sub) and all(
            m["itemset"] == s["itemset"] and m["county_group"] == s["group"] and m["group_deaths"] == s["n_rows"]
            and close(m["share"], s["observed_support"]) and close(m["lift"], s["observed_lift"])
            and close(m["statewide_fit_share"], s["predicted_candidate"])
            and int(m["deaths_with_pattern"]) == round(float(s["observed_support"]) * int(s["n_rows"]))
            for m, s in zip(mine4, sub))
        r.check(ok, f"F4 {lst}: group shares, counts, lifts and predictions equal {sub_f}")
        a1 = {x["rank"]: int(x["deaths_with_pattern"]) for x in T["a1_county_by_pattern.csv"][2] if x["list"] == lst and x["area"] == "state"}
        r.check(all(a1.get(t["rank"]) == int(t["fit_count"]) + int(t["obs_count"]) for t in topk),
                f"A1 {lst}: statewide counts 2020-2024 equal fit_count + obs_count of {topk_f}")
    perm = {x["statistic"]: x for x in read_csv(ev / "permutation_summary.csv")}
    r.check(all(close(f2[("both", "permutation_" + s)]["value"], perm[s]["observed"]) and
                close(f2[("both", "permutation_" + s)]["p_value_one_sided"], perm[s]["p_value_one_sided"]) and
                f2[("both", "permutation_" + s)]["count_null_ge_observed"] == str(int(float(perm[s]["count_null_ge_observed"])))
                for s in perm), "F2 permutation rows equal permutation_summary.csv")
    # static F1 table prints the evidence values
    sec = next(s for s in page.sections if s["attrs"]["data-view"] == "F1")
    cells = [t for tag, a, t in sec["items"] if tag in ("td", "th")]
    topk = read_csv(ev / "patterns_topk.csv")
    want = []
    for t in topk:
        want += [fx(float(t["fit_support"]) * 100, 1) + "%", fx(float(t["obs_support"]) * 100, 1) + "%",
                 f"[{fx(float(t['obs_wilson_low']) * 100, 1)}, {fx(float(t['obs_wilson_high']) * 100, 1)}]",
                 f"{int(t['obs_count']):,} of {int(summary['n_test_rows']):,}"]
    r.check(all(w in cells for w in want), "the static F1 table prints every share, interval and count of patterns_topk.csv")
    r.check(V["F2"]["primary"]["annotation"].count(fx(summary["results"][f"top_{k}"]["mae_pp_candidate"], 2) + " pp") == 1,
            "the F2 annotation quotes the list's error from results_summary.json")
    c1 = T["c1_deaths_by_year.csv"][2]
    test_year = int(summary["split"]["test_year"])
    r.check(int(next(x for x in c1 if x["year"] == str(test_year))["deaths_in_scope"]) == int(summary["n_test_rows"])
            and sum(int(x["deaths_in_scope"]) for x in c1 if int(x["year"]) != test_year) == int(summary["n_fit_rows"]),
            "C1 in-scope counts agree with the experiment's fit and test rows")

    # 8 ------------------------------------------------------------------ shares, counts, guard
    print("8. Every share has its count; the under-20 guard holds")
    pairs = {"c3_single_conditions.csv": [("share", "deaths")], "f1_patterns.csv": [("fit_support", "fit_count"), ("obs_support", "obs_count")],
             "f4_county_groups.csv": [("share", "deaths_with_pattern")], "a1_county_by_pattern.csv": [("share", "deaths_with_pattern")],
             "f3_stability.csv": [(f"support_{y}", f"count_{y}") for y in years]}
    for name, pp in pairs.items():
        rows = T[name][2]
        r.check(all(x[c] != "" for x in rows for s_, c in pp if x[s_] != ""), f"{name}: every share has its count")
    a1rows = T["a1_county_by_pattern.csv"][2]
    small = [x for x in a1rows if int(x["area_deaths_in_scope"]) < UNSTABLE_BELOW]
    big = [x for x in a1rows if int(x["area_deaths_in_scope"]) >= UNSTABLE_BELOW]
    r.check(bool(small) and all(x["share"] == x["wilson_low"] == x["wilson_high"] == "" and x["too_few_to_rank"] == "yes" for x in small),
            f"A1: no share or interval for the {len({x['area'] for x in small})} areas under {UNSTABLE_BELOW} in-scope deaths")
    r.check(all(x["share"] != "" and x["too_few_to_rank"] == "no" and
                close(x["share"], int(x["deaths_with_pattern"]) / int(x["area_deaths_in_scope"]), 1e-6) for x in big),
            "A1: every other area has share = count / in-scope deaths")
    smalls = {x["area"] for x in small}
    ok = all("too few to rank" in V["A1"][lst][a]["annotation"] and "%" not in V["A1"][lst][a]["annotation"]
             and "%" not in V["A1"][lst][a]["title"] for lst in V["A1"] for a in smalls)
    r.check(ok, "A1: the texts of every small area say 'too few to rank' and quote no share")
    c2 = T["c2_county_rates.csv"][2]
    r.check(len(c2) == 67 and all((x["unstable_rate"] == "yes") == (int(x["deaths_all"]) < UNSTABLE_BELOW) for x in c2),
            "C2: 67 counties, unstable exactly when fewer than 20 deaths")

    # 9 ------------------------------------------------------------------ person-level
    print("9. No person-level field")
    allcols = {c.lower() for name in T for c in T[name][0]}
    r.check(not (allcols & PERSON_FIELDS), f"no CSV column is a person-level field ({len(allcols)} distinct columns)")
    keys = set()

    def keys_of(o):
        if isinstance(o, dict):
            for kk, vv in o.items():
                keys.add(kk.lower())
                keys_of(vv)
        elif isinstance(o, list):
            for vv in o:
                keys_of(vv)
    keys_of(data)
    r.check(not (keys & PERSON_FIELDS), "no key of the embedded data is a person-level field")
    low = html.lower() + "".join(data["csv"].values()).lower()
    hits = [w for w in ("st_case", "per_no", "latitude", "longitud", "tway_id", "veh_no") if w in low]
    r.check(not hits, "no output mentions st_case, per_no, latitude, longitud, tway_id or veh_no" + (f": {hits}" if hits else ""))

    # 10 ----------------------------------------------------------------- manifest
    print("10. Manifest hashes")
    for rel_path, h in sorted(man["outputs"].items()):
        p = d / rel_path
        r.check(p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == h, f"{rel_path} matches its SHA-256 in the manifest")
    r.check(set(man["outputs"]) == {"index.html"} | {f"data/{f}" for f in files}, "the manifest lists every output")
    for rel_path, h in sorted(man["inputs"].items()):
        if rel_path.startswith(man["evidence_dir"]):
            p = ROOT / rel_path
            r.check(p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == h, f"input {rel_path} is unchanged since the build")
    finish(r)


def finish(r: Report) -> None:
    print()
    total = r.passed + len(r.failures)
    print(f"{total} checks: {r.passed} passed, {len(r.failures)} failed.")
    if r.failures:
        sys.exit(1)
    print("All checks passed: the built dashboard matches the design and the evidence.")


if __name__ == "__main__":
    main()
