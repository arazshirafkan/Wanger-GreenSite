# ADR 0002: Integration-First, Vendor-Neutral Product Strategy

- **Status:** Accepted strategic direction; implementation details remain subject to later ADRs.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite product/architecture leadership

## Context

Wanger GreenSite needs capabilities spanning site data, geospatial analysis, climate, energy, daylight, BIM, renewables, and life-cycle assessment. Rebuilding every specialist engine would create unnecessary cost, validation burden, and a weak basis for differentiation. Depending entirely on one vendor would create lock-in and threaten portability and continuity.

## Decision

Wanger GreenSite will own its canonical project/site context, evidence and provenance model, analysis orchestration, cross-method normalization, scenario comparison, decision traceability, and reporting workflow.

Mature specialist capabilities will be integrated or accessed through partnerships when technical fit, licensing, commercial rights, cost, data governance, and validation are acceptable. Competition will focus selectively on fragmented workflows and missing interoperability rather than indiscriminate feature cloning.

The architecture will remain vendor-neutral, adapter-based, standards-oriented, and replaceable. Provider-specific schemas remain at adapter boundaries. Normalized results retain method identity, version, units, assumptions, quality, uncertainty, and limitations.

## Consequences

### Positive
- Focuses engineering effort on differentiated workflow and trust capabilities.
- Avoids unnecessary duplication of mature scientific software.
- Improves portability and the ability to replace providers.
- Creates a consistent evidence trail across heterogeneous tools.

### Costs and risks
- Integrations introduce licensing, versioning, API availability, cost, and operational risks.
- Normalization can hide meaningful methodological differences if poorly designed.
- Adapter boundaries require careful contracts and compatibility tests.
- Partner dependency must be actively managed.

## Guardrails

- No paid service, API, cloud resource, or external infrastructure without explicit written user approval.
- No integration implementation before documented API/SDK, license, commercial-use, cost, privacy, and validation review.
- No reverse engineering, terms circumvention, or unsupported equivalence claims.
- No speculative adapters or plugin framework in Phase 0.
- Maintain exportability and a credible fallback/exit path for strategically important providers.

## Revisit when

A concrete user workflow requires a specific external capability, a provider changes its terms or availability, validation reveals a method limitation, or the cost/benefit of building versus integrating materially changes.
