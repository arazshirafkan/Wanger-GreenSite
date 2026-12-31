# Wanger GreenSite

**Evidence-driven site intelligence for sustainable building feasibility.**

Wanger GreenSite is an early-stage platform concept for evaluating a building site before design decisions become expensive. Its first product slice is a traceable site-feasibility workflow: collect site inputs, attach environmental evidence, evaluate clearly bounded indicators, compare preliminary design scenarios, and produce a report that exposes its assumptions and uncertainty.

> **Project status:** release candidate 1.1.0-rc1, not independently reviewed. Its outputs are for early screening and must not be used to approve a site, building design, construction method, or regulatory compliance.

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

## What works today

- **Records:** projects, sites, boundary revisions, evidence, observations, assumptions, climate series, scenarios, and decisions.
- **Boundaries:** GeoJSON import and export, geometry checks, explicit CRS handling, and geodesic area and perimeter.
- **Climate files:** import of EnergyPlus weather files (EPW) and CSV tables. The original file is kept, with a record of what the import found.
- **Analysis:** twelve deterministic methods for site geometry, boundary orientation, solar geometry, supplied climate series, wind directions, simple massing, and the area inside a setback that you state. See `docs/ANALYSIS_METHODS.md`.
- **Comparison:** scenarios side by side, using only current and compatible results, with optional scores from weights you state a range from the stated uncertainties, and a check of how much the weights matter.
- **History:** every execution stays on record and is shown as current, stale, or superseded.
- **Decision support and reports:** rule-based findings with their basis, and JSON and Markdown reports.
- **Interfaces:** a web interface on your own computer, a local HTTP API and a command line tool for the whole workflow, including export, import, and deletion.

GreenSite does **not** calculate energy demand, daylight, irradiation, PV yield, embodied carbon, flood risk, ground conditions, or zoning compliance. Requests for these return an explicit blocked state. No external service is connected. A comparison with the open source engine pvlib is optional.

## Quick start

```bash
uv sync --locked --extra dev
uv run greensite demo    # writes a SYNTHETIC example report to reports/generated/
uv run greensite init    # creates your local database
uv run greensite serve   # then open http://127.0.0.1:8000 in a browser
```

`docs/CLI.md` has a complete example, from project to report. The server has no authentication and must stay on your own computer.

## Repository map

- `CLAUDE.md` — project-specific instructions for Claude Code.
- `AGENTS.md` — shared agent and contributor operating contract.
- `docs/PRODUCT.md` — product definition and initial user/problem scope.
- `docs/ARCHITECTURE.md` — architecture and boundaries.
- `docs/ROADMAP.md` — milestones and acceptance gates.
- `docs/ENGINEERING_RULES.md` — implementation and quality rules.
- `docs/DATA_POLICY.md` — provenance, licensing, quality, and uncertainty.
- `docs/SAFETY_BOUNDARIES.md` — permitted claims and professional boundaries.
- `docs/INTEGRATION_AND_COMPETITIVE_STRATEGY.md` — what Wanger builds, integrates, and avoids.
- `docs/INTEGRATION_CATALOG.md` — candidate tools and open questions; none is approved.
- `docs/DOMAIN_MODEL.md` — entities, rules, and relationships.
- `docs/ANALYSIS_METHODS.md` — formulas, checks, and limits of each method.
- `docs/ENGINE_ADAPTERS.md` — contract for external engines, and an evaluation of candidates.
- `docs/SCIENTIFIC_VALIDATION.md` — comparisons with independent software.
- `docs/WEB_INTERFACE.md` — the web interface: pages, design, and limits.
- `docs/API.md` — endpoints and examples.
- `docs/CLI.md` — commands and a complete example.
- `docs/SECURITY.md` — safeguards and known gaps.
- `docs/TESTING.md` — test layers and how to run them.
- `docs/INSTALLATION.md` — installation and upgrade.
- `docs/TROUBLESHOOTING.md` — common problems.
- `docs/LOCAL_DEVELOPMENT.md` — setup, quality checks, and dependency changes.
- `docs/decisions/` — durable architecture decision records, each with an explicit status.
- `docs/proposals/` — design proposals; not decisions.
- `docs/audits/` — audits of the repository, methods, security, and decisions.
- `docs/release/` — release notes, acceptance criteria, and the starting baseline.
- `validation/` — comparison scripts and their recorded results.
- `artifacts/greensite-v1-audit/` — audit of the earlier version 0.1.0. It is history: its checksums and findings do not describe the present code.

## Development status

The V1 methods have automated reference tests but no independent expert review. `docs/ROADMAP.md` lists the open gates.

## Contributing

Read `AGENTS.md`, `CLAUDE.md`, and the relevant documents under `docs/` before changing scope or architecture. Every implementation change must include appropriate tests and a clear report of what changed, what was tested, and what remains unresolved.

## License

No license has been selected yet. Until one is added, assume standard copyright applies; do not treat this repository as granting permission to reuse its contents.
