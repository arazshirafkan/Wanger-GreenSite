# ADR Review

ADRs 0003 to 0007 are **proposed**. V1 had marked them as accepted; this branch corrects that. The recommendations below come from the author of the ADRs, so an outside opinion is advisable.

| ADR | Recommendation |
| --- | --- |
| 0003 Standard-library domain types | Accept |
| 0004 pyproj and Shapely | Revise, then accept |
| 0005 Classification, units, uncertainty | Revise |
| 0006 In-house solar geometry | Accept with limits |
| 0007 JSON documents and a local API | Accept for local use only |

## 0003: Standard-library types in the domain

- **Alternatives:** Pydantic throughout; attrs.
- **Evidence:** an automated test keeps outside libraries out of the domain. Strict type checks pass.
- **Reversibility:** medium. It touches every entity.
- **Consequences:** checks must be written by hand. Defects H2 and H3 were such missing checks.
- **Conflict with ADR 0002:** none.

## 0004: pyproj and Shapely behind a port

- **Alternatives:** standard library only; pyproj only; GeoPandas or GDAL.
- **Evidence:** agreement with geographiclib, and rejection of invalid polygons.
- **Reversibility:** high. Both sit behind one interface.
- **Consequences:** a large installation. GEOS is LGPL-2.1.
- **Conflict with ADR 0002:** none. It integrates mature tools.
- **To revise:** say how to handle systems that need grid files, including US State Plane, and report the accuracy of transformations.

## 0005: Classified values, units, and uncertainty

- **Alternatives:** a separate synthetic marker, which was dropped.
- **Evidence:** tests of the classification rules.
- **Reversibility:** low. Stored records depend on it.
- **Consequences:** a synthetic value cannot say which real kind it stands in for.
- **Conflict with ADR 0002:** partial. That ADR expects results to keep uncertainty, and here it is always "not stated".
- **To revise:** give the site location a classification, decide what evidence "measured" needs, and plan uncertainty for scenario parameters.

## 0006: In-house solar geometry

- **Alternatives:** pvlib, which is more accurate but adds pandas and SciPy.
- **Evidence:** agreement with pvlib and astropy.
- **Reversibility:** high.
- **Consequences:** Wanger maintains the equations and their accuracy claims.
- **Conflict with ADR 0002:** mild. A mature tool exists, and the reason for not using it is size.
- **Limits:** no use for sunrise and sunset beyond latitude 66°, and no extension to radiation. If pvlib is ever added, remove this code.

## 0007: Document persistence and a local API

- **Alternatives:** the ADR records none. **This is a gap.** Fully relational tables and event storage should be compared.
- **Evidence:** tests on SQLite and PostgreSQL, and simultaneous writes.
- **Reversibility:** medium, and low once real data exists.
- **Consequences:** weak search inside records, and data migrations for changed shapes.
- **Conflict with ADR 0002:** none.
- **Limits:** decide again before several users share data.
