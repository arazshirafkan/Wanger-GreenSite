# Local Development

## Requirements

- Python 3.12+
- uv

No external service, API key, database, or paid account is required for the foundation.

## Setup

```bash
uv sync --extra dev
```

## Quality checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Environment and data

Do not commit `.env` files, credentials, private site datasets, or generated reports. Keep local/private datasets outside version control. Synthetic examples must be labelled as synthetic.

## Dependency changes

Update `pyproject.toml` and the lockfile together when dependencies change. Explain the reason, license, and impact of each new runtime dependency in the pull request.
