# File Manifest

Generated from Git. Origin compares each file with the strategy baseline `c06a06a`, the original V1 `2dba243`, and this branch. Checksums are in `SHA256SUMS.txt`.

Five more files in this folder were created afterwards: `COMMIT_HISTORY.md`, `FILE_MANIFEST.md`, `REPOSITORY_STATE.md`, `SHA256SUMS.txt`, and `wanger-greensite-v1-audit.bundle`.

108 files:

| File | Bytes | Origin |
| --- | --- | --- |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | 787 | baseline |
| `.github/pull_request_template.md` | 638 | baseline |
| `.github/workflows/ci.yml` | 1192 | changed by V1 |
| `.gitignore` | 395 | baseline |
| `.python-version` | 5 | added by V1 |
| `AGENTS.md` | 4397 | baseline |
| `CLAUDE.md` | 3616 | baseline |
| `README.md` | 5667 | changed by V1 |
| `artifacts/greensite-v1-audit/ADR_REVIEW.md` | 2986 | added by audit |
| `artifacts/greensite-v1-audit/ARCHITECTURE_REVIEW.md` | 2683 | added by audit |
| `artifacts/greensite-v1-audit/AUDIT_README.md` | 2196 | added by audit |
| `artifacts/greensite-v1-audit/DEPENDENCY_AUDIT.md` | 3508 | added by audit |
| `artifacts/greensite-v1-audit/KNOWN_LIMITATIONS.md` | 4435 | added by audit |
| `artifacts/greensite-v1-audit/SCIENTIFIC_METHODS.md` | 4110 | added by audit |
| `artifacts/greensite-v1-audit/SECURITY_REVIEW.md` | 2573 | added by audit |
| `artifacts/greensite-v1-audit/TEST_RESULTS.md` | 3401 | added by audit |
| `artifacts/greensite-v1-audit/check_concurrency.py` | 1995 | added by audit |
| `artifacts/greensite-v1-audit/verify_geometry.py` | 1618 | added by audit |
| `artifacts/greensite-v1-audit/verify_solar.py` | 4664 | added by audit |
| `docs/ANALYSIS_METHODS.md` | 6159 | added by V1, changed by audit |
| `docs/API.md` | 2674 | added by V1 |
| `docs/ARCHITECTURE.md` | 6106 | changed by V1 |
| `docs/DATA_POLICY.md` | 2773 | changed by V1 |
| `docs/DOMAIN_MODEL.md` | 3045 | added by V1 |
| `docs/ENGINEERING_RULES.md` | 2636 | changed by V1 |
| `docs/INTEGRATION_AND_COMPETITIVE_STRATEGY.md` | 6501 | baseline |
| `docs/INTEGRATION_CATALOG.md` | 6260 | added by V1 |
| `docs/LOCAL_DEVELOPMENT.md` | 2811 | changed by V1 |
| `docs/PRODUCT.md` | 3640 | baseline |
| `docs/ROADMAP.md` | 3627 | changed by V1, changed by audit |
| `docs/SAFETY_BOUNDARIES.md` | 1964 | baseline |
| `docs/SECURITY.md` | 1469 | added by V1, changed by audit |
| `docs/TESTING.md` | 1472 | added by V1, changed by audit |
| `docs/decisions/0001-modular-monolith-and-domain-first.md` | 1466 | baseline |
| `docs/decisions/0002-integration-first-vendor-neutral-strategy.md` | 2791 | baseline |
| `docs/decisions/0003-standard-library-domain-types.md` | 1457 | added by V1, changed by audit |
| `docs/decisions/0004-geometry-and-crs-libraries.md` | 1960 | added by V1, changed by audit |
| `docs/decisions/0005-classified-values-units-and-uncertainty.md` | 1890 | added by V1, changed by audit |
| `docs/decisions/0006-in-house-solar-geometry.md` | 1287 | added by V1, changed by audit |
| `docs/decisions/0007-persistence-and-local-api.md` | 1304 | added by V1, changed by audit |
| `docs/proposals/0001-site-evidence-domain-model.md` | 13962 | added by V1 |
| `pyproject.toml` | 1262 | changed by V1 |
| `src/wanger_greensite/__init__.py` | 81 | baseline |
| `src/wanger_greensite/adapters/__init__.py` | 64 | added by V1 |
| `src/wanger_greensite/adapters/geojson.py` | 5347 | added by V1 |
| `src/wanger_greensite/adapters/geospatial.py` | 13413 | added by V1, changed by audit |
| `src/wanger_greensite/analysis/__init__.py` | 38 | added by V1 |
| `src/wanger_greensite/analysis/contracts.py` | 1991 | added by V1 |
| `src/wanger_greensite/analysis/registry.py` | 1738 | added by V1 |
| `src/wanger_greensite/analysis/scenario_methods.py` | 8974 | added by V1 |
| `src/wanger_greensite/analysis/site_methods.py` | 14031 | added by V1, changed by audit |
| `src/wanger_greensite/analysis/solar.py` | 6110 | added by V1 |
| `src/wanger_greensite/application/__init__.py` | 58 | added by V1 |
| `src/wanger_greensite/application/analysis.py` | 12660 | added by V1, changed by audit |
| `src/wanger_greensite/application/comparison.py` | 9050 | added by V1, changed by audit |
| `src/wanger_greensite/application/context.py` | 1624 | added by V1, changed by audit |
| `src/wanger_greensite/application/decision_support.py` | 14336 | added by V1, changed by audit |
| `src/wanger_greensite/application/records.py` | 11710 | added by V1, changed by audit |
| `src/wanger_greensite/application/reports.py` | 4704 | added by V1, changed by audit |
| `src/wanger_greensite/application/snapshot.py` | 1991 | added by V1, changed by audit |
| `src/wanger_greensite/bootstrap.py` | 2206 | added by V1 |
| `src/wanger_greensite/domain/__init__.py` | 82 | added by V1 |
| `src/wanger_greensite/domain/analysis.py` | 5191 | added by V1 |
| `src/wanger_greensite/domain/comparison.py` | 4784 | added by V1, changed by audit |
| `src/wanger_greensite/domain/entities.py` | 17124 | added by V1, changed by audit |
| `src/wanger_greensite/domain/errors.py` | 810 | added by V1 |
| `src/wanger_greensite/domain/geometry.py` | 4457 | added by V1 |
| `src/wanger_greensite/domain/quality.py` | 2144 | added by V1 |
| `src/wanger_greensite/domain/quantities.py` | 7760 | added by V1, changed by audit |
| `src/wanger_greensite/domain/validation.py` | 652 | added by V1 |
| `src/wanger_greensite/infrastructure/__init__.py` | 45 | added by V1 |
| `src/wanger_greensite/infrastructure/database.py` | 7646 | added by V1, changed by audit |
| `src/wanger_greensite/infrastructure/migrations/env.py` | 357 | added by V1 |
| `src/wanger_greensite/infrastructure/migrations/versions/0001_initial.py` | 1665 | added by V1 |
| `src/wanger_greensite/infrastructure/settings.py` | 1106 | added by V1 |
| `src/wanger_greensite/interfaces/__init__.py` | 54 | added by V1 |
| `src/wanger_greensite/interfaces/api.py` | 14726 | added by V1 |
| `src/wanger_greensite/interfaces/cli.py` | 2317 | added by V1 |
| `src/wanger_greensite/interfaces/demo.py` | 4517 | added by V1 |
| `src/wanger_greensite/interfaces/schemas.py` | 6580 | added by V1 |
| `src/wanger_greensite/ports/__init__.py` | 63 | added by V1 |
| `src/wanger_greensite/ports/geospatial.py` | 815 | added by V1 |
| `src/wanger_greensite/ports/persistence.py` | 2094 | added by V1, changed by audit |
| `src/wanger_greensite/ports/runtime.py` | 225 | added by V1 |
| `src/wanger_greensite/py.typed` | 0 | added by V1 |
| `src/wanger_greensite/reporting/__init__.py` | 37 | added by V1 |
| `src/wanger_greensite/reporting/markdown.py` | 15370 | added by V1, changed by audit |
| `src/wanger_greensite/reporting/model.py` | 2793 | added by V1 |
| `src/wanger_greensite/shared/__init__.py` | 40 | added by V1 |
| `src/wanger_greensite/shared/serialization.py` | 702 | added by V1 |
| `tests/__init__.py` | 0 | added by V1 |
| `tests/conftest.py` | 1654 | added by V1 |
| `tests/integration/__init__.py` | 0 | added by V1 |
| `tests/integration/test_api.py` | 10871 | added by V1 |
| `tests/integration/test_audit_regressions.py` | 8949 | added by audit |
| `tests/integration/test_database.py` | 3625 | added by V1 |
| `tests/integration/test_reports.py` | 3616 | added by V1 |
| `tests/integration/test_workflow.py` | 20360 | added by V1, changed by audit |
| `tests/reference/__init__.py` | 0 | added by V1 |
| `tests/reference/test_geometry_reference.py` | 4169 | added by V1 |
| `tests/reference/test_solar_reference.py` | 5694 | added by V1 |
| `tests/test_package.py` | 284 | changed by V1 |
| `tests/unit/__init__.py` | 0 | added by V1 |
| `tests/unit/test_architecture.py` | 1529 | added by V1 |
| `tests/unit/test_entities.py` | 6446 | added by V1 |
| `tests/unit/test_geospatial.py` | 8918 | added by V1 |
| `tests/unit/test_quantities.py` | 3789 | added by V1 |
| `uv.lock` | 237630 | added by V1 |
