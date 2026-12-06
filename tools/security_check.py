"""security_check.py - look for secrets, restricted data and personal information before a submission.

Scans (1) every tracked file and (2) every blob that was ever committed on any branch or tag, so a
secret that was added and later deleted is still found. Standard library and git only.

    python tools/security_check.py                       # prints the report, exit 1 on a blocking finding
    python tools/security_check.py --out docs/evidence/final/security_check.log

Blocking findings (exit code 1):
    A  a credential pattern (API keys, tokens, private keys, passwords in assignments or URLs)
    B  a file type that must not be in the repository (raw data, dumps, .env, key files)
    C  case-level values in the evidence produced from the real files (case numbers, coordinates,
       person-level column names)

Reported, not blocking:
    D  e-mail addresses and local user folders in tracked files
    E  author e-mail addresses in the commit metadata
    F  the largest files in the history

A match is reported by file, line and pattern name; the matched text itself is masked.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SECRET_PATTERNS = {
    "AWS access key id": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "OpenAI/Anthropic-style key": r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{24,}",
    "private key block": r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY",
    "JSON web token": r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.",
    "password in a connection URL": r"\b[a-z][a-z0-9+.\-]*://[^/\s:@'\"]+:[^/\s:@'\"]{3,}@",
    "password assignment": r"(?i)\b(?:pg)?pass(?:word|wd)?\b\s*[=:]\s*['\"][^'\"\s]{4,}['\"]",
    "PGPASSWORD value": r"\bPGPASSWORD\s*=\s*[^\s$%<'\"]{3,}",
    "API key or secret assignment": r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token)\b\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{16,}",
}
FORBIDDEN_FILES = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\.(?!example$)[^/]*)?|id_rsa|id_ed25519|.*\.(?:zip|gz|7z|dump|bak|parquet|gpkg|gdb|pem|key|pfx|p12|sqlite|db))$")
REAL_EVIDENCE = ("docs/evidence/week7/", "docs/evidence/week10/", "docs/evidence/week11/", "docs/evidence/final/",
                 "docs/profile/", "dashboard/data/", "dashboard/index.html", "docs/figures/")
# The cold-start folder holds both kinds of log. Steps 00-06 and the two record traces run on the fixture and on the
# generated synthetic files (invented case numbers and coordinates, as in docs/evidence/*_synthetic/); only the
# 07_real_* steps read the real files, and those logs are written with --redact-keys.
SYNTHETIC_IN_REAL = re.compile(r"^docs/evidence/final/cold_start/(?:0[0-6]_[^/]*|trace_[^/]*)$")
PERSON_COLUMNS = {"st_case", "per_no", "veh_no", "latitude", "longitud", "tway_id", "age", "sex", "drinking", "raw_record"}
TEXT_SUFFIXES = {".md", ".py", ".sql", ".csv", ".json", ".log", ".txt", ".yml", ".yaml", ".sh", ".mmd", ".svg", ".html",
                 ".css", ".js", ".cff", ".lock", ".example", ".gitignore", ".gitattributes", ""}


def git(*args: str, binary: bool = False):
    out = subprocess.run(["git", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    return out if binary else out.decode("utf-8", "replace")


def is_text(path: str, data: bytes) -> bool:
    return Path(path).suffix.lower() in TEXT_SUFFIXES and b"\x00" not in data[:4096]


def mask(s: str) -> str:
    s = s.strip()
    return s[:4] + "*" * max(len(s) - 4, 4)


def scan_secrets(path: str, data: bytes) -> list[str]:
    found = []
    if not is_text(path, data):
        return found
    for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        for name, pat in SECRET_PATTERNS.items():
            m = re.search(pat, line)
            if m:
                found.append(f"{path}:{n}: {name}: {mask(m.group(0))}")
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description="Secrets, restricted data and personal information check.")
    ap.add_argument("--out", help="also write the report to this file")
    args = ap.parse_args()
    rep: list[str] = []
    say = rep.append

    head = git("rev-parse", "HEAD").strip()
    tracked = [p for p in git("ls-files").splitlines() if p]
    say("Security, restricted-data and personal-information check")
    say(f"commit {head} ({git('rev-parse', '--abbrev-ref', 'HEAD').strip()}); {len(tracked)} tracked files")

    # history: every blob reachable from any ref, with every path it was committed under
    blobs: dict[str, set[str]] = {}
    for line in git("rev-list", "--all", "--objects").splitlines():
        sha, _, path = line.partition(" ")
        if path:
            blobs.setdefault(sha, set()).add(path)
    info = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"], cwd=ROOT,
                          input="\n".join(blobs).encode(), stdout=subprocess.PIPE).stdout.decode().splitlines()
    sizes = {l.split()[0]: int(l.split()[2]) for l in info if len(l.split()) == 3 and l.split()[1] == "blob"}
    commits = len(git("rev-list", "--all").splitlines())
    say(f"history: {commits} commits on all branches and tags, {len(sizes)} distinct file versions (blobs)")
    say("")

    blocking = 0

    # A. credentials, in the tree and in the whole history
    say("A. Credential patterns (" + "; ".join(SECRET_PATTERNS) + ")")
    hits: list[str] = []
    for sha in sizes:
        if sizes[sha] > 5_000_000:
            continue
        data = git("cat-file", "blob", sha, binary=True)
        for path in sorted(blobs[sha])[:1]:
            hits += [h + ("" if path in tracked else "   [history only]") for h in scan_secrets(path, data)]
    for h in sorted(set(hits)):
        say("   FINDING  " + h)
    say(f"   {len(set(hits))} finding(s) in {len(sizes)} file versions")
    blocking += len(set(hits))
    say("")

    # B. file types that must not be committed
    say("B. Files that must not be in the repository (raw data, archives, dumps, .env, key files)")
    ever = sorted({p for paths in blobs.values() for p in paths})
    bad_now = [p for p in tracked if FORBIDDEN_FILES.search(p)]
    bad_ever = [p for p in ever if FORBIDDEN_FILES.search(p) and p not in tracked]
    for p in bad_now:
        say("   FINDING  tracked now: " + p)
    for p in bad_ever:
        say("   FINDING  in history only: " + p)
    say(f"   {len(bad_now)} tracked now, {len(bad_ever)} in history only; {len(ever)} distinct paths ever committed")
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for rule in ("data/raw/", ".env", "*.env", "*.zip", "*.dump", "logs/"):
        say(f"   .gitignore has {rule!r}: {rule in gi.splitlines()}")
    blocking += len(bad_now) + len(bad_ever)
    say("")

    # C. case-level values in evidence produced from the real files
    say("C. Case-level values in files produced from the real data (" + ", ".join(REAL_EVIDENCE) + "; not the "
        "synthetic steps 00-06 and traces of docs/evidence/final/cold_start/)")
    c_hits = 0
    n_real = 0
    for p in tracked:
        if not p.startswith(REAL_EVIDENCE) or SYNTHETIC_IN_REAL.match(p):
            continue
        data = (ROOT / p).read_bytes()
        if not is_text(p, data):
            continue
        n_real += 1
        text = data.decode("utf-8", "replace")
        if p.endswith(".csv"):
            header = {h.strip().strip('"').lower() for h in text.splitlines()[0].lstrip("#").split(",")} if text.strip() else set()
            cols = sorted(header & PERSON_COLUMNS)
            if cols:
                say(f"   FINDING  {p}: person-level column name(s) {cols}")
                c_hits += 1
        cases = re.findall(r"(?i)st_?case\D{0,12}\b(12\d{4})\b", text)
        coords = re.findall(r"\b(?:2[4-9]|3[01])\.\d{4,8}\b[^\n]{0,40}-8[0-7]\.\d{4,8}\b", text)
        if cases:
            say(f"   FINDING  {p}: {len(cases)} unmasked Florida case number(s) next to a case-number label")
            c_hits += 1
        if coords:
            say(f"   FINDING  {p}: {len(coords)} latitude/longitude pair(s) inside Florida")
            c_hits += 1
    say(f"   {c_hits} finding(s) in {n_real} text files")
    blocking += c_hits
    say("")

    # D. personal information in tracked files
    say("D. Personal information in tracked files (reported, not blocking)")
    emails: dict[str, set[str]] = {}
    user_dirs: dict[str, set[str]] = {}
    for p in tracked:
        data = (ROOT / p).read_bytes()
        if not is_text(p, data):
            continue
        text = data.decode("utf-8", "replace")
        for m in set(re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)):
            if not m.lower().endswith((".png", ".svg")):
                emails.setdefault(m, set()).add(p)
        for m in set(re.findall(r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|/home/|/Users/)([A-Za-z0-9._\-]+)", text)):
            user_dirs.setdefault(m, set()).add(p)
    for e, ps in sorted(emails.items()):
        say(f"   e-mail {mask(e.split('@')[0])}@{e.split('@')[1]} in {len(ps)} file(s): {', '.join(sorted(ps)[:3])}")
    for u, ps in sorted(user_dirs.items()):
        say(f"   local user folder '{mask(u)}' in {len(ps)} file(s): {', '.join(sorted(ps)[:4])}")
    say(f"   {len(emails)} distinct e-mail address(es), {len(user_dirs)} distinct local user folder name(s)")
    say("")

    # E. commit metadata
    say("E. Author identities in the commit metadata (reported, not blocking; changing them means rewriting history)")
    for line in sorted(set(git("log", "--all", "--format=%an <%ae>").splitlines())):
        name, _, mail = line.partition(" <")
        local, _, dom = mail.rstrip(">").partition("@")
        say(f"   {name} <{local if 'noreply' in mail else mask(local)}@{dom}>")
    say("")

    # F. size
    say("F. Largest files in the history (bytes)")
    for sha, size in sorted(sizes.items(), key=lambda kv: -kv[1])[:5]:
        say(f"   {size:>10,}  {sorted(blobs[sha])[0]}")
    say(f"   total of all file versions: {sum(sizes.values()):,} bytes")
    say("")
    say(f"RESULT: {blocking} blocking finding(s) (A + B + C)")

    text = "\n".join(rep) + "\n"
    sys.stdout.reconfigure(encoding="utf-8")
    print(text, end="")
    if args.out:
        out = ROOT / args.out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
