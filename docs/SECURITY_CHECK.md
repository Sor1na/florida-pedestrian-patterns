# Security check

**Built for Cars, Deadly for Walkers** · Yelysei Shkirpan · final package, December 2026

What was checked before submission, how, and what was found. The check is a script, [`tools/security_check.py`](../tools/security_check.py), so it can be repeated; its output for the submitted commit is [`evidence/final/security_check.log`](evidence/final/security_check.log), and CI runs it on every pull request.

```
python tools/security_check.py            # exit code 1 on a blocking finding
```

## 1. What the check covers

It reads every tracked file **and every version of every file ever committed on any branch or tag** (`git rev-list --all --objects`), so something that was committed and later deleted is still found.

| | Looks for | Blocking |
|---|---|---|
| A | credential patterns: AWS, GitHub, Slack, Google and `sk-` style keys; private-key blocks; JSON web tokens; a password inside a connection URL; `password = "…"` assignments; a `PGPASSWORD` value; API-key and token assignments | yes |
| B | files that must not be in the repository: archives and raw data (`.zip`, `.gz`, `.parquet`, `.gpkg`), database dumps, `.env` files other than `.env.example`, key files; and that `.gitignore` still excludes `data/raw/`, `.env`, dumps and logs | yes |
| C | case-level values in the files produced from the real data (`docs/evidence/week7/`, `week10/`, `week11/`, `final/`, `docs/profile/`, `dashboard/data/`, `dashboard/index.html`): a person-level column name in a CSV header, an unmasked Florida case number next to a case-number label, a latitude/longitude pair inside Florida | yes |
| D | e-mail addresses and local user folders in tracked files | reported |
| E | author identities in the commit metadata | reported |
| F | the largest files in the history | reported |

The detector was tested on six planted examples (an access-key id, a URL with a password, a password assignment, a private-key header, a GitHub token, a `PGPASSWORD` value); it reported all six, and the examples were never written to a file.

## 2. Result for the submitted commit

| | Result |
|---|---|
| A. Credentials | **0 findings** in every file version of the history |
| B. Forbidden files | **0** tracked now, **0** in the history; the six `.gitignore` rules are present |
| C. Case-level values in real-data outputs | **0 findings** |
| D. Personal information in files | no e-mail address in any tracked file; one local user folder name in one file (below) |
| E. Commit metadata | three identities: the author's GitHub no-reply address, the author's personal e-mail address on six earlier commits, and the AI assistant's no-reply address |
| F. Size | the largest files are PDFs of about 2 MB; nothing that looks like data |

Exact counts and the commit are in the log.

One folder holds both kinds of log. In `docs/evidence/final/cold_start/`, steps `00`–`06` and the two record traces run on the fixture and on generated synthetic files, so they show invented case numbers and coordinates in the clear, like the `*_synthetic` folders; section C skips them by name. The `07_real_*` logs come from the real files, are written with `--redact-keys`, and are checked: 0 findings.

## 3. Why there is nothing to find

- **The project has no secrets.** Scripts connect through the standard `PG*` environment variables; no script reads, asks for or stores a password ([`.env.example`](../.env.example)). The three database roles are `NOLOGIN` group roles created without passwords (`sql/05_roles.sql`). CI uses a throwaway PostgreSQL container with trust authentication and stores no repository secret. No external service, API or account is used anywhere.
- **Restricted data cannot get in by accident.** `data/raw/`, `data/interim/`, `data/synthetic/`, `logs/`, archives, dumps and `.env` files are ignored by Git; evidence from real files is written with `--redact-keys`; the dashboard build writes aggregates only and its check fails on a person-level column. The rules are in [`GOVERNANCE_AND_ETHICS.md`](GOVERNANCE_AND_ETHICS.md).

## 4. Residual points, left as they are

1. `docs/evidence/week11/test_run.log` ends with the path of the temporary folder the test ran in, which contains a Windows user name; two weekly PDFs quote that line. It is not a credential and not data. The log is the record of the single run of the test stage, so it is not edited. Logs written by `tools/cold_start.py` replace such paths with `<repo>`, `<python>` and `<home>`.
2. Six earlier commits carry the author's personal e-mail address in their metadata. Removing it would mean rewriting the published history; later commits use GitHub's no-reply address.
3. The author's name appears on the documents, as a submission requires. No other person is named anywhere in the repository.

## 5. Other checks of the same kind

| Risk | Check |
|---|---|
| SQL injection | the scripts take no input from outside the operator; database names passed to `tools/cold_start.py` must match `[a-z][a-z0-9_]*`, and the script drops only databases with its own prefix |
| Destroying a database by mistake | `sql/00_build_all.sql` recreates the `public` schema and says so in the README and in its header; the scenario runner and the cold start use their own database names and never touch `ped_safety` |
| Tampered inputs | SHA-256 of every raw file at gate G1 before every run; scenario 3 proves a changed file stops the run |
| Over-broad access | `ped_dashboard` can read two aggregate views and reference tables only; constraint tests E1–E6 |
| Supply chain | exact package versions in `requirements.lock`; the dashboard loads no third-party script, font or network resource; CI actions are pinned to major versions of GitHub's own actions |
| A published page that leaks | `tests/check_dashboard_build.py`: no external request, no person-level field, shares suppressed under 20 deaths |
