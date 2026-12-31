# GreenSite V1 Audit Package

Audit date: 2026-12-31. This package supports an outside review of Wanger GreenSite V1.

> **Who did this audit:** the same AI agent that wrote V1. It re-ran everything and read the calculation, workflow, storage, and API code, but it is **not an independent review**. No human expert has reviewed the methods.

## Verdict

V1 is ready for outside review. It is **not ready for release, shared use, or real customer data**.

- Most claims in the earlier report were reproduced. Three were wrong or incomplete.
- The audit found defects that the V1 tests had missed: 1 critical and 6 high. They are fixed on this branch only, with regression tests.
- Several medium weaknesses remain open. See `KNOWN_LIMITATIONS.md`.

## Contents

| File | Contents |
| --- | --- |
| `REPOSITORY_STATE.md` | Branches, base, pull request 1, bundle |
| `COMMIT_HISTORY.md` | Every commit on this branch |
| `FILE_MANIFEST.md` | Every file, with size and origin |
| `TEST_RESULTS.md` | Claim check, commands, and results |
| `SCIENTIFIC_METHODS.md` | Review of the calculations |
| `ARCHITECTURE_REVIEW.md` | Structure, evidence model, and comparison |
| `SECURITY_REVIEW.md` | Publication check and application security |
| `DEPENDENCY_AUDIT.md` | Versions, licenses, and vulnerabilities |
| `ADR_REVIEW.md` | ADRs 0003 to 0007 |
| `KNOWN_LIMITATIONS.md` | Defects found, open weaknesses, and release blockers |
| `verify_solar.py`, `verify_geometry.py`, `check_concurrency.py` | Scripts to repeat the checks |
| `wanger-greensite-v1-audit.bundle` | Git bundle with V1 and this branch |
| `SHA256SUMS.txt` | Checksums of every file except itself |

The source is in its normal place. The original V1 is commit `2dba2432b80ce5865d70067489d937174c709e93`, and `git diff 2dba243 -- src tests docs` shows every change made by the audit.

## How to check it

```bash
sha256sum -c artifacts/greensite-v1-audit/SHA256SUMS.txt
uv sync --locked --extra dev
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

## Words used

- **Verified:** run and observed during this audit.
- **Not verified:** stated by a source or by the code's author, but not checked.
