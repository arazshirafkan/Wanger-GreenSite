# Local Development

## Requirements

- [uv](https://docs.astral.sh/uv/); CI pins the version in `.github/workflows/ci.yml`.
- Python 3.12, 3.13, or 3.14. `.python-version` selects 3.12; CI tests all three. uv downloads it if it is not installed.

No external service, API key, database, or paid account is required for the foundation.

## Setup

```bash
uv sync --locked --extra dev
```

`--locked` installs exactly what `uv.lock` records and fails if the lockfile does not match `pyproject.toml`. Do not use `uv sync --dev`: the development tools are declared as the `dev` extra, so that command does not install them.

## Quality checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv build
python3 scripts/check_wheel.py dist/*.whl
```

Tests run against the installed package, so run the setup command first. `uv build` writes to `dist/`, which is not committed.

## Running

```bash
uv run greensite init                               # create or update the database
uv run greensite demo --output reports/generated    # a SYNTHETIC project, analyses, and reports
uv run greensite serve --port 8000                  # web interface and API
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `GREENSITE_DATABASE_URL` | `sqlite:///data/local/greensite.db` | SQLAlchemy URL. PostgreSQL needs a separately installed driver such as psycopg. |
| `GREENSITE_API_DOCS` | off | `1` serves an API page at `/docs`, which loads scripts from a public CDN. |
| `GREENSITE_CORS_ORIGINS` | empty | Comma-separated browser origins that may call the API. `*` is refused. |

`data/local/` and `reports/generated/` are not committed. `serve` also updates the database schema at startup.

[CLI](CLI.md) shows a complete example: project, site, boundary, analyses, comparison, and report.

## Database changes

Migrations are in `src/wanger_greensite/infrastructure/migrations/`. A change to the shape of a stored record needs one, even if no table changes. Make a copy of the database file before an upgrade.

## Environment and data

Do not commit `.env` files, credentials, private site datasets, or generated reports. Keep local/private datasets outside version control. Synthetic examples must be labelled as synthetic.

## Dependency changes

After editing dependencies in `pyproject.toml`, run `uv lock` and commit `pyproject.toml` and `uv.lock` together. To take newer versions within the declared ranges, run `uv lock --upgrade`.

`uv.lock` does not cover the build backend: `uv build` resolves `hatchling` from the range in `[build-system]`.

Explain the reason, license, and impact of each new runtime dependency in the pull request.

### Direct dependencies

Licenses are from PyPI metadata on 2026-12-31. This is an inventory, not legal advice.

| Package | License | Why |
| --- | --- | --- |
| pyproj | MIT | CRS handling and geodesic measures |
| Shapely | BSD-3-Clause; bundles GEOS (LGPL-2.1) | Polygon validity and shape |
| Pydantic | MIT | Request validation and JSON conversion |
| FastAPI | MIT | HTTP API |
| Uvicorn | BSD-3-Clause | Local server |
| SQLAlchemy | MIT | Database access |
| Alembic | MIT | Schema migrations |
| tzdata | Apache-2.0 | Time zones on systems without them |
| pvlib | BSD-3-Clause | Optional extra `engines`: comparison of the solar position |
| Hypothesis | MPL-2.0 | Development only: generated test input |
| pytest, mypy, Ruff | MIT | Development only |
| httpx2 | BSD-3-Clause AND MIT | Development only: API tests |

Transitive licenses have not been fully reviewed. certifi, which pyproj needs, is MPL-2.0.
