# Shared Agent and Contributor Contract

This file applies to every human and automated coding agent working in this repository. `CLAUDE.md` adds Claude Code-specific operating instructions.

## Authority and precedence

1. Explicit, current user instructions.
2. This repository's accepted architecture decision records and product/safety policies.
3. `AGENTS.md` and `CLAUDE.md`.
4. The task prompt.
5. Agent assumptions.

If two instructions conflict, do not silently choose. Explain the conflict and request a decision unless the higher-priority instruction clearly resolves it.

## Repository discipline

- Treat the repository as the source of truth.
- Inspect before editing; do not assume files, branches, commands, or dependencies exist.
- Keep changes small, coherent, and reviewable.
- Avoid duplicate implementations and parallel abstractions.
- Search for existing domain concepts before introducing new names or types.
- Do not commit generated artifacts, caches, local datasets, credentials, or environment files.
- Do not change licensing, deployment, DNS, paid services, or external infrastructure without explicit approval.

## Integration and competitive discipline

Follow `docs/INTEGRATION_AND_COMPETITIVE_STRATEGY.md` and accepted ADRs for all build-vs-integrate decisions.

- Build and own the differentiated decision workflow, canonical site/project model, evidence/provenance, orchestration, comparison, and reporting.
- Integrate or partner for mature specialist engines when technical fit, licensing, commercial rights, cost, governance, and validation permit.
- Compete selectively on fragmented workflows and interoperability; do not clone mature tools without evidence.
- Keep the domain vendor-neutral. Isolate providers behind narrow adapters and map provider payloads into Wanger-owned canonical contracts.
- Preserve method/engine identity and version, units, assumptions, input coverage, provenance, quality, uncertainty, and limitations when normalizing results.
- Require a documented API/SDK, license, commercial-use, pricing, privacy, maintenance, validation, and exit-path review before selecting an integration.
- Unknown terms or costs are blockers. Never assume that API access grants commercial redistribution or embedding rights.
- Do not reverse engineer proprietary systems or bypass their terms.
- Phase 0 permits architecture proposals only; no speculative adapters, external calls, credentials, accounts, paid services, or integration implementation.

## Engineering discipline

- Prefer explicit types, pure domain functions, deterministic behavior, and dependency injection.
- Keep domain logic independent of web frameworks, databases, UI frameworks, and external providers.
- Validate inputs at system boundaries.
- Use decimal or appropriately justified numeric representations for money and unit-aware representations for physical quantities where relevant.
- Make units explicit in names, schemas, documentation, and reports.
- Avoid hidden defaults and magic constants.
- Raise actionable domain errors; do not silently coerce invalid or missing values into plausible values.
- Never swallow exceptions merely to make a workflow appear successful.

## Evidence discipline

Every external dataset must retain source/provider, source identifier or URL where permitted, retrieval or observation time, spatial and temporal coverage, license/terms, transformations, and quality notes where available.

Every derived result must be reproducible from recorded inputs and method/version metadata. If reproducibility is not possible, disclose why.

## Testing and review

- Add tests for normal, boundary, invalid, missing, and uncertain inputs.
- Test units, coordinate reference systems, time zones, and numeric edge cases explicitly when relevant.
- Use deterministic fixtures. Synthetic fixtures must be labelled synthetic.
- Changes to stored records need a migration. Changes to the API need an updated `docs/openapi.json`.
- Do not weaken or delete tests to obtain a green build without an approved reason.
- Review the diff and report exact test commands and outcomes.

## Communication

At task completion, report:
- **Done:** concrete changes.
- **Tests:** commands and pass/fail results.
- **Limitations:** what is not validated or not implemented.
- **Risks/blockers:** unresolved issues.
- **Next step:** one bounded recommendation.

Never claim a task, test, deployment, or external action succeeded unless the tool output confirms it.
