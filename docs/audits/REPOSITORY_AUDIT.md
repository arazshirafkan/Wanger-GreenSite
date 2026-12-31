# Repository Audit

- **Date:** 2026-12-31. **Audited commit:** `55307fe` (branch `claude/greensite-persian-report`). **Corrected on:** `claude/greensite-v1-finalization`.
- **Auditor:** the implementer, an AI coding agent. **This is not an independent audit.**

Severity: **P0** wrong results or lost data in normal use; **P1** wrong results, lost data, or a crash with unusual but possible input; **P2** important gap without a wrong result; **P3** minor.

## Branches and pull requests

Seven pull requests are open, and each builds on the one before it. None is merged. `main` holds only the first contract documents.

| PR | Branch | Head | Builds on | Checks |
| --- | --- | --- | --- | --- |
| #1 | docs/integration-first-strategy | `c06a06a` | `main` | No CI then |
| #2 | `claude/greensite-v1-release-candidate` | `8dc422c` | `main`, contains #1 | Passed |
| #3 | `claude/greensite-local-ui` | `5a035ef` | #2 | Passed |
| #4 | `claude/greensite-climate-files` | `1df874d` | #3 | Passed |
| #5 | `claude/greensite-persian` | `ea240fb` | #4 | Passed |
| #6 | `claude/greensite-complete-forms` | `4a1aacc` | #5 | Passed |
| #7 | `claude/greensite-persian-report` | `55307fe` | #6 | Passed |

Each branch contains the whole history of the ones before it, so the head of #7 is the complete baseline. Merge them in this order with merge commits. A squash of #2 would make #3 to #7 show all of its changes again. The finalization branch starts at the head of #7 and has no pull request.

`main` has no branch protection, and there is no tag, release, or license.

## Baseline

Measured on Linux from a clean checkout of `55307fe`, before any change:

| Check | Result |
| --- | --- |
| Tests on Python 3.12, 3.13, and 3.14 with SQLite | Each: 479 passed, 21 skipped (PostgreSQL address not set) |
| Tests on Python 3.12 with PostgreSQL 16 | 500 passed, 0 skipped |
| Browser tests in Chromium | 9 passed |
| Ruff, mypy | No findings |
| pip-audit, Bandit | No findings |

## Findings

| ID | Severity | Status | Finding |
| --- | --- | --- | --- |
| RA01 | P1 | Fixed | Times at the limits of the calendar crash |
| RA02 | P1 | Fixed | Absurd sample values are accepted |
| RA03 | P1 | Fixed | Some damaged project exports are imported or crash |
| RA04 | P1 | Fixed | Physically impossible observations are accepted |
| RA05 | P1 | Fixed | Wind directions are compared as plain numbers |
| RA06 | P2 | Fixed | A bad file in an import is answered as a server error |
| RA07 | P2 | Fixed | *Synthetic* hides what a value stands for |
| RA08 | P2 | Fixed | The original climate file is not kept |
| RA09 | P2 | Fixed | Two different programs have the same version |
| RA14 | P2 | Fixed | A new geometry library did not make old results stale |
| RA10 | P2 | Fixed | Windows and macOS were never tested |
| RA15 | P3 | Fixed | One method text was shown in English on Persian pages |
| RA11 | P3 | Accepted | The setback area is slow for an extreme outline |
| RA12 | P2 | Open, owner | Session links in 13 public commit messages |
| RA13 | P2 | Open, owner | No license |

No P0 finding was confirmed.

### RA01: times at the limits of the calendar crash

- **Files:** `domain/validation.py`, `domain/local_time.py`
- **Reproduce:** record an observation at `0001-01-01T00:00+14:00`.
- **Expected:** refused with a reason. **Actual:** unhandled `OverflowError`, HTTP 500, or a record that no report can show.
- **Correction:** every time must be convertible to UTC. **Verified by:** `test_ra01_times_at_the_end_of_the_calendar_are_refused`

### RA02: absurd sample values are accepted

- **Files:** `domain/entities.py`, `adapters/climate_files.py`
- **Reproduce:** add a climate series with the sample `1e308`.
- **Expected:** refused. **Actual:** stored, and the sum in the summary overflows.
- **Correction:** a limit of 1e9 for every sample. **Verified by:** `test_ra02_an_absurd_sample_is_refused`

### RA03: some damaged project exports are imported or crash

- **Files:** `application/transfer.py`, `interfaces/schemas.py`
- **Reproduce:** import an export with a missing boundary revision, a version below 1, a reference to unknown evidence, or a NUL character in a text.
- **Expected:** refused completely. **Actual:** stored, or HTTP 500 on PostgreSQL.
- **Correction:** the structure is checked before anything is stored. **Verified by:** `test_ra03_a_damaged_export_is_refused`

### RA04: physically impossible observations are accepted

- **Files:** `domain/entities.py`
- **Reproduce:** record a relative humidity of 140 % or a negative precipitation.
- **Expected:** refused. **Actual:** stored and shown in reports.
- **Correction:** limits that follow from the definition of each property. **Verified by:** `test_ra04_impossible_observations_are_refused`

### RA05: wind directions are compared as plain numbers

- **Files:** `application/decision_support.py`
- **Reproduce:** record wind from 359° and from 1° at the same time.
- **Expected:** 2° apart, no conflict. **Actual:** reported as 358° apart and conflicting.
- **Correction:** the smaller angle on the circle. **Verified by:** `test_ra05_wind_directions_are_compared_on_the_circle`

### RA06: a bad file in an import is answered as a server error

- **Files:** `application/transfer.py`
- **Reproduce:** import an export whose climate file does not match its checksum.
- **Expected:** HTTP 422. **Actual:** HTTP 500. Nothing was stored in either case.
- **Correction:** the fault is reported as one of the input. **Verified by:** `test_a_compressed_bomb_is_not_unpacked`, `test_export_contains_the_files_and_checks_them`

### RA07: *synthetic* hides what a value stands for

- **Files:** `domain/`, database, export format
- **Expected:** an invented measurement and an invented estimate stay different. **Actual:** both had the classification *synthetic*.
- **Correction:** a separate marker, with an upgrade of databases and exports. See [ADR 0005](../decisions/0005-classified-values-units-and-uncertainty.md). **Verified by:** `test_synthetic_label.py`, `test_database.py`

### RA08: the original climate file is not kept

- **Files:** `application/climate_import.py`, migration 0004
- **Expected:** an import can be repeated and checked. **Actual:** only its checksum was kept.
- **Correction:** the file, a record of each import, and its findings are stored. **Verified by:** `test_climate_import.py`

### RA09: two different programs have the same version

- **Files:** `pyproject.toml`, `__init__.py`
- **Reproduce:** compare the software version in a report of this branch with one of the release candidate.
- **Expected:** different versions, because results name the software. **Actual:** both `1.0.0rc1`.
- **Correction:** version `1.1.0rc1`. **Verified by:** `test_package.py`

### RA14: a new geometry library did not make old results stale

- **Files:** `application/lifecycle.py`, `application/analysis.py`
- **Reproduce:** calculate an area, change the version of pyproj, and read the history.
- **Expected:** `stale`. **Actual:** `current`, although the version is recorded with the run.
- **Correction:** the versions are compared, and the next run measures the boundary again. **Verified by:** `test_ra14_another_geometry_library_makes_results_stale`

### RA10: Windows and macOS were never tested

- **Files:** `.github/workflows/ci.yml`
- **Correction:** CI jobs for both. Both passed on their first run, without a change to the program.

### RA15: one method text was shown in English on Persian pages

- **Files:** `reporting/fa.json`, `tests/unit/test_translation.py`
- **Reproduce:** open *About the methods* in Persian and read "Years 1901 to 2099."
- **Reason:** the test that searches the source for texts overlooked it.
- **Correction:** the translation, and a test of every text of every method. **Verified by:** `test_every_method_text_is_shown_in_persian`

### RA11: the setback area is slow for an extreme outline

- **Files:** `adapters/geospatial.py`
- **Reproduce:** `validation/measure_limits.py`, a star with 9,999 corners.
- **Actual:** about 9 seconds, all of it in the GEOS buffer. An irregular outline with 2,000 corners takes 0.05 seconds.
- **Decision:** accepted for a local program. A hosted version needs a time limit first.

### RA12 and RA13

See [SECURITY](../SECURITY.md) and [ACCEPTANCE](../release/ACCEPTANCE.md). Both need the owner.

## Architecture

The import rules hold and a test enforces them. The strongest points are the framework-free domain, one transaction for each use case, and immutable results with fingerprints. The weakest points are in the [technical debt register](TECHNICAL_DEBT_REGISTER.md).
