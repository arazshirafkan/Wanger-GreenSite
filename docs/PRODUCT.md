# Product Definition

## Product thesis

Wanger GreenSite helps people make better early-stage decisions about a building site by bringing site context, climate evidence, preliminary design alternatives, performance analysis, and transparent reporting into one traceable workflow.

The product should help answer:

> Given the evidence currently available for this site, what can we responsibly conclude, what design directions are worth investigating, and what additional information is needed before committing?

It must not pretend that incomplete desktop data can replace geotechnical investigation, surveying, engineering design, legal review, or statutory approval.

## Initial user and job

### Initial user hypothesis

A small architecture or building-development team evaluating a prospective low- to mid-rise residential or commercial project.

This is a hypothesis to validate, not a proven market fact.

### Core job

Before committing substantial design effort, understand the site's constraints and opportunities, compare a small number of defensible early-stage options, and communicate the evidence and unknowns to the project team.

## Initial workflow

1. Create a project and define a site boundary.
2. Enter or import known site facts and attach source evidence.
3. Retrieve supported environmental/context datasets through replaceable provider adapters.
4. Review data coverage, age, resolution, licensing, and quality warnings.
5. Calculate a deliberately small set of transparent indicators.
6. Define or import preliminary building scenarios when supported by the milestone.
7. Compare scenarios using explicit metrics and assumptions.
8. Export a report with sources, methods, uncertainty, limitations, and required follow-up investigations.

## Initial scope boundaries

### In scope for the foundation

- site identity and geometry input model;
- coordinate reference system awareness;
- provenance and data-quality model;
- explicit units and typed quantities;
- deterministic, explainable calculations;
- structured warnings and missing-data states;
- reproducible scenario/result records;
- report data contract and test fixtures.

### Not in the first foundation

- automated legal zoning conclusions;
- structural or geotechnical design;
- guaranteed energy production or financial return;
- detailed HVAC sizing;
- full BIM authoring or automatic construction documentation;
- live IoT/BMS monitoring;
- automatic permit applications;
- all countries, building types, and climate zones;
- autonomous AI design approval.

## Product quality attributes

1. **Traceability:** a reviewer can trace a result to inputs and methods.
2. **Honesty:** unknowns and uncertainty remain visible.
3. **Reproducibility:** the same versioned inputs and method produce the same result within documented numerical tolerances.
4. **Interoperability:** open, documented formats and provider-neutral boundaries.
5. **Usability:** non-specialists can understand warnings without mistaking them for professional certification.
6. **Extensibility:** additional climate, energy, cost, carbon, and regulatory modules can be added without coupling the core domain to one vendor.

## Current state

Version 1.0.0-rc1 covers steps 1, 2, and 4 to 8 of the workflow, through the API and the command line. Step 3 is not implemented: users supply all data. The user hypothesis has not been tested.

## Success criteria for the first usable slice

A reviewer can create a site record, validate its basic geometry and coordinate reference, attach a provenance record to an input dataset, calculate at least one explicitly bounded deterministic indicator, and inspect a report payload that exposes units, method/version, source, assumptions, and limitations.

No market, accuracy, or engineering-performance claim is accepted without independent evidence.
