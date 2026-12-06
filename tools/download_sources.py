"""download_sources.py - fetch the pinned raw files into data/raw/ and verify them.

Reads pipeline/sources.csv (file name, URL, size, SHA-256, release) and, for every file that is not
already in the target folder with the pinned hash, downloads it from its publisher (NHTSA, U.S.
Census Bureau) and checks size and SHA-256. A file whose hash does not match is NOT kept under its
final name: it stays as <name>.mismatch so it can be inspected, and the script exits with code 1.
A mismatch means the publisher replaced the file (for example the 2024 Final file replacing the
Annual Report File); docs/Week7_Pipeline_Shkirpan.md section 6.5 is the procedure for that case.

    python tools/download_sources.py                 # into data/raw/
    python tools/download_sources.py --check         # verify what is there, download nothing
    python tools/download_sources.py --out D:/raw    # another folder (then: etl.py run --raw-dir D:/raw)

Standard library only. About 170 MB in six files; no account, key or registration is needed.
The files are public U.S. government data (docs/SOURCES.md); data/raw/ is ignored by Git.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Download and verify the pinned raw files.")
    ap.add_argument("--sources", default=str(ROOT / "pipeline" / "sources.csv"))
    ap.add_argument("--out", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--check", action="store_true", help="verify only; download nothing")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(args.sources, encoding="utf-8")))
    bad = 0
    for r in rows:
        target = out / r["file_name"]
        if target.is_file() and sha256(target) == r["sha256"]:
            print(f"ok        {r['file_name']}  sha256 {r['sha256'][:12]}  ({r['release']})")
            continue
        if args.check:
            print(f"{'MISMATCH' if target.is_file() else 'MISSING '}  {r['file_name']}")
            bad += 1
            continue
        print(f"download  {r['file_name']}  from {r['url']}", flush=True)
        part = target.with_name(target.name + ".part")
        req = urllib.request.Request(r["url"], headers={"User-Agent": "capstone-reproduction-script"})
        with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as fh:
            for chunk in iter(lambda: resp.read(1 << 20), b""):
                fh.write(chunk)
        got = sha256(part)
        if got == r["sha256"] and part.stat().st_size == int(r["bytes"]):
            part.replace(target)
            print(f"ok        {r['file_name']}  sha256 {got[:12]}  ({r['release']})")
        else:
            part.replace(target.with_name(target.name + ".mismatch"))
            print(f"MISMATCH  {r['file_name']}: pinned {r['sha256'][:12]} ({r['bytes']} bytes), "
                  f"downloaded {got[:12]}. The publisher's file changed since {r['retrieved_on']}; "
                  f"kept as {target.name}.mismatch. See docs/Week7_Pipeline_Shkirpan.md, section 6.5.")
            bad += 1
    print(f"{len(rows) - bad} of {len(rows)} pinned files present and verified in {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
