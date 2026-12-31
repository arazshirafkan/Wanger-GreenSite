# Decision Summary

**Only the product owner can accept an ADR.** "Recommended" is the implementer's opinion, not a decision.

| ADR | Status | Recommended | Alternatives considered | Technical implications | Operational implications | Vendor implications | Reversible | Owner approval required |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [0001](0001-modular-monolith-and-domain-first.md) Modular monolith | Accepted | Keep | See ADR | Import rules enforced by a test | One process | None | Yes | Already given |
| [0002](0002-integration-first-vendor-neutral-strategy.md) Integration first | Accepted (direction) | Keep | See ADR | Engines sit behind one contract | None yet | No engine selected | Yes | Already given |
| [0003](0003-standard-library-domain-types.md) Standard-library domain types | Proposed | Accept | Pydantic or attrs in the domain | Mapping code at the edges | None | None | Yes, with effort | Yes |
| [0004](0004-geometry-and-crs-libraries.md) pyproj and Shapely | Proposed | Accept, after a license review of GEOS (LGPL) for bundling | Standard library; pyproj only; GeoPandas | Trusted geometry | About 100 MB installed | Open source, replaceable behind a port | Yes | Yes |
| [0005](0005-classified-values-units-and-uncertainty.md) Classified values and uncertainty | Proposed | Accept | Synthetic as a classification (until rc1); Pint | Every value carries a label | Users must state sources | None | Hard: it shapes stored data | Yes |
| [0006](0006-in-house-solar-geometry.md) In-house solar geometry | Proposed | Accept for geometry only, after expert review | pvlib | Small, but Wanger owns its accuracy | Validation must be repeated after changes | Avoids pandas and SciPy | Yes | Yes |
| [0007](0007-persistence-and-local-api.md) JSON documents and local API | Proposed | Accept for local use only | Not recorded in the ADR | Easy to extend, weak for SQL queries | Data migrations; no network use | SQLite or PostgreSQL | Yes, through export | Yes |
| [0008](0008-versioned-updates-and-result-lifecycle.md) Versioned updates and result lifecycle | Proposed | Accept | Last write wins; reject all old versions; stored status | Conflicts are explicit | History grows until deletion | None | Yes | Yes |
| [0010](0010-external-engine-contract.md) External engine contract, pvlib optional | Proposed | Accept | Replace the in-house method; EnergyPlus first; plugins | Engines cannot replace results | Optional extra of about 280 MB | Open source, removable | Yes | Yes |
| [0009](0009-local-web-interface.md) Local web interface | Proposed | Accept for local use only | React or another framework; server-rendered pages; desktop program | No build step, no new dependency | Runs with `greensite serve` | None | Yes, it only uses the API | Yes |
