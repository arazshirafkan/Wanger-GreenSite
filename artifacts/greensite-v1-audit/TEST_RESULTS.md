# Test Results

All results were observed on 2026-12-31 on Linux x86-64. Python was 3.12.3 unless stated.

## Test suite

| Part | Original V1 (`2dba243`) | This branch (`dbb0682`) |
| --- | --- | --- |
| Unit | 110 passed | 110 passed |
| Integration, including API | 66 passed, 3 skipped | 80 passed, 3 skipped |
| Scientific reference | 59 passed | 59 passed |
| Package | 2 passed | 2 passed |
| **Total** | **237 passed, 3 skipped** | **251 passed, 3 skipped** |

Both ran in fresh clones. The 3 skipped tests need PostgreSQL and were run separately. Later commits on this branch change only this folder.

## Claims in the earlier report

| Claim | Command or test | Observed | Verdict |
| --- | --- | --- | --- |
| 235 tests pass | `uv run pytest` by folder | 237 pass | **Wrong count:** two package tests were left out |
| 3 optional PostgreSQL tests | `tests/integration/test_database.py` | 3 skipped by default | Verified |
| Works on PostgreSQL 16 | Same file, with `GREENSITE_TEST_POSTGRES_URL` | 7 passed on 16.16 | Verified, small scale only |
| Strict mypy, 49 files | `uv run mypy` | No issues, 49 files | Verified |
| Ruff lint and format | `uv run ruff check .`, `uv run ruff format --check .` | Passed | Verified |
| Build and wheel | `uv build`, then a new environment with only the wheel | Installed and ran | Verified |
| Demo and API start | `greensite demo`, `greensite serve` | Report with 18 sections; health and OpenAPI respond | Verified |
| Solar position within 0.016° | `verify_solar.py pvlib` and `astropy` | 0.0159° against pvlib, 0.0153° against astropy | Verified |
| Sunrise and sunset within 6 s | `verify_solar.py events` | 4.7 s up to latitude 60° | **Incomplete:** 10.8 s at 60–66° and 81.9 s at 66–89°, with 3 events missed |
| Time zones | `tests/reference/test_solar_reference.py` | Passed | **Incomplete:** defect H6 |
| Geodesic area and perimeter | `verify_geometry.py`, about 3,000 polygons | Relative difference up to 5e-8 and 3e-11 | Verified |
| Geometry checks and CRS | `tests/unit/test_geospatial.py`, plus manual requests | Passed | Verified, with the export limits listed |
| Concurrent writes, status 409 | `check_concurrency.py` | 10–12 of 40 stored, the rest 409, none corrupted | Verified for boundaries; **updates were lost** (H1) |
| No known vulnerabilities | `pip-audit` on `uv.lock` | None found | Verified for this date |
| Eight analysis methods | Reference and workflow tests | All ran | Verified, not expert reviewed |
| JSON and Markdown reports | `tests/integration/test_reports.py` | Passed | Verified |
| Synthetic label reaches all dependent results | `test_audit_regressions.py` | Results yes; comparison and support no | **Wrong** (C1) |

## Other checks

| Check | Result |
| --- | --- |
| Python 3.13.18 and 3.14.6 | 251 passed, 3 skipped on each |
| Two builds compared | Identical wheel and source archive |
| Lost updates after the fix | 0 of 150, on SQLite and on PostgreSQL |
| Bandit | 11 low-severity notes about `assert`, nothing higher |

## Not tested

Windows, macOS, load, large projects, surveyed boundaries, real climate files, and the CI workflow. No test measures coverage.

## Repeating the outside comparisons

pvlib, astropy, and geographiclib are not project dependencies. Install them in a separate environment and set `PYTHONPATH=src`. The versions used were pvlib 0.16.2 and astropy 8.0.3.
