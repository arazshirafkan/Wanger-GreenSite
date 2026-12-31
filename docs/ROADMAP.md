# Roadmap

Roadmap items are hypotheses and gates, not promises or fixed delivery dates. A later phase starts only when its entry criteria are met.

## Phase 0 — Repository and engineering foundation

- [x] Establish product, architecture, safety, data, and agent contracts.
- [x] Establish Python package, quality tooling, and minimal CI.
- [x] Define the first domain model and validation strategy (ADRs 0003 to 0005 are proposed, not accepted).
- [x] Review initial dependencies and licenses (`docs/LOCAL_DEVELOPMENT.md`).

**Exit gate:** clean CI, documented domain boundaries, reproducible local setup, and an agreed first vertical slice.

## Phase 1 — Site and evidence foundation

- [x] Site/project domain model.
- [x] Geometry and coordinate-reference validation.
- [x] Evidence/provenance model.
- [x] Explicit units, quality flags, and missing-data representation.
- [x] Deterministic fixtures and boundary tests.

**Exit gate:** a site and its evidence can be represented and validated without relying on a live provider.

## Phase 2 — First verified site indicators

- [ ] Select one or two indicators with accessible, documented source data.
- [x] Define calculation method, input requirements, limitations, and tolerances for the V1 methods.
- [ ] Implement provider adapter(s) behind interfaces.
- [x] Build repeatable reference tests and compare against trusted references.
- [x] Produce a transparent result record.
- [ ] Obtain independent review of the V1 methods. **This gate is open: nobody outside the implementation has reviewed them.**

**Exit gate:** independent review supports the stated method and its bounded use. If validation is unavailable, the indicator remains experimental.

## Phase 3 — Preliminary scenario comparison

- [x] Define a constrained scenario input format.
- [x] Compare only metrics with defensible methods and sufficient inputs.
- [x] Make assumptions and trade-offs visible.
- [x] Prevent unsupported ranking or false precision.
- [x] Compare only current results, and test the effect of weights.
- [ ] Confirm with a reviewer that scenario differences are reproducible and understandable.

**Exit gate:** a reviewer can reproduce and understand why scenarios differ.

## Phase 4 — Report and workflow usability

- [x] Generate a report with sources, dates, methods, assumptions, uncertainty, and limitations.
- [x] Add a complete command line workflow.
- [x] Add a graphical interface for one user on one computer. The owner authorized it on 2026-12-31.
- [ ] Conduct usability tests with target users.

**Exit gate:** target users can complete the workflow and correctly interpret its warnings.

## Version 1.1.0-rc1

[V1_FINAL_ACCEPTANCE_REPORT](release/V1_FINAL_ACCEPTANCE_REPORT.md) has its state, [V1_1_ROADMAP](release/V1_1_ROADMAP.md) the next steps, and [FINAL_RELEASE_CHECKLIST](release/FINAL_RELEASE_CHECKLIST.md) what a stable release needs.

## Version 1.0.0-rc1

`docs/release/RELEASE_NOTES_1.0.0-rc1.md` describes the release candidate, and `docs/release/ACCEPTANCE.md` its criteria. A stable 1.0.0 needs the open reviews above, the owner's decision on ADRs 0003 to 0010, and a license.

## Integration strategy gate

Before any specialist engine or data provider is integrated, create a decision record covering user value, build-vs-integrate-vs-partner rationale, API/SDK fit, commercial and license rights, pricing/quotas, privacy/data governance, validation, maintenance, portability, fallback, and exit strategy. Unknown terms or costs block selection.

The foundation phase may propose the smallest necessary adapter boundaries and canonical result contracts only. It must not build speculative adapters or a generic plugin framework.

## Later strategic directions (not authorized by this roadmap alone)

- building energy simulation and optimization;
- renewable-energy system sizing and hybrid optimization;
- embodied carbon and life-cycle assessment;
- BIM/IFC/Revit/Rhino interoperability;
- regulatory datasets and jurisdiction-specific checks;
- collaboration, accounts, billing, APIs, and integrations;
- operational digital twins and live monitoring.

Each direction requires a separate product decision, data/license review, technical validation plan, and user evidence.
