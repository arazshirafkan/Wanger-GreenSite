# ADR 0001: Modular Monolith and Domain-First Foundation

- **Status:** Accepted for the initial foundation; revisitable with evidence.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner.

## Context

The product spans geospatial data, climate, energy simulation, scenario comparison, reporting, and later integrations. Starting with distributed services or a large web application would create operational complexity before the domain and validation requirements are understood.

## Decision

Start with a Python modular monolith. Establish a framework-independent domain and application core, with provider and interface adapters at the edges. Build and validate the first domain/evidence vertical slice before committing to a full UI, database, or cloud architecture.

## Consequences

### Positive

- Lower setup and operating cost.
- Easier deterministic testing of domain logic.
- Clear seams for future provider and interface integrations.
- Less premature infrastructure and deployment complexity.

### Trade-offs

- Module boundaries must be maintained intentionally.
- A later scale or team-ownership need may justify extracting services.
- Some future geospatial and simulation dependencies may be large and require separate deployment decisions.

## Revisit when

Measured performance, independent deployment needs, team ownership, or integration constraints provide concrete evidence that the modular monolith is insufficient.
