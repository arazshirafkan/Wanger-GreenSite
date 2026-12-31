# Final Acceptance Report

- **Version:** 1.1.0-rc1. **Branch:** `claude/greensite-v1-finalization`. **Date:** 2026-12-31.
- **Status: release candidate, not a release.** The engineering criteria are met. A stable release waits for the owner and for people outside the implementation.

## Words used here

**Implemented:** the code exists. **Tested:** automated tests pass. **Compared:** checked against independent software or formulas. **Independently validated:** confirmed by a qualified person outside the implementation. *Nothing has the last status.*

## Features

| Feature | Status |
| --- | --- |
| Projects, sites, boundaries, evidence, observations, assumptions, scenarios, decisions | Implemented, tested |
| Site geometry, orientation | Implemented, tested, compared |
| Solar position, sunrise, sunset | Implemented, tested, compared |
| Climate files with originals and import records | Implemented, tested |
| Climate summary, quality, months, wind | Implemented, tested by hand calculation |
| Massing, coverage, sun on a facade | Implemented, tested, partly compared |
| Area inside a stated setback | Implemented, tested, compared with formulas |
| Comparison, scores with ranges, findings | Implemented, tested |
| pvlib comparison | Experimental, optional |
| Reports and interface in English and Persian | Implemented, tested in Chromium; terms not reviewed |
| Terrain, irradiation, PV yield, energy, daylight, carbon, flood, ground, zoning | **Not implemented.** Requests are blocked with a reason. |

## Criteria

| Criterion | Status | Evidence |
| --- | --- | --- |
| No open P0 or P1 defect | Met | [Repository audit](../audits/REPOSITORY_AUDIT.md) |
| Tests | Met | Table below |
| Build, wheel installation | Met | `scripts/check_wheel.py` |
| Upgrade of old databases and exports | Met | `test_database.py`, `test_transfer.py` |
| No known vulnerability | Met on this date | [Security audit](../audits/SECURITY_AUDIT.md) |
| No secret in the repository | Met | Pattern scan of all branches |
| Methods documented with limits and uncertainty | Met | [ANALYSIS_METHODS](../ANALYSIS_METHODS.md); a test checks it |
| Independent expert review | **Blocked** | Needs a qualified person. [Protocol](../audits/SCIENTIFIC_VALIDATION_REPORT.md) |
| Agreement with real sites | **Blocked** | No measured site data |
| License | **Blocked** | Owner |
| ADRs 0003 to 0010 | **Blocked** | Owner |
| Network use | **Not ready** | [ARCHITECTURE](../ARCHITECTURE.md) lists what is missing |

## Test results

Run locally on Linux on 2026-12-31:

| Check | Passed | Failed | Skipped |
| --- | --- | --- | --- |
| Python 3.12 with SQLite and PostgreSQL 16 | 665 | 0 | 0 |
| Python 3.13 with SQLite | 644 | 0 | 21 |
| Python 3.14 with SQLite | 644 | 0 | 21 |
| Browser tests in Chromium | 9 | 0 | 0 |
| Ruff, mypy, build, wheel installation, pip-audit, Bandit | All | 0 | 0 |

The 21 skipped tests need the address of a disposable PostgreSQL database. The PostgreSQL run and CI run them. Two warnings are expected: a test asks for transformation grids that are deliberately not installed.

CI on commit `83074e5`, all jobs passed:

| Job | Passed | Skipped |
| --- | --- | --- |
| Windows, Python 3.12, SQLite | 625 | 40 |
| macOS, Python 3.12, SQLite | 625 | 40 |
| Linux with PostgreSQL 16, Python 3.12, 3.13, and 3.14 | All | Browser tests, which have their own job |
| Browser, lint, types, build, security | All | 0 |

The 40 skipped tests need PostgreSQL (21), pvlib (18), or Playwright (1 file).

## Performance

Measured on one development machine with SQLite; other machines differ. The scripts are `measure_limits.py` and `measure_history.py` in `validation/`.

| Task | Time | Peak of Python memory |
| --- | --- | --- |
| Read a weather file with 8,760 hours | 0.06 s | 17 MB |
| Check and store it | 0.10 s | 2 MB |
| All site methods with 12 series | 0.31 s | 7 MB |
| Store a boundary with 9,999 corners | 0.13 s | 5 MB |
| Setback area of that boundary, an extreme star | 9.2 s | 9 MB |
| Report | 0.12 s | 9 MB |
| Report with 2,000 runs | 0.60 s | Not measured |

Nothing was optimized: only the setback of an extreme outline is slow, and an ordinary outline with 2,000 corners takes 0.05 s.
