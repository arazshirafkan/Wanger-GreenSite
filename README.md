# Wanger GreenSite

**Evidence-driven site intelligence for sustainable building feasibility.**

Wanger GreenSite is an early-stage platform concept for evaluating a building site before design decisions become expensive. Its first product slice is a traceable site-feasibility workflow: collect site inputs, attach environmental evidence, evaluate clearly bounded indicators, compare preliminary design scenarios, and produce a report that exposes its assumptions and uncertainty.

> **Project status:** foundation / pre-MVP. This repository does not yet provide validated engineering outputs and must not be used to approve a site, building design, construction method, or regulatory compliance.

## Product principles

1. **Evidence before confidence.** Every material result must be traceable to inputs, sources, methods, timestamps, and assumptions.
2. **Measured, modelled, estimated, and unknown are different states.** Never present one as another.
3. **Uncertainty is a first-class output.** Missing or weak data must reduce confidence and may block a conclusion.
4. **Use proven engines where appropriate.** Integrate established scientific tools and open standards instead of casually reimplementing them.
5. **Own the workflow, integrate the engines.** Wanger owns the evidence, orchestration, comparison, and decision layer; mature specialist tools are integrated when licensing, cost, and validation permit.
6. **Open by design.** Prefer documented interfaces and portable formats; keep providers replaceable and avoid vendor lock-in.
7. **Human engineering judgment remains essential.** The product supports decisions; it does not replace licensed professionals, field surveys, or statutory approval.
8. **Build in validated slices.** A small, testable and useful workflow is better than a broad collection of unverified features.

## Initial scope

The first milestone is **Site Feasibility Foundation**:

- represent a site and its boundary using explicit, validated inputs;
- preserve provenance for every imported or user-provided dataset;
- distinguish known values, derived values, estimates, assumptions, and missing values;
- establish a small set of explainable site and climate indicators;
- compare scenarios only when their inputs and methods are sufficiently defined;
- generate a report that includes sources, methods, assumptions, limitations, and uncertainty.

The first milestone is not a full BIM authoring tool, structural design system, permitting authority, live building-management platform, or universal building simulator.

## Repository map

- `CLAUDE.md` — project-specific instructions for Claude Code.
- `AGENTS.md` — shared agent and contributor operating contract.
- `docs/PRODUCT.md` — product definition and initial user/problem scope.
- `docs/ARCHITECTURE.md` — proposed architecture and boundaries.
- `docs/ROADMAP.md` — milestones and acceptance gates.
- `docs/ENGINEERING_RULES.md` — implementation and quality rules.
- `docs/DATA_POLICY.md` — provenance, licensing, quality, and uncertainty.
- `docs/SAFETY_BOUNDARIES.md` — permitted claims and professional boundaries.
- `docs/LOCAL_DEVELOPMENT.md` — setup, quality checks, and dependency changes.
- `docs/decisions/` — durable architecture decision records, each with an explicit status.
- `docs/proposals/` — design proposals; not accepted decisions.

## Development status

The repository is being established before implementation. The initial technology choices are deliberately conservative and may be changed through a documented decision record before they become architectural commitments.

## Contributing

Read `AGENTS.md`, `CLAUDE.md`, and the relevant documents under `docs/` before changing scope or architecture. Every implementation change must include appropriate tests and a clear report of what changed, what was tested, and what remains unresolved.

## License

No license has been selected yet. Until one is added, assume standard copyright applies; do not treat this repository as granting permission to reuse its contents.
