# Integration and Competitive Strategy

## Strategic objective

Wanger GreenSite aims to own the trusted, end-to-end decision workflow for site feasibility and sustainable building decisions. It does **not** need to own every scientific solver, dataset, authoring tool, or specialist capability.

Our competitive objective is to become the neutral decision and orchestration layer that connects fragmented tools, validates and contextualizes their outputs, compares alternatives on a consistent basis, and preserves the evidence behind every decision.

This is an ambition and a strategy, not a claim of market leadership or a guarantee of adoption.

## Four strategic modes

Every major capability must be assigned deliberately to one of these modes.

### 1. Build & Own

Build capabilities when they create durable differentiation, control the quality and trust model, or form the central workflow:

- site/project context and canonical site representation;
- evidence, provenance, assumptions, uncertainty, and quality model;
- analysis orchestration and decision traceability;
- scenario comparison using explicit, comparable metrics;
- normalization and interpretation of results from multiple methods/providers;
- transparent, reproducible reports and decision history;
- multi-objective decision support with visible trade-offs and no hidden ranking logic.

### 2. Integrate & Partner

Prefer established specialist tools when they are mature, trusted, and materially better than rebuilding them. Candidate categories include BIM/CAD, GIS, climate/weather datasets, daylight and energy simulation, PV analysis, life-cycle assessment, and geospatial processing.

Examples for evaluation, not commitments or endorsements: Autodesk/Revit, Rhino/Grasshopper, EnergyPlus, Ladybug Tools, Radiance, PVsyst, SAM, IFC-compatible tools, GIS platforms, and LCA providers.

Before any integration is selected, verify:
- documented API/SDK availability and technical fit;
- commercial-use rights, redistribution limits, and attribution requirements;
- pricing, quotas, rate limits, and operational cost;
- data ownership, privacy, retention, and export rights;
- supported versions, maintenance status, and compatibility;
- whether the integration requires a separate user license;
- fallback and exit options if the provider changes terms or disappears.

An API or SDK being accessible does **not** imply permission to embed, resell, redistribute, automate, or commercially expose the underlying product. Obtain appropriate legal/commercial approval before implementation or launch.

### 3. Compete Selectively

Compete where current workflows are fragmented or fail to provide:
- continuity from raw site information to defensible decisions;
- transparent comparison across different specialist tools;
- traceable assumptions, sources, method versions, and uncertainty;
- portable project data and practical interoperability;
- understandable reports that connect technical outputs to decisions.

Do not compete by cloning mature products feature-for-feature without evidence of a user problem and a credible advantage.

### 4. Defer or Avoid

Defer capabilities that are expensive, commoditized, legally constrained, weakly differentiated, or outside the current validated milestone. Avoid reverse engineering proprietary systems, bypassing access controls, scraping against terms, or making unsupported equivalence claims.

## Architecture consequences

The product should be:

- **Vendor-neutral:** the domain model must not be shaped around one provider's proprietary schema.
- **API-first where justified:** define stable internal application contracts before exposing public APIs.
- **Adapter-based:** isolate each provider or engine behind a narrow, replaceable adapter.
- **Standards-oriented:** prefer documented, portable formats such as IFC, GeoJSON, GeoPackage, CSV, and other formats where they fit the data.
- **Evidence-preserving:** retain source identity, timestamps, license/terms metadata, transformations, method and engine versions, units, quality, and uncertainty.
- **Resilient:** support graceful degradation, explicit unavailable states, and provider substitution where feasible.
- **Independently reviewable:** validate outputs against reference cases or independent methods before presenting them as decision-grade.

Canonical internal contracts are owned by Wanger. Provider-specific payloads are mapped at adapter boundaries; they must not leak into domain entities or become the only representation of project data.

A normalized result must not erase important differences between methods. Store method identity, version, assumptions, units, input coverage, quality flags, and known limitations alongside normalized values.

## Build-vs-buy-vs-partner decision record

For each candidate capability, document:
1. User problem and workflow value.
2. Build, integrate, partner, buy, or defer recommendation.
3. Evidence that the external capability is mature and fit for purpose.
4. API/SDK and format availability.
5. Licensing and commercial-use status.
6. Total cost, quotas, support, and maintenance burden.
7. Data portability, privacy, and lock-in risks.
8. Validation approach and acceptance criteria.
9. Fallback, substitution, and exit strategy.
10. Decision owner, date, and review trigger.

Unknown licensing, pricing, or API terms are blockers, not assumptions to fill optimistically.

## Current milestone boundary

This strategy does not authorize implementation of vendor integrations, external API calls, credentials, paid services, or broad plugin frameworks during the repository foundation phase.

For Phase 0, agents may inspect the existing code and propose:
- the smallest useful port/adapter boundary;
- canonical internal data contracts;
- provider capability and normalized-result concepts;
- an integration evaluation template;
- a short list of candidate engines for later research.

They must not build speculative adapters, call external services, create accounts, obtain credentials, accept terms, incur costs, or expand the current Site Feasibility Foundation milestone.

## Strategic rule

**Build where strategic advantage matters. Integrate where mature technology is better. Partner where commercial value exists. Preserve an independent exit path wherever dependency risk matters.**

The goal is to own the decision workflow and trust layer, not to rebuild the entire architecture, energy, GIS, BIM, and sustainability software industries.
