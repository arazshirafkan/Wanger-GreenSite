# ADR 0003: Standard-Library Types in the Domain Core

- **Status:** Proposed. Implemented in V1 for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

ADR 0001 requires a framework-independent domain core. `docs/ARCHITECTURE.md` names Pydantic for boundary validation "where appropriate" but does not say whether domain types may use it.

## Options

1. **Frozen standard-library dataclasses** in the domain; Pydantic only in adapters. No runtime dependency, but some mapping code.
2. **Pydantic models throughout.** Less code, but default type coercion must be disabled consistently, and the core depends on a framework.
3. **attrs in the domain.** Convenient validators, but another dependency for little gain at this size.

## Proposed decision

Option 1. Use frozen, slotted dataclasses that enforce their own invariants and raise specific domain errors. Add Pydantic only when a real input or output format exists. Introduce mypy with the first domain types, enforced in CI from the start.

## Consequences

- The evidence slice needs no runtime dependency.
- Mapping between input schemas and domain types must be written and tested.
- Dataclasses do not check types at runtime, so constructors must check anything that is safety-relevant.

## Revisit when

Mapping code becomes a demonstrated source of defects or significant duplication.
