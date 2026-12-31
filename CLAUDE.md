# Claude Code Instructions — Wanger GreenSite

## Mission

Build Wanger GreenSite as an evidence-driven site-feasibility and sustainable-building decision-support platform. The current milestone is the Site Feasibility Foundation, not the entire long-term product vision. Version 1.1.0-rc1 implements it; `docs/release/V1_FINAL_ACCEPTANCE_REPORT.md` lists what is still open.

## Read first

Before making changes, read:

1. `AGENTS.md`
2. `docs/PRODUCT.md`
3. `docs/ARCHITECTURE.md`
4. `docs/ROADMAP.md`
5. `docs/ENGINEERING_RULES.md`
6. `docs/DATA_POLICY.md`
7. `docs/SAFETY_BOUNDARIES.md`
8. `docs/INTEGRATION_AND_COMPETITIVE_STRATEGY.md`
9. All relevant records in `docs/decisions/`

Also inspect the actual repository state, git status, existing tests, configuration, and recent history. Do not assume the repository matches an earlier prompt.

## Non-negotiable rules

- Do not silently expand the milestone or invent product requirements.
- Do not claim engineering, scientific, regulatory, or field validation that has not happened.
- Never fabricate site data, weather data, soil properties, legal constraints, energy yields, costs, emissions factors, or citations.
- Clearly label synthetic fixtures and demo data as synthetic.
- Preserve provenance and uncertainty throughout calculations and reports.
- Keep measured, observed, modelled, estimated, assumed, and unknown values distinct.
- Do not use an LLM as the numerical authority for engineering calculations.
- Do not reimplement established scientific engines without a documented reason and validation plan.
- Do not add a paid service, paid API, cloud resource, subscription, or cost-incurring dependency without explicit written user approval.
- Never change DNS, deploy publicly, create paid infrastructure, or modify external production systems without explicit written approval.
- Do not add secrets, credentials, personal data, or real customer site data to the repository.
- Do not delete, overwrite, or broadly refactor existing work without first explaining the reason and obtaining approval when the change is destructive or scope-changing.

## Working method

For each task:

1. Restate the exact objective and acceptance criteria briefly.
2. Inspect relevant code and documentation before editing.
3. Identify assumptions, risks, and dependencies.
4. Implement the smallest complete vertical slice.
5. Add or update tests alongside the implementation.
6. Run the relevant tests, lint, formatting, and type checks available in the repository.
7. Inspect the final diff for unrelated changes, secrets, generated files, and unsupported claims.
8. Update documentation when behavior, interfaces, assumptions, or scope changes.
9. Report files changed, decisions made, commands run, results, limitations, and next blockers.

If a requirement is ambiguous and materially affects architecture, safety, data licensing, or cost, stop and ask. Do not guess.

## Definition of done

A task is not done merely because code was written. It is done only when:

- acceptance criteria are met;
- relevant automated tests pass;
- validation failures are handled explicitly;
- documentation is updated;
- no unsupported engineering claim is introduced;
- the final diff is focused and reviewable;
- remaining limitations are stated honestly.

## Scope discipline

Do not start frontend, authentication, billing, collaboration, cloud deployment, real-time monitoring, generative massing, structural design, or multi-country regulatory automation unless the current task explicitly authorizes that milestone.

The first implementation should establish a reliable domain model and testable site-input/provenance foundations before adding complex simulation.
