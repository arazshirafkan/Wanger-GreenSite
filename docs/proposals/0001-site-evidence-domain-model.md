# Proposal 0001: Site and Evidence Domain Model

- **Status:** Historical. V1 implemented most of this proposal and changed some parts. `docs/DOMAIN_MODEL.md` and the ADRs describe the current design.
- **Date:** 2026-12-31
- **Covers:** Roadmap Phase 1 (site and evidence foundation).
- **Related decisions:** ADRs [0003](../decisions/0003-standard-library-domain-types.md), [0004](../decisions/0004-geometry-and-crs-libraries.md), and [0005](../decisions/0005-classified-values-units-and-uncertainty.md), plus the open questions in section 11.

## Assessment of the current architecture

The modular monolith and layer boundaries in `docs/ARCHITECTURE.md` and ADR 0001 are sufficient for this slice. No restructuring is needed. Three gaps must be settled before domain code is written:

1. The value classifications differ between documents (section 11, question 1).
2. No document says how domain types stay independent of geometry libraries while still guaranteeing a valid boundary (sections 4 and 5).
3. Units, unknowns, and uncertainty are required, but their representation is not defined (sections 6 to 8).

## 1. Recommended domain model

| Concept | Kind | Purpose |
| --- | --- | --- |
| `Project` | Entity | Groups sites under evaluation. |
| `Site` | Entity | Identity of a place; owns its boundary revisions. |
| `SiteBoundary` | Entity, immutable revision | Boundary as supplied, with its CRS and evidence. A correction creates a new revision. |
| `EvidenceRecord` | Entity, immutable | One dataset, document, or user statement, with the provenance fields in `docs/DATA_POLICY.md`. |
| `Observation` | Entity, immutable | One classified property of a site, linked to its evidence. |
| `Assumption` | Entity, immutable | A value or statement chosen for analysis, with its rationale and who chose it. |
| `QualityFlag` | Value object | A named limitation with an explanation. |

`Observation` covers measured, observed, modelled, and estimated values, separated by classification. Separate classes for each would duplicate the same fields. `Assumption` is separate because it has a rationale and an author instead of a source; it must never be stored as an observation.

`Scenario`, `Indicator`, and `AnalysisMethod` belong to later phases and are left out.

## 2. Entity relationships

```text
Project 1 ──── * Site
Site    1 ──── * SiteBoundary   (revisions; at most one current)
Site    1 ──── * Observation
Site    1 ──── * Assumption
SiteBoundary * ──── 1 EvidenceRecord
Observation  * ──── 1..* EvidenceRecord
```

- Entities refer to each other by typed identifier, not by object reference. This keeps them serializable and avoids choosing a persistence design now.
- A site may exist without a boundary. That state is explicit, and calculations that need a boundary must refuse to run.
- Checking that a referenced identifier exists is an application-layer task, because one entity cannot see the others.

## 3. Value objects

- `ProjectId`, `SiteId`, `EvidenceId`, and similar distinct identifier types.
- `Quantity`: finite magnitude and unit.
- `Unknown`: a reason such as not provided, not available, or not established.
- `ValueClassification`: see ADR 0005.
- `Uncertainty`: see section 8.
- `CoordinateReference`: authority and code, or a WKT2 definition, as supplied.
- `Ring` and `Position`: immutable coordinates in the declared axis order.
- `ObservationPeriod`: timezone-aware instant or interval.
- `LicenseTerms`: terms, attribution, and a reference; any part may be unknown.

## 4. Validation boundaries

| Stage | Layer | Checks | On failure |
| --- | --- | --- | --- |
| Parse | Interface or adapter | Format, types, required fields | Reject with field-level errors |
| Construct | Domain | Finite numbers, closed rings, at least three distinct vertices, timezone present, unit fits property | Domain error; the object is not created |
| Verify geometry and CRS | Application, through a port | CRS exists, axis order, area of use, self-intersection, holes | Recorded verification failure; the supplied input is kept |
| Check suitability | Application | Required inputs are present and good enough for the method | Result is blocked or downgraded |

A `SiteBoundary` that has only been constructed is **unverified**. Verification returns a separate record that names the boundary revision, outcome, findings, and library and EPSG database versions. Calculations require a successful verification record. Invalid geometry is never repaired automatically, because a repair changes the claimed site.

The states required by `docs/ENGINEERING_RULES.md` map as follows:

- **Invalid:** an error or a failed verification.
- **Absent:** `Unknown`.
- **Stale or low quality:** a `QualityFlag`.
- **Unsupported:** a specific domain error.

## 5. Coordinate reference strategy

- Every boundary declares its CRS. A missing CRS is an error, never an assumed EPSG:4326.
- Store coordinates as supplied. Transformed coordinates are derived records that name the operation, its stated accuracy, and the software versions.
- Declare the axis order explicitly. EPSG:4326 is defined as latitude then longitude, while GeoJSON (RFC 7946) uses longitude then latitude.
- Start with two-dimensional boundaries. Reject heights explicitly instead of dropping them; vertical datums need their own decision.
- Compute area geodesically, or in a CRS chosen and recorded for the task. Never use degrees or Web Mercator for area.
- Keep PROJ network access off, and fail when the best transformation is unavailable instead of silently accepting a worse one. In pyproj this needs both `only_best=True` and `errcheck=True`; also reject non-finite output.

### Evidence

Measured in a throwaway environment on 2026-12-31 with pyproj 3.8.0 (PROJ 9.8.1, EPSG v12.029), Shapely 2.2.0 (GEOS 3.14.1), and Python 3.13. All coordinates were **synthetic**. This compares software behavior; it does not validate any engineering method.

| Test | Result |
| --- | --- |
| Planar area of a 100 m square near 52°N, EPSG:32632, on the central meridian | 0.080% below the geodesic area |
| The same near the zone edge | 0.024% above |
| The same in EPSG:3857 (Web Mercator) | 163% above |
| Standard-library shoelace formula against Shapely, same coordinates | Agreed to within 1e-11 m², after moving the origin to the first vertex |
| Shoelace formula on a self-intersecting ring | Returned a plausible 1500 m² with no error; Shapely reported the ring as invalid |
| Axis order | EPSG:4326 and EPSG:31468 are north then east; EPSG:32632 is east then north |
| Axis unit | EPSG:2263 uses the US survey foot, not the metre |
| OSGB36 to WGS 84 without the national grid file | Best operation unavailable; the first fallback states 2 m accuracy |
| The same with pyproj's `only_best=True` | Returned infinite coordinates without an error; an error was raised only with `errcheck=True` as well |

### Standard library or geospatial libraries

| Need | Standard library | pyproj | Shapely |
| --- | --- | --- | --- |
| Hold coordinates and a CRS identifier | Sufficient | Not needed | Not needed |
| Planar area of a simple ring | Sufficient | No | Yes |
| Check that a CRS exists; read its axes, units, and area of use | Not practical: needs the EPSG database | Yes | No |
| Transform coordinates; geodesic area | Not practical to reimplement or validate | Yes | No |
| Self-intersection, holes, multipart validity | Possible but error-prone in floating point | No | Yes |

The standard library is enough to **record** a boundary but not to **verify** one. Reimplementing geodesy or robust geometry would also conflict with the repository's rule on established scientific engines.

## 6. Unit representation

| Option | For | Against |
| --- | --- | --- |
| Units in field names | Simple | Cannot represent a generic observation |
| Small closed `Unit` enum with `Quantity` | No dependency; easy to review; rejects unsupported units | Conversions must be added and tested one by one |
| Pint | Broad unit algebra | Four transitive dependencies; registry state; more than Phase 1 needs |

**Recommendation:** use the closed enum, plus unit-bearing names for scalar fields. Keep the original text and unit as supplied. Add a conversion only when a method needs it, and test it against a cited definition. Reconsider Pint when methods need compound-unit algebra.

Use finite `float` magnitudes for physical quantities. Decimal arithmetic would not improve measurement accuracy, and keeping the source text preserves its stated precision. Money is out of scope.

## 7. Provenance model

- `EvidenceRecord` has one field for each item in the Data Policy. A field that applies but is unavailable holds `Unknown` with a reason; it is never blank or guessed.
- Retrieval time, publication time, and observation period are separate fields.
- Evidence is immutable. New or corrected metadata creates a record that supersedes the old one.
- Store a SHA-256 checksum when the original bytes are available. `hashlib` is sufficient.
- User statements are evidence too, with the user's role as the source. Do not store personal details in Phase 1.
- Each derived value records its input identifiers, method and version, parameters, and software versions.

W3C PROV is a useful vocabulary reference (entity, activity, agent). Adopting its full model or an RDF dependency is not justified now.

## 8. Uncertainty representation

`Uncertainty` is one of these explicit forms:

- **Not stated:** the source gives none. This is not zero.
- **Standard uncertainty:** one standard deviation, in the quantity's unit.
- **Expanded uncertainty:** half-width with coverage factor, and coverage probability if stated.
- **Interval:** lower and upper limits, with their stated meaning.

The terms follow the *Guide to the Expression of Uncertainty in Measurement* (JCGM 100:2008). Classification, quality flags, and uncertainty stay independent: a measured value can be stale, and a modelled value can have a well-stated interval. No combined confidence score is proposed. Propagation is deferred until a method defines it.

## 9. Recommended dependencies and licenses

Versions and licenses come from PyPI metadata and wheel contents inspected on 2026-12-31. This is an engineering inventory, not legal advice.

| Package | License | Installed size | Recommendation |
| --- | --- | --- | --- |
| None (standard library) | n/a | n/a | Evidence and observation slice |
| pyproj 3.8.0 | MIT; bundles PROJ (MIT) and other native libraries; needs certifi (MPL-2.0) | About 34 MB | Add with the boundary slice |
| Shapely 2.2.0 | BSD-3-Clause; bundles GEOS (LGPL-2.1) | About 8 MB, plus about 59 MB for NumPy | Add with the boundary slice |
| Pydantic 2.14.4 | MIT | Not measured | Add when a real input format is introduced |
| Pint 0.26.2 | BSD-3-Clause | Not measured | Not now |
| mypy 2.5.0 | MIT | Development only | Add with the first domain types |
| Hypothesis 6.179.0 | MPL-2.0 | Development only | Consider with the boundary slice |
| GeoPandas, GDAL, PostGIS | Not reviewed | Not measured | Not justified by Phase 1 |

Before distributing a bundled application, review the LGPL terms for GEOS and the terms of the EPSG dataset supplied with PROJ.

## 10. Testing strategy

- **Domain:** normal, boundary, invalid, missing, and uncertain cases for every invariant. No network, clock, or geospatial library.
- **Independence:** a test that importing the domain package does not import pyproj, Shapely, or Pydantic.
- **Geometry and CRS:** synthetic rings for self-intersection, holes, duplicate vertices, unclosed rings, and tiny areas; swapped axes; unknown codes; coordinates outside the area of use; non-metre axes.
- **Reference values:** published test points with a citation and a stated tolerance. Comparing a library only with itself is a regression test, not validation.
- **Time:** reject timezone-naive values; inject the clock.
- **Classification:** `Unknown` never becomes zero or an empty string, and synthetic labels survive every conversion.
- **Fixtures:** visibly labelled synthetic, in clearly artificial locations.

## 11. Risks and unresolved design decisions

| # | Question | Recommendation |
| --- | --- | --- |
| 1 | The Data Policy lists *synthetic* as a classification, `CLAUDE.md` omits it, and `README.md` adds *derived*. Which applies? | Treat synthetic and derived as separate markers (ADR 0005). This needs a Data Policy amendment. |
| 2 | How is a value derived from mixed inputs classified? | Undecided. Until then, report the classification of every input. |
| 3 | Can a site have several disjoint parcels? | Support one polygon with holes first and reject multipart input explicitly. Needs product confirmation. |
| 4 | Which countries and CRSs come first? | Needs a product decision; it determines the grid files and reference points. |
| 5 | Which property names may an observation use? | A small closed list driven by the first indicator, not an open vocabulary. |
| 6 | When is evidence stale? | Define it per method, not globally. |

Main risks:

- **Swapped axes:** some swapped coordinates remain inside the CRS's area of use, so software checks cannot catch every case. The user must confirm the location.
- **Coordinate accuracy:** EPSG:4326 refers to a datum ensemble with a stated accuracy of 2 m. It cannot support survey-grade boundary claims.
- **Over-modelling:** the evidence record has many fields. Build only those in the Data Policy.
- **Library drift:** PROJ and EPSG updates can change results. Record versions and keep them locked.

## Suggested sequence

1. **Evidence and observations:** identifiers, evidence, classified values, units, uncertainty, assumptions, and quality flags. Standard library only. Needs ADRs 0003 and 0005.
2. **Site boundary and CRS:** boundary revisions, the verification port, and a pyproj/Shapely adapter. Needs ADR 0004 and answers to questions 3 and 4.
