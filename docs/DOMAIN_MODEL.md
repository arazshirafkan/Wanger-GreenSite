# Domain Model

**Status:** implemented in `src/wanger_greensite/domain/`.

## Entities

| Entity | Belongs to | Changes | Key rules |
| --- | --- | --- | --- |
| `Project` | none | Editable, with versions | Name required; country is ISO 3166-1; no country-specific rules |
| `Site` | Project | Editable, with versions | Time zone is an IANA name; the stated location has its own classification and evidence |
| `SiteBoundary` | Site | New revision each time | Stored as supplied, with CRS, classification, evidence, and verification |
| `Evidence` | Project | Immutable; may supersede another | Times need an offset; unknown fields stay unknown; synthetic marker is mandatory |
| `Observation` | Site | Immutable | Cannot be assumed; measured or observed needs evidence, method, and time |
| `Assumption` | Site | Only its review changes | Reason and origin required; acceptance does not make it a fact |
| `ClimateSeries` | Site | Immutable | Evidence and measurement location required; height, aggregation, uncertainty, and transformations are optional; gaps are explicit |
| `Scenario` | Site | Immutable | Every parameter is an assumption with a reason and an optional uncertainty |
| `AnalysisRun` | Site, optional scenario | Immutable once completed | Holds one execution per method, with inputs, fingerprint, and results or blockers |
| `RecordChange` | Project, site, or assumption | Immutable | Version, changed fields, and previous values |
| `DecisionRecord` | Project | Immutable | Decision, rationale, role, and references |

"Immutable" means that the application offers no way to change the record. Deleting a project removes all of its records.

## Main value objects

- **`Quantity`:** finite number with a unit from a closed list. Conversion returns a copy.
- **`Unknown`:** a reason and explanation. It never becomes zero.
- **`Uncertainty`:** not stated, standard, expanded, or an interval. Results can also have *not propagated*, with the reason, or *method error bound*.
- **`Classification`, `QualityFlag`, `Confidence`:** see ADR 0005. Confidence is a judgement, not a probability.
- **`CoordinateReference`:** an authority and code, such as `EPSG:25832`.
- **`BoundaryGeometry`:** polygons with holes, in x, y order (longitude, latitude or easting, northing).
- **`AnalysisResult`:** indicator, value, method and version, classification, input and evidence references, flags, uncertainty, and a hash of the inputs shared between scenarios.

## Boundary checks

1. **Structure:** closed rings, at least three distinct points, finite numbers, two dimensions, at most 10,000 vertices.
2. **Validity:** no self-intersection, overlap, or zero area. Invalid geometry is rejected, never repaired.
3. **CRS:** a two-dimensional geographic or projected CRS in the PROJ database, in degrees from Greenwich. A CRS with a west axis is refused, because its GeoJSON order would be ambiguous.
4. **Plausibility:** coordinate range, area of use, and distance from the stated site location.

If the CRS is missing, the boundary is stored as `crs_unknown` and measurements are blocked. GeoJSON without a stated CRS is **not** assumed to be WGS 84, although RFC 7946 defines that default.

## Data assessment

The site boundary and time zone are the required items; the rest are optional. The result counts items and is not a quality score.

## Not implemented

- Editing or deleting single evidence records, observations, or scenarios.
- Coordinate uncertainty of boundaries.
- Heights in boundaries, or boundaries across the 180° meridian.
