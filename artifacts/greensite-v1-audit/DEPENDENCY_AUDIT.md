# Dependency Audit

Sources: `pyproject.toml`, `uv.lock`, and the installed packages. Licenses are the packages' own metadata, not legal advice. The full license texts were not reviewed.

## Findings

- **Versions:** all 37 installed outside packages match `uv.lock`. It also lists the project itself and two packages for other platforms.
- **Integrity:** every outside package in `uv.lock` has a checksum.
- **Vulnerabilities:** pip-audit found none on 2026-12-31. CI does not repeat this check.
- **pytest:** there is no conflict. Phase 0 allowed `>=8.3,<9`. V1 changed this to `>=9.0.3,<10` because pip-audit reported PYSEC-2026-1845 for 8.4.2. The lock file has 9.2.0.
- **Python:** `>=3.12`. The tests pass on 3.12, 3.13, and 3.14.
- **Build:** two builds gave identical files. The build tool hatchling is limited to `>=1.26,<2` but not locked.
- **uv:** CI uses 0.14.0; the audit used 0.11.32.
- **PostgreSQL:** the driver is not a dependency. psycopg is LGPL-3.0.

The audit did not upgrade or add any package.

## Licenses to review before distribution

- **MPL-2.0:** certifi (runtime) and pathspec (development).
- **LGPL-2.1:** GEOS, bundled in Shapely.
- **Bundled code:** NumPy, PROJ, and others include further components.

Being able to install a package does not by itself permit every commercial use.

## Packages

| Package | Version | License | Use |
| --- | --- | --- | --- |
| alembic | 1.20.1 | MIT | runtime, direct |
| annotated-doc | 0.0.7 | MIT | runtime, transitive |
| annotated-types | 0.9.0 | MIT | runtime, transitive |
| anyio | 4.17.0 | MIT | runtime, transitive |
| ast-serialize | 0.13.1 | MIT | development, transitive |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | runtime, transitive |
| click | 8.5.1 | BSD-3-Clause | runtime, transitive |
| fastapi | 0.170.8 | MIT | runtime, direct |
| h11 | 0.16.0 | MIT License | runtime, transitive |
| httpcore2 | 2.18.4 | BSD-3-Clause | development, transitive |
| httpx2 | 2.18.4 | BSD-3-Clause AND MIT | development, direct |
| idna | 3.22 | BSD-3-Clause | runtime, transitive |
| iniconfig | 2.3.1 | MIT | development, transitive |
| librt | 0.17.0 | MIT | development, transitive |
| mako | 1.4.3 | MIT | runtime, transitive |
| markupsafe | 3.0.4 | BSD-3-Clause | runtime, transitive |
| mypy-extensions | 1.2.0 | MIT | development, transitive |
| mypy | 2.5.0 | MIT | development, direct |
| numpy | 2.6.0 | BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 | runtime, transitive |
| opentelemetry-api | 1.46.2 | Apache-2.0 | runtime, transitive |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | development, transitive |
| pathspec | 1.1.1 | Mozilla Public License 2.0 (MPL 2.0) | development, transitive |
| pluggy | 1.7.0 | MIT License | development, transitive |
| pydantic-core | 2.50.5 | MIT | runtime, transitive |
| pydantic | 2.14.4 | MIT | runtime, direct |
| pygments | 2.21.1 | BSD-2-Clause | development, transitive |
| pyproj | 3.8.0 | MIT | runtime, direct |
| pytest | 9.2.0 | MIT | development, direct |
| ruff | 0.17.8 | MIT | development, direct |
| shapely | 2.2.0 | BSD-3-Clause | runtime, direct |
| sqlalchemy | 2.1.10 | MIT | runtime, direct |
| starlette | 1.11.2 | BSD-3-Clause | runtime, transitive |
| truststore | 0.10.5 | MIT | development, transitive |
| typing-extensions | 4.16.0 | PSF-2.0 | runtime, transitive |
| typing-inspection | 0.4.5 | MIT | runtime, transitive |
| tzdata | 2026.6 | Apache-2.0 | runtime, direct |
| uvicorn | 0.58.0 | BSD-3-Clause | runtime, direct |
