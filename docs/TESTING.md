# Testing

**Status:** implemented. All test data is synthetic.

```bash
uv run pytest                      # everything
uv run pytest tests/unit           # domain, geometry, and architecture rules
uv run pytest tests/integration    # workflows, database, API, and reports
uv run pytest tests/reference      # methods against independent references
```

| Layer | Shows | Does not show |
| --- | --- | --- |
| Unit | Rules and edge cases behave as designed | That the rules are right for users |
| Integration | The parts work together on a real database | Behavior under load |
| Reference | Methods agree with independent calculations | Fitness for professional use |

## PostgreSQL

PostgreSQL tests are skipped unless you provide an **empty, disposable** database. The tests drop their tables afterwards.

```bash
GREENSITE_TEST_POSTGRES_URL=postgresql+psycopg://user@localhost/scratch \
  uv run --with 'psycopg[binary]' pytest tests/integration/test_database.py
```

CI does not run them.

## Reference values

Solar values were generated with pvlib 0.16.2, which is not a dependency. The test file records how. Do not change a reference value to make a test pass; find the cause first.

## Known gaps

- No property-based or fuzz tests.
- No load, concurrency, or large-project tests in the suite.
- No tests on Windows or macOS.
- No comparison with surveyed boundaries.
- No coverage threshold.
