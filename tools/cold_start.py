"""cold_start.py - rebuild everything from a fresh clone and compare the outputs with the committed ones.

This is the cold-start test of the final package. It is meant to be run in a NEW clone of the
repository, in a NEW Python environment, against a PostgreSQL 16 server that has none of the
project's databases:

    git clone https://github.com/Sor1na/florida-pedestrian-patterns.git && cd florida-pedestrian-patterns
    python -m venv .venv && .venv/Scripts/activate          # Linux/macOS: source .venv/bin/activate
    pip install -r requirements.lock                        # or requirements.txt
    python tools/cold_start.py                              # synthetic inputs only: needs no download
    python tools/cold_start.py --real                       # also the real files in data/raw/ (see docs/SOURCES.md)

What it does, in order (every step writes NN_<step>.log to the output folder):

    00 environment   Python, platform, PostgreSQL server, Git commit, installed packages against requirements.lock
    01 static        sample records, code lists, dashboard specification, pinned sources against the manifest
    02 database      build the schema, load the fixture, 56 constraint tests, sample queries
    03 scenarios     the six pipeline scenarios on synthetic inputs (run, rerun, two failures, kill, restart)
    04 traces        one normal and one edge-case record through the pipeline
    05 experiment    prepare, tune, test on the synthetic load
    06 dashboard     build the dashboard from the synthetic load and check the build
    07 real          (--real) check the raw files against their pins, profile them, load them twice (run and rerun), run the cleaning-rule
                     tests, re-run the experiment into a scratch folder, measure storage, rebuild the dashboard
    08 compare       reproduced outputs against the committed ones -> comparison.csv, SUMMARY.md

The comparison baseline is the committed blob (git show HEAD:<path>), so the test fails when a
reproduced data file differs from what the repository claims. Data files (CSV) are compared byte for
byte after line-ending normalisation; JSON after removing the keys that must differ between runs
(commit, timestamps, durations); logs by the facts they exist to record (test totals, content
fingerprints, scenario checks), because their lines carry timestamps.

It creates and DROPS only databases named <prefix>_fixture, <prefix>_week7 and <prefix>_real
(default prefix ped_cold). Connection settings come from the PG* environment variables; no password
is read or stored. Steps 02-05 rewrite evidence logs under docs/evidence/ in place, exactly as
tests/run_all.sh and CI do, which is why this belongs in a throwaway clone. With --real, the
experiment is re-run into data/interim/cold_start/ (git-ignored): docs/evidence/week11/ and
analysis/locked_params.json are never touched, and the one-run record of the 2024 test stays as it is.

Exit code 0: every step ran and every comparison matched. Exit code 1 otherwise.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOLATILE_KEYS = {"git_commit", "git_dirty", "timestamp", "seconds", "database", "transactions_file",
                 "evidence_dir", "started", "finished", "python", "platform", "versions"}
SYN_EXP = ["--locked", "data/interim/experiment/locked_params_synthetic.json",
           "--transactions", "data/interim/experiment/transactions_synthetic.csv"]


def scrub_paths(text: str) -> str:
    """Keep machine-specific folders (user name, temp folders) out of the committed logs."""
    for real, shown in ((str(ROOT), "<repo>"), (str(Path(sys.executable).parent), "<python>"), (str(Path.home()), "<home>")):
        for variant in {real, real.replace("\\", "/"), real.replace("/", "\\")}:
            text = text.replace(variant, shown)
    return text


class Run:
    def __init__(self, out: Path, env: dict):
        self.out, self.env = out, env
        self.steps: list[dict] = []          # one row per step
        self.rows: list[dict] = []           # one row per comparison
        self.notes: list[str] = []           # reported facts that are not comparisons

    def step(self, name: str, cmds: list[list[str]], env_extra: dict | None = None, capture_to: Path | None = None) -> bool:
        """Run commands in order, log them, stop at the first failure."""
        log = self.out / f"{name}.log"
        env = {**self.env, **(env_extra or {})}
        t0, ok = time.time(), True
        with log.open("w", encoding="utf-8", newline="\n") as fh:
            for cmd in cmds:
                fh.write("$ " + scrub_paths(" ".join(cmd)) + "\n")
                fh.flush()
                p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                text = scrub_paths(p.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n"))
                if capture_to is not None and cmd is cmds[-1]:
                    capture_to.write_text(text, encoding="utf-8", newline="\n")
                fh.write(text)
                fh.write(f"[exit code {p.returncode}]\n\n")
                if p.returncode != 0:
                    ok = False
                    break
        secs = round(time.time() - t0, 1)
        self.steps.append({"step": name, "ok": ok, "seconds": secs, "log": log.name})
        print(f"{'ok  ' if ok else 'FAIL'}  {name}  ({secs} s)", flush=True)
        return ok

    def compare(self, scope: str, item: str, method: str, committed, reproduced, note: str = "") -> None:
        same = committed is not None and committed == reproduced
        self.rows.append({"scope": scope, "item": item, "method": method,
                          "committed": "" if committed is None else str(committed),
                          "reproduced": "" if reproduced is None else str(reproduced),
                          "result": "identical" if same else "DIFFERENT", "note": note})


def norm(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def sha(b: bytes | None) -> str | None:
    return None if b is None else hashlib.sha256(norm(b)).hexdigest()[:16]


def committed(path: str) -> bytes | None:
    """The file as committed (HEAD), or None if it is not in the repository."""
    p = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout if p.returncode == 0 else None


def on_disk(path: str | Path) -> bytes | None:
    p = ROOT / path
    return p.read_bytes() if p.is_file() else None


def scrub(obj):
    """Drop the JSON keys that must differ between two runs of the same code on the same data."""
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in sorted(obj.items()) if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    return obj


def json_digest(b: bytes | None) -> str | None:
    if b is None:
        return None
    return hashlib.sha256(json.dumps(scrub(json.loads(b.decode("utf-8"))), sort_keys=True).encode()).hexdigest()[:16]


def find(pattern: str, b: bytes | None, last: bool = True) -> str | None:
    if b is None:
        return None
    m = re.findall(pattern, b.decode("utf-8", errors="replace"))
    if not m:
        return None
    return m[-1] if last else m[0]


def constraint_totals(b: bytes | None) -> str | None:
    if b is None:
        return None
    m = re.search(r"===== Summary =====\s*\n[^\n]*\n[-+]+\n\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)", norm(b).decode("utf-8", "replace"))
    return None if not m else "tests {} passed {} failed {}".format(*m.groups())


def compare_files(run: Run, scope: str, committed_dir: str, reproduced_dir: str, names: list[str]) -> None:
    for name in names:
        a, b = committed(f"{committed_dir}/{name}"), on_disk(f"{reproduced_dir}/{name}")
        if name.endswith(".json"):
            run.compare(scope, f"{committed_dir}/{name}", "JSON without commit, timestamps, durations (sha256/16)",
                        json_digest(a), json_digest(b))
        else:
            run.compare(scope, f"{committed_dir}/{name}", "bytes after line-ending normalisation (sha256/16)", sha(a), sha(b))


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode().strip()


def tracked(prefix: str, suffix: str) -> list[str]:
    return sorted(Path(p).name for p in git("ls-files", prefix).splitlines() if p.endswith(suffix))


def environment(run: Run, py: str, clean: bool) -> None:
    lines = [f"date (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
             f"platform: {platform.platform()}",
             f"python: {sys.version.split()[0]}",
             f"git commit: {git('rev-parse', 'HEAD')}",
             f"git branch: {git('rev-parse', '--abbrev-ref', 'HEAD')}",
             f"working tree clean before the run: {clean}"]
    p = subprocess.run(["psql", "-X", "-At", "-c", "SELECT version()", "postgres"], cwd=ROOT, env=run.env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines.append("postgresql: " + p.stdout.decode("utf-8", "replace").strip())
    freeze = subprocess.run([py, "-m", "pip", "freeze"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode()
    have = {l.split("==")[0].lower().replace("_", "-"): l.split("==")[1] for l in freeze.splitlines() if "==" in l}
    want = {}
    for l in (ROOT / "requirements.lock").read_text(encoding="utf-8").splitlines():
        if "==" in l and not l.startswith("#"):
            want[l.split("==")[0].lower().replace("_", "-")] = l.split("==")[1].strip()
    diff = [f"{k}: lock {v}, installed {have.get(k, 'missing')}" for k, v in sorted(want.items()) if have.get(k) != v]
    lines.append(f"packages pinned in requirements.lock: {len(want)}; installed at the pinned version: {len(want) - len(diff)}")
    lines += ["  differs  " + d for d in diff]
    lines += ["", "pip freeze:", freeze.replace("\r\n", "\n")]
    (run.out / "00_environment.log").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    run.steps.append({"step": "00_environment", "ok": p.returncode == 0, "seconds": 0.0, "log": "00_environment.log"})
    run.env_lines = lines[:8 + len(diff)]
    print(("ok  " if p.returncode == 0 else "FAIL") + "  00_environment", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Cold-start rebuild and comparison with the committed outputs.")
    ap.add_argument("--real", action="store_true", help="also load the real files (data/raw/) and reproduce the real-data outputs")
    ap.add_argument("--raw-dir", default="data/raw", help="folder with the real raw files (default data/raw)")
    ap.add_argument("--out", default="docs/evidence/final/cold_start", help="where the logs and the comparison go")
    ap.add_argument("--db-prefix", default="ped_cold", help="prefix of the three throwaway databases")
    ap.add_argument("--pg-bin", help="folder with psql, createdb and dropdb if they are not on PATH")
    ap.add_argument("--allow-dirty", action="store_true", help="run although the working tree has uncommitted changes")
    args = ap.parse_args()

    if not re.fullmatch(r"[a-z][a-z0-9_]{2,30}", args.db_prefix):
        sys.exit("--db-prefix must be lower-case letters, digits and underscores")
    clean = git("status", "--porcelain") == ""        # read before this script deletes the previous run's logs
    if not clean and not args.allow_dirty:
        sys.exit("The working tree has uncommitted changes. Run this in a fresh clone, or pass --allow-dirty.")

    env = dict(os.environ)
    if args.pg_bin:
        env["PATH"] = args.pg_bin + os.pathsep + env["PATH"]
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "PGCLIENTENCODING": "UTF8"})
    if os.name != "nt":                      # the Windows C runtime does not understand IANA zone names
        env.setdefault("TZ", "America/New_York")
    out = (ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        if old.is_file():
            old.unlink()
    shutil.rmtree(ROOT / "data" / "interim" / "cold_start", ignore_errors=True)   # no stale output can pass for a new one
    run, py = Run(out, env), sys.executable
    fx, wk, rl = f"{args.db_prefix}_fixture", f"{args.db_prefix}_week7", f"{args.db_prefix}_real"
    psql = ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1"]

    environment(run, py, clean)

    run.step("01_static", [
        [py, "tests/check_samples.py"],
        [py, "tests/check_code_domains.py"],
        [py, "tests/check_dashboard_spec.py"],
        [py, "-c", "import csv,sys\n"
                   "k=lambda p:{r['file_name']:(r['sha256'],r['bytes']) for r in csv.DictReader(open(p))}\n"
                   "same=k('pipeline/sources.csv')==k('docs/profile/00_manifest_sha256.csv')\n"
                   "print('pipeline/sources.csv matches docs/profile/00_manifest_sha256.csv:',same)\n"
                   "sys.exit(0 if same else 1)"],
    ])

    # 02: the commands of tests/run_all.sh, without bash, each output written where run_all.sh writes it
    ev = ROOT / "docs" / "evidence"
    ok = run.step("02_database_create", [["dropdb", "--if-exists", fx], ["createdb", fx]])
    if ok:
        for target, cmd in [
            ("01_build.log", psql + ["-d", fx, "-f", "sql/00_build_all.sql"]),
            ("02_load_valid_records.log", psql + ["-d", fx, "-f", "tests/fixtures/valid_records.sql"]),
            ("03_constraint_tests.log", ["psql", "-X", "-q", "-d", fx, "-f", "tests/test_constraints.sql"]),
            ("04_sample_queries.log", ["psql", "-X", "-q", "-d", fx, "-f", "queries/sample_queries.sql"]),
        ]:
            run.step("02_" + target[:-4], [cmd], capture_to=out / ("regenerated_" + target))
        (ev / "03_constraint_tests.log").write_bytes((out / "regenerated_03_constraint_tests.log").read_bytes())
        (ev / "04_sample_queries.log").write_bytes((out / "regenerated_04_sample_queries.log").read_bytes())

    run.step("03_scenarios", [[py, "pipeline/run_scenarios.py", "--synthetic", "--db", wk]], {"PGDATABASE": fx})

    run.step("04_trace_normal", [[py, "pipeline/trace.py", "--pick", "normal", "--raw-dir", "data/synthetic/clean"]],
             {"PGDATABASE": wk}, capture_to=out / "trace_normal.log")
    run.step("04_trace_edge", [[py, "pipeline/trace.py", "--pick", "edge", "--raw-dir", "data/synthetic/clean"]],
             {"PGDATABASE": wk}, capture_to=out / "trace_edge.log")

    # 05: the committed synthetic evidence would trip the one-run guard of the test stage, as in CI
    for name in ("test_run.log", "test_runs.log", "results_summary.json"):
        (ev / "week11_synthetic" / name).unlink(missing_ok=True)
    for f in (ev / "week11_synthetic").glob("*.csv"):
        f.unlink()
    exp = [py, "analysis/experiment.py"]
    run.step("05_experiment_synthetic", [
        exp + ["prepare", "--evidence-dir", "docs/evidence/week10_synthetic"] + SYN_EXP,
        exp + ["tune", "--evidence-dir", "docs/evidence/week10_synthetic"] + SYN_EXP,
        exp + ["test", "--evidence-dir", "docs/evidence/week11_synthetic", "--permutations", "50"] + SYN_EXP,
    ], {"PGDATABASE": wk})

    dash = [py, "dashboard/build_dashboard.py"]
    have_dash = (ROOT / "dashboard" / "build_dashboard.py").is_file()
    if have_dash:
        run.step("06_dashboard_synthetic", [
            dash + ["--profile", "db", "--evidence-dir", "docs/evidence/week11_synthetic",
                    "--out", "data/interim/cold_start/dashboard_synthetic"],
            [py, "tests/check_dashboard_build.py", "--dir", "data/interim/cold_start/dashboard_synthetic",
             "--evidence-dir", "docs/evidence/week11_synthetic"],
        ], {"PGDATABASE": wk})

    repro = "data/interim/cold_start/repro"
    if args.real:
        real_exp = ["--locked", f"{repro}/locked_params.json", "--transactions", f"{repro}/transactions.csv"]
        default_raw = (ROOT / args.raw_dir).resolve() == (ROOT / "data" / "raw").resolve()
        run.step("07_real_sources", [[py, "tools/download_sources.py", "--check", "--out", args.raw_dir]])   # pins, no download
        if default_raw:                      # profile_raw.py reads data/raw/ only; it rewrites docs/profile/ in place
            run.step("07_real_profile", [[py, "pipeline/profile_raw.py"]])
        ok = run.step("07_real_database", [["dropdb", "--if-exists", rl], ["createdb", rl],
                                           psql + ["-d", rl, "-o", os.devnull, "-f", "sql/00_build_all.sql"]])
        ok = ok and run.step("07_real_pipeline", [
            [py, "pipeline/etl.py", "run", "--raw-dir", args.raw_dir, "--log-dir", "data/interim/cold_start/logs", "--redact-keys"],
            [py, "pipeline/etl.py", "run", "--raw-dir", args.raw_dir, "--log-dir", "data/interim/cold_start/logs", "--redact-keys"],
        ], {"PGDATABASE": rl}, capture_to=out / "real_rerun.log")
        ok = ok and run.step("07_real_cleaning_rules", [["psql", "-X", "-q", "-d", rl, "-f", "tests/verify_cleaning_rules.sql"]])
        ok = ok and run.step("07_real_experiment", [
            exp + ["prepare", "--evidence-dir", f"{repro}/week10"] + real_exp,
            exp + ["tune", "--evidence-dir", f"{repro}/week10"] + real_exp,
            exp + ["test", "--evidence-dir", f"{repro}/week11"] + real_exp,
        ], {"PGDATABASE": rl})
        tests = re.findall(r"^\s*(\d \w+)\s*\|\s*(.+?)\s*\|[^|\n]*\|[^|\n]*\|\s*(PASS|FAIL)\s*$",
                           (on_disk(out / "07_real_cleaning_rules.log") or b"").decode("utf-8", "replace"), re.M)
        failed = [t[1] for t in tests if t[2] == "FAIL"]
        run.notes.append(f"`tests/verify_cleaning_rules.sql` on the real load: {len(tests) - len(failed)} passed, {len(failed)} failed"
                         + ("" if not failed else ". Failed: " + "; ".join(failed)
                            + ". The block-group share fails by design while the EPA join is not built (docs/HANDOFF.md, known issue 1)."))
        ok and run.step("07_real_storage", [["psql", "-X", "-d", rl, "-f", "tools/measure_storage_and_queries.sql"]])
        if ok and have_dash:
            # the page prints its build date; rebuild with the date of the committed page so the bytes can be compared
            man = json.loads((committed("dashboard/data/build_manifest.json") or b"{}").decode())
            date = ["--build-date", man["build_date_on_page"]] if man.get("build_date_on_page") else []
            run.step("07_real_dashboard", [
                dash + date + ["--evidence-dir", "docs/evidence/week11", "--out", "data/interim/cold_start/dashboard_real"],
                [py, "tests/check_dashboard_build.py", "--dir", "data/interim/cold_start/dashboard_real",
                 "--evidence-dir", "docs/evidence/week11"],
            ], {"PGDATABASE": rl})

    # ---- 08 compare -------------------------------------------------------------------------
    S = "synthetic"
    run.compare(S, "56 constraint tests (docs/evidence/03_constraint_tests.log)", "summary line",
                constraint_totals(committed("docs/evidence/03_constraint_tests.log")),
                constraint_totals(on_disk("docs/evidence/03_constraint_tests.log")))
    compare_files(run, S, "docs/evidence", "docs/evidence", ["03_constraint_tests.csv", "04_sample_queries.log"])
    fp = r"fingerprint of the data tables after the run: ([0-9a-f]{32})"
    for name in ("01_first_run.log", "02_rerun_same_inputs.log", "06_restart_after_interrupt.log"):
        p = f"docs/evidence/week7_synthetic/{name}"
        run.compare(S, p, "content fingerprint of the loaded tables (md5)", find(fp, committed(p)), find(fp, on_disk(p)))
    checks = lambda b: None if b is None else "{} CHECK PASS, {} CHECK FAIL".format(
        len(re.findall(r"^CHECK PASS", b.decode("utf-8", "replace"), re.M)), len(re.findall(r"^CHECK FAIL", b.decode("utf-8", "replace"), re.M)))
    cat = lambda getter: b"\n".join(getter(f"docs/evidence/week7_synthetic/{n}") or b"" for n in tracked("docs/evidence/week7_synthetic", ".log") if n[0] == "0")
    run.compare(S, "docs/evidence/week7_synthetic/01-07 scenario logs", "automatic scenario checks", checks(cat(committed)), checks(cat(on_disk)))
    for kind in ("normal", "edge"):
        rows = lambda b: None if b is None else sha("\n".join(
            l for l in norm(b).decode("utf-8", "replace").splitlines()
            if l and not l.startswith("#") and "loaded by run" not in l and "sha256" not in l).encode())
        run.compare(S, f"docs/evidence/week8/trace_{kind}.log", "trace lines without run, commit and zip-hash lines (sha256/16)",
                    rows(committed(f"docs/evidence/week8/trace_{kind}.log")), rows(on_disk(out / f"trace_{kind}.log")),
                    "the synthetic zips are byte-identical only for the same zlib build; their content is compared by the fingerprint above")
    compare_files(run, S, "docs/evidence/week10_synthetic", "docs/evidence/week10_synthetic", ["tuning_grid.csv"])
    compare_files(run, S, "docs/evidence/week11_synthetic", "docs/evidence/week11_synthetic",
                  tracked("docs/evidence/week11_synthetic", ".csv") + ["results_summary.json"])

    if args.real:
        R = "real"
        if default_raw:
            compare_files(run, R, "docs/profile", "docs/profile", tracked("docs/profile", ".csv"))
        run.compare(R, "pipeline load, 2020-2024 (docs/evidence/week7/runs/run_0001.log)", "content fingerprint of the loaded tables (md5)",
                    find(fp, committed("docs/evidence/week7/runs/run_0001.log")), find(fp, on_disk(out / "07_real_pipeline.log"), last=False))
        run.compare(R, "rerun on the same inputs", "content fingerprint of the loaded tables (md5)",
                    find(fp, committed("docs/evidence/week7/runs/run_0001.log")), find(fp, on_disk(out / "07_real_pipeline.log")))
        rows_fact = lambda b: " / ".join(str(find(rf"\| {t}: ([\d,]+) rows", b)) for t in ("crash", "vehicle", "pedestrian"))
        run.compare(R, "rows loaded: crash, vehicle, pedestrian", "finalize lines of the run log",
                    rows_fact(committed("docs/evidence/week7/runs/run_0001.log")), rows_fact(on_disk(out / "07_real_pipeline.log")))
        locked_a = json.loads((committed("analysis/locked_params.json") or b"{}").decode())
        locked_b = json.loads((on_disk(f"{repro}/locked_params.json") or b"{}").decode())
        for key in ("min_support", "min_lift", "top_k", "n_patterns_validation", "config_sha256",
                    "transactions_sha256", "rows_through_validation_sha256"):
            run.compare(R, f"analysis/locked_params.json: {key}", "value", locked_a.get(key), locked_b.get(key))
        compare_files(run, R, "docs/evidence/week10", f"{repro}/week10", ["tuning_grid.csv"])
        compare_files(run, R, "docs/evidence/week11", f"{repro}/week11", tracked("docs/evidence/week11", ".csv") + ["results_summary.json"])
        if have_dash:
            names = ["index.html"] + ["data/" + n for n in tracked("dashboard/data", ".csv")]
            compare_files(run, R, "dashboard", "data/interim/cold_start/dashboard_real", names)

    # remove the scratch copies used only for the comparison
    for f in out.glob("regenerated_*.log"):
        f.unlink()
    (out / "real_rerun.log").unlink(missing_ok=True)

    with (out / "comparison.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["scope", "item", "method", "committed", "reproduced", "result", "note"], lineterminator="\n")
        w.writeheader()
        w.writerows(run.rows)
    failed_steps = [s for s in run.steps if not s["ok"]]
    different = [r for r in run.rows if r["result"] != "identical"]
    md = ["# Cold-start test: summary", "",
          "Written by `tools/cold_start.py`" + (" `--real`" if args.real else "") + ". Every step's full output is in the log named beside it; "
          "every comparison is a row of [`comparison.csv`](comparison.csv).", "", "## Environment", ""]
    md += ["- " + l for l in run.env_lines if l.strip()]
    md += ["", "## Steps", "", "| Step | Result | Seconds | Log |", "|---|---|---|---|"]
    md += [f"| {s['step']} | {'ok' if s['ok'] else '**FAILED**'} | {s['seconds']} | [`{s['log']}`]({s['log']}) |" for s in run.steps]
    md += ["", "## Reproduced outputs against the committed ones", "",
           f"{len(run.rows)} comparisons: {len(run.rows) - len(different)} identical, {len(different)} different.", "",
           "| Scope | Item | Compared by | Result |", "|---|---|---|---|"]
    md += [f"| {r['scope']} | `{r['item']}` | {r['method']} | {'identical' if r['result'] == 'identical' else '**DIFFERENT**'} |" for r in run.rows]
    if run.notes:
        md += ["", "## Reported, not compared", ""] + ["- " + n for n in run.notes]
    md += ["", "Scope *synthetic* needs nothing but this repository. Scope *real* needs the six pinned files of "
               "`pipeline/sources.csv` in `data/raw/`; its outputs are aggregates, and no person-level row is written to this folder.", ""]
    (out / "SUMMARY.md").write_text("\n".join(md), encoding="utf-8", newline="\n")

    print(f"\nsteps: {len(run.steps) - len(failed_steps)} ok, {len(failed_steps)} failed; "
          f"comparisons: {len(run.rows) - len(different)} identical, {len(different)} different")
    print(f"summary: {out / 'SUMMARY.md'}")
    for r in different:
        print(f"  DIFFERENT  {r['scope']}  {r['item']}  committed={r['committed']}  reproduced={r['reproduced']}")
    return 1 if failed_steps or different else 0


if __name__ == "__main__":
    sys.exit(main())
