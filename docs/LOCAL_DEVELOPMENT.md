# Local Development

## Requirements

- [uv](https://docs.astral.sh/uv/); CI pins the version in `.github/workflows/ci.yml`.
- Python 3.12+. `.python-version` selects 3.12, the version CI uses; uv downloads it if it is not installed.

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
uv run pytest
uv build
```

Tests run against the installed package, so run the setup command first. `uv build` writes to `dist/`, which is not committed.

## Environment and data

Do not commit `.env` files, credentials, private site datasets, or generated reports. Keep local/private datasets outside version control. Synthetic examples must be labelled as synthetic.

## Dependency changes

After editing dependencies in `pyproject.toml`, run `uv lock` and commit `pyproject.toml` and `uv.lock` together. To take newer versions within the declared ranges, run `uv lock --upgrade`.

`uv.lock` does not cover the build backend: `uv build` resolves `hatchling` from the range in `[build-system]`.

Explain the reason, license, and impact of each new runtime dependency in the pull request.
