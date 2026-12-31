# Release Notes: 1.0.0-rc1

**Release candidate for review. Not a stable release, and not for production.** The package version is `1.0.0rc1`. It is not published on PyPI or as a GitHub Release.

## Changes since 0.1.0

- **Updates:** changes to different fields are merged. A change to a field that someone else has changed is refused with `version_conflict`.
- **Invalid stored records** no longer stop a report. They are named, left out of calculations, and kept in exports.
- **Result history:** every execution is kept and shown as current, stale, or superseded. Comparison and findings use current results only.
- **Synthetic label:** also for scenarios, assumptions, and site locations, and in every output.
- The web interface and the Markdown report are in English and **Persian**.
- **Climate files** (EPW and CSV) can be imported, and a diagram shows the paths of the sun.
- **Uncertainty** is propagated where inputs state it, including the position uncertainty of a boundary. Otherwise the result says why not.
- **Sunrise and sunset** near polar day and night are found reliably, each with its own error bound.
- **Local time:** an instant can be given in local time. Skipped and repeated times are refused.
- **Coordinates:** west-axis systems are refused. A less accurate WGS 84 export needs consent and is recorded.
- **Comparison:** results from several runs, uncertainty in each cell, limited scores announced, and a weight sensitivity check.
- **Projects** can be exported, imported, and deleted. The API has a readiness check.
- **Command line** for the whole workflow.
- **CI** on Python 3.12, 3.13, and 3.14 with PostgreSQL 16, plus dependency and source checks.

## Compatibility

- **Database:** a 0.1.0 database is upgraded on the first `init` or `serve`. Copy the file first. Results of methods with a new version become stale; run them again.
- **API:** still `/api/v1`, but with breaking changes from the unreleased 0.1.0:
  - `PATCH` and assumption reviews need `expected_version`;
  - lists return an object with `items` instead of an array;
  - the run status `success` is now `succeeded`;
  - `/docs` is off by default.
- **Reports and exports** have schema version 2.0. Exports of version 1.0 cannot be imported.
- **Python:** 3.12, 3.13, 3.14. Tested on Linux only.

## Installation

From a checkout of this branch:

```bash
uv sync --locked --extra dev
uv run greensite init
```

Or build and install the wheel:

```bash
uv build
uv venv my-env
uv pip install --python my-env dist/wanger_greensite-1.0.0rc1-py3-none-any.whl
my-env/bin/greensite --version
```

A wheel installation takes the newest allowed versions of its dependencies, not those in `uv.lock`.

## Verification

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest
uv build && python3 scripts/check_wheel.py dist/*.whl
uv run greensite demo --output reports/generated
```

## Known limitations

1. No independent expert has reviewed the methods. See [SCIENTIFIC_VALIDATION](../SCIENTIFIC_VALIDATION.md).
2. No authentication, encryption, or rate limit. One user, one computer. See [SECURITY](../SECURITY.md).
3. Classification is the statement of the user. A false claim of *measured* is not detected.
4. The position uncertainty of a boundary covers independent errors of its vertices, not a common error such as a wrong scale. Bearings, extent, and centroid do not carry it.
5. Swapped coordinates that stay in range are found only if the site also has a stated location.
6. Negative irradiance samples, common at night in real sensors, are refused.
7. Boundaries across the 180° meridian or around a pole are refused.
8. An import checks structure, labels, and boundary measures, but cannot calculate stored results again.
9. Single records cannot be edited or deleted, apart from projects, sites, and assumption reviews.
10. No energy, daylight, irradiation, PV yield, carbon, flood, ground, or zoning analysis. Requests return `blocked`.
11. The Persian translation has not been reviewed by a building professional. The interface has not been tested with users. A PDF can only be made by printing from the browser.
12. The build backend is not in `uv.lock`, and there is no project license yet.
