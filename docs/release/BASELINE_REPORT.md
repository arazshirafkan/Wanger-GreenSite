# Baseline before the 1.0.0-rc1 work

Recorded on 2026-12-31 (UTC). This is a historical record. Do not update it when defects are fixed.

- Starting branch: `review/greensite-v1-audit-delivery`
- Starting commit: `157642fd60fa666c9084aec535c109bd759e8ef7`, identical locally and on GitHub
- Original V1 for comparison: `2dba2432b80ce5865d70067489d937174c709e93`
- Working tree: clean. All checksums in `artifacts/greensite-v1-audit/SHA256SUMS.txt` matched.

## Environment

Linux, CPython 3.12, uv 0.11.32, PostgreSQL 16.16 for the opt-in tests. Packages from `uv.lock`:
Alembic 1.20.1, FastAPI 0.170.8, Pydantic 2.14.4, pyproj 3.8.0, Shapely 2.2.0,
SQLAlchemy 2.1.10, Starlette 1.11.2, Uvicorn 0.58.0, mypy 2.5.0, pytest 9.2.0, Ruff 0.17.8.

## Commands and results

| Command | Result |
| --- | --- |
| `uv sync --locked --extra dev` | installed |
| `uv run pytest -q` | 251 passed, 3 skipped (they need PostgreSQL), 0 failed |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 104 files formatted |
| `uv run mypy` | no issues in 49 files |
| `uv build`, then the wheel in a new environment, then `greensite demo` | passed |
| `artifacts/greensite-v1-audit/check_concurrency.py` | see below |

## Audit claims checked again

| Claim | Original V1 | Audited code |
| --- | --- | --- |
| The 14 regression tests describe real defects | all 14 fail | all pass |
| Simultaneous updates of different fields lose data | 79 of 150 pairs in this run (134 in the audit; it depends on timing) | 0 of 150 |
| Simultaneous boundary uploads are refused | 29 of 40 | 29 of 40 |

The two concurrency runs on SQLite shared one computer, so only the presence of the
defect is reproducible, not its exact rate.

Reproduced by reading the code: two updates of the **same** field silently kept the last one;
an invalid stored record stopped every report of its site; only the newest run was compared; no
input uncertainty was propagated; synthetic scenarios and assumptions had no label; the
sunrise search stopped after four fixed steps.

Not repeated for this baseline: the PostgreSQL tests and the pvlib, Astropy, and GeographicLib
comparisons. The audit package has their earlier results.

## Missing at the baseline

- Dependencies: none for the supported workflow. The build backend is not in `uv.lock`.
- No readiness check, deletion, or import. The CLI had only `serve`, `migrate`, and `demo`.
- API responses were generated from the same classes as the stored records.
- CI ran only for `main`, on one Python version, without PostgreSQL. It had never run on this code.

## Architectural risks

- Stored records are JSON documents, so a stricter rule can invalidate older records.
- SQLite allows one writer for the whole database.
- ADRs 0003 to 0007 are proposed, not accepted by the owner.

## Security limitations

- No authentication, encryption at rest, or rate limit. The server binds to loopback only.
- The repository is public. Thirteen published commit messages link to a private Claude session.
  See [SECURITY](../SECURITY.md).
