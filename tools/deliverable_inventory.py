"""deliverable_inventory.py - list every tracked file with its size and SHA-256.

Writes docs/evidence/final/deliverable_inventory.csv: one row per file that Git tracks, grouped by
the part of the package it belongs to, so a reader can confirm that what they downloaded or what
was uploaded is the file that was committed. Hashes are of the committed bytes (LF line endings),
which is what GitHub serves; a Windows checkout made before .gitattributes forced LF may differ.

    python tools/deliverable_inventory.py            # write the CSV
    python tools/deliverable_inventory.py --check    # exit 1 if a tracked file is missing from the CSV
                                                     # or its hash differs (run after the last commit)

The inventory file itself and the cold-start and security logs written after it are not listed
with a hash: a file cannot contain its own hash, and those logs name the commit they ran on.
Standard library and git only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = "docs/evidence/final/deliverable_inventory.csv"
SELF_DESCRIBING = ("docs/evidence/final/",)   # written after the inventory; they record their own commit

GROUPS = [   # first match wins
    ("docs/Final_Technical_Report", "1 report"), ("docs/Executive_Summary", "1 report"),
    ("README.md", "2 readme and orientation"), ("WEEKLY_LOG.md", "2 readme and orientation"),
    ("CITATION.cff", "2 readme and orientation"), ("docs/DELIVERABLES.md", "2 readme and orientation"),
    ("docs/SOURCES.md", "3 sources, dictionary, governance"), ("docs/GOVERNANCE", "3 sources, dictionary, governance"),
    ("docs/data_dictionary", "3 sources, dictionary, governance"), ("pipeline/sources.csv", "3 sources, dictionary, governance"),
    ("docs/profile/", "3 sources, dictionary, governance"),
    ("sql/", "4 database"), ("queries/", "4 database"), ("docs/erd", "4 database"),
    ("pipeline/", "5 pipeline"), ("docs/pipeline", "5 pipeline"), (".env.example", "5 pipeline"),
    ("analysis/", "6 analysis"),
    ("dashboard/", "7 dashboard"), ("docs/dashboard_sequence", "7 dashboard"), ("docs/figures/", "7 dashboard and figures"),
    ("requirements", "8 environment"), (".gitattributes", "8 environment"), (".gitignore", "8 environment"),
    (".github/", "8 environment"),
    ("docs/REPRODUCIBILITY.md", "9 reproducibility evidence"), ("docs/evidence/", "9 reproducibility evidence"),
    ("docs/HANDOFF.md", "10 handoff, security"), ("docs/SECURITY_CHECK.md", "10 handoff, security"),
    ("tests/", "11 tests"), ("samples/", "11 tests"), ("tools/", "12 tools"),
    ("docs/Week", "13 weekly documents"),
]


def group(path: str) -> str:
    return next((g for prefix, g in GROUPS if path.startswith(prefix)), "14 other")


def rows() -> list[dict]:
    out = []
    listing = subprocess.run(["git", "ls-files", "-s"], cwd=ROOT, stdout=subprocess.PIPE).stdout.decode().splitlines()
    for line in listing:
        meta, path = line.split("\t", 1)
        blob = meta.split()[1]
        if path == OUT:
            continue
        data = subprocess.run(["git", "cat-file", "blob", blob], cwd=ROOT, stdout=subprocess.PIPE).stdout
        described = path.startswith(SELF_DESCRIBING)
        out.append({"group": group(path), "path": path, "bytes": len(data),
                    "sha256": "(names its own commit)" if described else hashlib.sha256(data).hexdigest()})
    return sorted(out, key=lambda r: (int(r["group"].split()[0]), r["path"]))


def main() -> int:
    ap = argparse.ArgumentParser(description="Inventory of tracked files with size and SHA-256.")
    ap.add_argument("--check", action="store_true", help="compare the committed inventory with the tracked files")
    args = ap.parse_args()
    now = rows()
    target = ROOT / OUT
    if args.check:
        old = {r["path"]: r for r in csv.DictReader(target.open(encoding="utf-8"))}
        problems = [f"not in the inventory: {r['path']}" for r in now if r["path"] not in old]
        problems += [f"hash differs: {r['path']}" for r in now if r["path"] in old and old[r["path"]]["sha256"] != r["sha256"]]
        problems += [f"listed but not tracked: {p}" for p in old if p not in {r["path"] for r in now}]
        print("\n".join(problems) if problems else f"inventory matches the {len(now)} tracked files")
        return 1 if problems else 0
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["group", "path", "bytes", "sha256"], lineterminator="\n")
        w.writeheader()
        w.writerows(now)
    by_group: dict[str, int] = {}
    for r in now:
        by_group[r["group"]] = by_group.get(r["group"], 0) + 1
    for g, n in sorted(by_group.items(), key=lambda kv: int(kv[0].split()[0])):
        print(f"{n:4d}  {g}")
    print(f"{len(now):4d}  files, {sum(r['bytes'] for r in now):,} bytes -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
