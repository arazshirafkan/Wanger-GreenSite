# Architecture

## Status

Implemented for V1, except where marked below. Changes go through architecture decision records.

## Architectural style

Start with a **modular monolith** and a Python domain/core package. Do not split into microservices before scale, ownership, or deployment evidence justifies the operational cost.

Keep the domain core independent from web frameworks, storage engines, external data vendors, and user-interface technology.

## Initial technology direction

- Python 3.12 or newer, subject to runtime availability and dependency compatibility.
- `uv` for Python project and dependency management.
- Pydantic for boundary/schema validation where appropriate.
- pytest for automated tests.
- Ruff for linting and formatting.
- Shapely and pyproj only when geometry/CRS functionality is introduced and tested.
- FastAPI may be introduced when a real API boundary is required.
- PostGIS, raster processing, EnergyPlus, Radiance, pvlib, and other specialist engines are later integrations, not automatic first-commit dependencies.

Do not add a dependency just because it appears on this list. Each dependency needs a concrete use, license check, maintenance check, and test strategy.

## Proposed logical layers

### 1. Domain

Owns core concepts and invariants:

- Project
- Site and SiteBoundary
- CoordinateReference
- DatasetReference / Evidence
- Measurement or typed observation
- Assumption
- AnalysisMethod
- Indicator / Result
- Scenario
- Uncertainty and QualityFlag

Domain code must not call network services, read environment variables, or depend on a web framework.

### 2. Application

Coordinates use cases:

- create/validate site;
- register evidence;
- evaluate an indicator;
- compare supported scenarios;
- assemble a report.

Application services orchestrate domain logic and ports. They do not contain provider-specific HTTP logic.

### 3. Ports and adapters

Define interfaces for external capabilities:

- terrain/elevation provider;
- climate/weather provider;
- solar resource provider;
- map/context provider;
- persistence;
- report rendering.

Adapters implement these interfaces and preserve provider metadata and license constraints. Provider-specific fields must not leak into the domain model without an explicit mapping.

### 4. Infrastructure

Contains provider clients, persistence implementations, file import/export, observability, and later deployment concerns.

### 5. Interfaces

CLI, API, and UI are delivery mechanisms. They call application use cases and must not own engineering calculations.

## Implemented structure

| Package | Contents | May import |
| --- | --- | --- |
| `domain` | Entities, value objects, result and comparison contracts | standard library only |
| `ports` | Persistence, geospatial, clock, and identifier interfaces | `domain` |
| `analysis` | Engine contracts and the built-in methods | `domain` |
| `application` | Use cases | `domain`, `ports`, `analysis`, `reporting` |
| `reporting` | Report contract and Markdown rendering | `domain` |
| `adapters` | pyproj and Shapely processing; GeoJSON, EPW, and CSV; pvlib | `domain`, `ports`, and `analysis/contracts.py` |
| `infrastructure` | Database, migrations, settings | any inner layer |
| `interfaces` | HTTP API, web interface, command line, demo | any layer |
| `bootstrap.py` | Connects use cases to adapters | any layer |

`tests/unit/test_architecture.py` enforces the import rules for the first six packages.

An external engine implements `ExternalEngine` in `analysis/contracts.py`. [ENGINE_ADAPTERS](ENGINE_ADAPTERS.md) has the rules and an evaluation of candidate tools. An engine cannot replace a result of GreenSite.

`interfaces/views.py` defines the API responses, so stored records can change without changing the API.

## Updates and transactions

Each use case is one transaction. An error rolls everything back.

- **Versions:** projects, sites, and assumptions have a version. An update names the version it is based on. Changes to different fields are merged. A change to a field that someone else changed since is refused with `version_conflict`. Every update is kept in a change history.
- **SQLite:** a writer takes the write lock at the start (`BEGIN IMMEDIATE`), so writers run one after another. Readers see one consistent state through the write-ahead log. A writer that waits too long gets `busy`, and nothing is stored.
- **PostgreSQL:** an update locks its row (`SELECT ... FOR UPDATE`). Reports use `REPEATABLE READ`.
- **Analyses** run without a lock. The run is stored as `running` first and completed afterwards.

## Invalid stored records

A record is checked again when it is read. If it breaks a rule, it is never used or silently dropped: lists, reports, and exports name it with the reason, and analyses that need it are blocked. Other records are unaffected.

## Preparing for a hosted version

Not implemented, and not authorized. GreenSite is **not** ready for a network. If the owner decides on a hosted version, these parts are needed, and the present design leaves room for each:

| Need | Where it would go | What exists now |
| --- | --- | --- |
| Authentication | In front of the API, by an established identity provider (OpenID Connect) | Nothing |
| Roles and permissions | In the application services, so that the API and command line follow the same rules | Every use case is one method of a service |
| Separation of projects | A project identifier on every query, tested for each endpoint | Records belong to a project; there is no owner |
| Rate and size limits | In front of the API, plus a limit on stored data for each project | Limits for one request |
| Audit trail | A record of who did what, which nobody can change | A change history without a person |
| File storage | A port with an object store and a virus check | Files in the database, with checksums |
| Encryption | TLS in front of the API, and encrypted disks | Nothing |
| Backup and recovery | Database backups with a tested restore | Project export |
| Long calculations | A queue and separate worker processes | Calculations run within a request |

A security review by someone outside the implementation comes before the first user.

Not implemented: provider ports for climate, terrain, maps, or file storage. No V1 use case needs them.

## Data flow

Input -> validation -> provenance registration -> normalization with units/CRS -> application use case -> versioned method -> result with quality/uncertainty -> report projection.

A failed or incomplete upstream step must produce an explicit failure or warning, not a fabricated fallback value.

## Numerical and geospatial rules

- Coordinate reference systems must be explicit; never assume latitude/longitude for arbitrary coordinates.
- Preserve original source values and metadata when transforming data.
- Record transformations, software/method versions, units, and tolerances.
- Use geodesic/projected calculations appropriate to the task; do not calculate area or distance in degrees.
- Avoid premature precision. Report precision must reflect source quality and method limitations.
- Keep time zones and observation periods explicit for time-dependent datasets.

## Integration strategy

The governing strategy is documented in `docs/INTEGRATION_AND_COMPETITIVE_STRATEGY.md` and ADR 0002.

Wanger owns the canonical domain contracts, evidence/provenance, orchestration, normalization, scenario comparison, and decision/report workflow. Specialist engines and datasets are integrated through narrow, replaceable ports/adapters when their technical, licensing, commercial, cost, privacy, and validation conditions are acceptable.

Use open and portable standards such as IFC, GeoJSON, GeoPackage, and CSV where appropriate. Provider-specific payloads must remain at adapter boundaries. Normalization must preserve method/engine identity and version, units, assumptions, coverage, provenance, quality, uncertainty, and limitations; never imply that different methods are interchangeable merely because their outputs share a unit.

Design for graceful degradation and provider substitution where feasible. Every strategically important integration needs a documented fallback/export/exit path. API access alone does not grant commercial embedding, redistribution, or resale rights.

Phase 0 may propose minimal ports and canonical contracts but must not implement speculative adapters, plugin frameworks, external calls, credentials, or paid integrations.

## Explicit non-goals

No microservices, Kubernetes, mandatory cloud platform, paid API, proprietary data lock-in, or LLM-generated engineering calculations in the foundation.
