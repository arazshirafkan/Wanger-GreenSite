# Testing

**Status:** implemented. All test data is synthetic.

```bash
uv run pytest                      # everything
uv run pytest tests/unit           # domain, geometry, local time, architecture, and documentation
uv run pytest tests/integration    # workflows, database, API, command line, and reports
uv run pytest tests/scientific     # methods against formulas, and rules that hold for any input
uv run pytest tests/reference      # methods against independent references
```

| Layer | Shows | Does not show |
| --- | --- | --- |
| Unit | Rules and edge cases behave as designed | That the rules are right for users |
| Integration | The parts work together on a real database | Behavior under load |
| Browser | A person can complete the workflow in the web interface | That people understand it |
| Scientific | Methods agree with formulas, hand calculation, and generated input | The same as below |
| Reference | Methods agree with independent calculations | Fitness for professional use |

## Systems

| System | Python | Database | Where |
| --- | --- | --- | --- |
| Linux (Ubuntu) | 3.12, 3.13, 3.14 | SQLite, PostgreSQL 16 | Local and CI |
| Windows, macOS | 3.12 | SQLite | CI, job *Tests on windows-latest / macos-latest* |

A system counts as tested only while its CI job passes. The web interface is tested in Chromium on Linux only.

## Optional engine

18 tests compare with pvlib. Without the extra `engines`, they are skipped: `uv sync --extra dev --extra engines`.

## Generated input

Hypothesis writes the input of `tests/scientific/test_properties.py`. The same input is used on every run, so a failure can be repeated.

## PostgreSQL

PostgreSQL tests are skipped unless you provide an **empty, disposable** database. The tests drop their tables.

```bash
GREENSITE_TEST_POSTGRES_URL=postgresql+psycopg://user@localhost/scratch \
  uv run --with 'psycopg[binary]' pytest
```

CI runs them with PostgreSQL 16 on every supported Python version.

## Web interface

These tests need Playwright and Chromium, and are skipped without Playwright.

```bash
uv run --with playwright playwright install chromium
uv run --with playwright pytest tests/browser
```

`GREENSITE_TEST_CHROMIUM` names another Chromium, and `GREENSITE_TEST_PICTURES` a folder for a picture of each page.

## Special files

- `tests/data/v0_1_0_demo.sql` is a synthetic database written by version 0.1.0. It tests the upgrade.
- `tests/data/v1_0_0_rc1_demo.sql` and `tests/data/v1_0_0_rc1_export.json` are the same for version 1.0.0-rc1.
- `docs/openapi.json` is the API contract. After an intended change, run `uv run python scripts/write_openapi.py` and review the difference.
- `scripts/check_wheel.py` installs a built wheel in a new environment and uses it.

## Outside comparisons

`validation/README.md` explains the comparisons with pvlib, Astropy, and geographiclib, and the concurrency check. They are too slow, or need too many packages, for the test suite. Do not change a reference value to make a test pass; find the cause first.

## Known gaps

- Random input is the same on every run. There is no continuous fuzzing.
- No load tests with many users.
- No tests in browsers other than Chromium, and none of the web interface on Windows or macOS.
- No test with a screen reader.
- No comparison with surveyed boundaries.
- No coverage threshold.
