# Engineering Rules

## Code quality

- Use supported Python syntax and explicit type annotations for public interfaces.
- Prefer small modules with one clear responsibility.
- Keep domain logic deterministic and side-effect free where practical.
- Use dependency injection for providers, clocks, and persistence.
- Avoid global mutable state, hidden network calls, and implicit environment-dependent behavior.
- Use clear domain names; avoid generic names such as `data`, `value`, or `result` when a more precise term is available.
- Do not add abstractions without a current use case.

## Validation and errors

- Validate all untrusted inputs at boundaries.
- Distinguish invalid, absent, stale, unsupported, and low-quality data.
- Errors must be actionable and must not expose secrets or sensitive internals.
- Never replace missing engineering inputs with convenient defaults unless the method explicitly defines and labels that assumption.

## Units and numerical behavior

- Include units in field names or typed quantity objects.
- Document coordinate reference systems and time zones.
- Define numeric tolerances and rounding rules for calculations.
- Do not imply more precision than the input data supports.
- Use a money representation that avoids binary floating-point rounding errors if/when financial calculations are introduced.

## Tests

- Unit-test domain rules and calculations.
- Test invalid, boundary, missing, stale, and low-quality inputs.
- Add regression tests for every fixed defect.
- Use deterministic fixtures and freeze time where required.
- Never use live external APIs as the only test path.
- Keep integration tests clearly separated and opt-in where they require network access or credentials.

## Dependencies

Before adding a dependency, explain:
- which requirement it solves;
- why the standard library or an existing dependency is insufficient;
- maintenance and compatibility status;
- license and transitive dependency considerations;
- size and operational impact.

Do not add paid dependencies or services without explicit written approval.

## Documentation and review

Update docs and examples when behavior or contracts change. Review the final diff for secrets, unrelated edits, generated files, accidental data uploads, and unsupported product claims.

## Baseline quality commands

CI and contributors use these commands (setup details are in `docs/LOCAL_DEVELOPMENT.md`):

- `uv sync --locked --extra dev`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run mypy`
- `uv run pytest`
- `uv build`
- `python3 scripts/check_wheel.py dist/*.whl`

CI also checks dependencies with pip-audit and the source with Bandit.

mypy runs in strict mode on the package. Do not relax it for new code.
