# Installation

GreenSite runs on one computer, for one person. It needs Python 3.12, 3.13, or 3.14, and no account or key.

## From the repository

[uv](https://docs.astral.sh/uv/) installs the exact versions in `uv.lock`.

```bash
uv sync --locked
uv run greensite init
uv run greensite serve
```

Then open `http://127.0.0.1:8000/`.

## From a wheel

```bash
uv build
python3 -m venv greensite-env
greensite-env/bin/pip install dist/wanger_greensite-*.whl   # Windows: greensite-env\Scripts\pip
greensite-env/bin/greensite init
```

pip takes the newest allowed versions, which can differ from `uv.lock`. There is no published package and no license to pass the software on.

## Optional external engines

```bash
uv sync --locked --extra engines
```

This installs pvlib (BSD-3-Clause) with pandas, SciPy, and h5py, about 300 MB. It enables one comparison, `pvlib-solar-check`. Without it, that method is `blocked` and everything else works.

## Upgrade

1. Stop the server.
2. Copy the database file, by default `data/local/greensite.db`. For PostgreSQL, use `pg_dump`.
3. Install the new version and run `uv run greensite init`. `serve` does the same at startup.

Databases of versions 0.1.0 and 1.0.0-rc1 are upgraded; tests cover both. A downgrade is possible only as far as [LOCAL_DEVELOPMENT](LOCAL_DEVELOPMENT.md) and the migrations describe; the copy is the safe way back.

## Tested platforms

See [TESTING](TESTING.md). Only listed platforms were tested. [TROUBLESHOOTING](TROUBLESHOOTING.md) covers common problems.
