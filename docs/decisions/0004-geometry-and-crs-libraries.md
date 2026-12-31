# ADR 0004: pyproj and Shapely Behind a Verification Port

- **Status:** Accepted for V1 under the owner's delegated implementation authority (V1 build instruction, 2026-12-31). Open to owner review.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (delegated for V1).

## Context

Site boundaries need CRS checks, geodesic area, and polygon validity. `docs/ARCHITECTURE.md` allows Shapely and pyproj once this functionality is introduced and tested. Measurements and a capability comparison are in [Proposal 0001, section 5](../proposals/0001-site-evidence-domain-model.md#5-coordinate-reference-strategy).

## Options

1. **Standard library only.** Can store a boundary but cannot check a CRS code or transform coordinates. A simple area formula accepted a self-intersecting ring without error.
2. **pyproj only, with a hand-written validity check.** Avoids Shapely and NumPy (about 67 MB installed), but requires maintaining robust geometry code.
3. **pyproj and Shapely behind a port.** Uses established engines; about 100 MB installed in total.
4. **GeoPandas or GDAL.** Adds file-format and table features that Phase 1 does not need.

## Proposed decision

Option 3, added only with the boundary slice. The domain stores plain coordinates and a CRS reference, and never imports either library. An adapter performs verification and records library and EPSG database versions. PROJ network access stays off, and an unavailable best transformation is an error.

## Consequences

- Domain tests run without geospatial libraries.
- Boundaries on datums whose best transformation needs an uninstalled grid (for example EPSG:27700) can be analysed but not exported as WGS 84 GeoJSON.
- The runtime installation grows by about 100 MB, mostly NumPy and PROJ data.
- GEOS is LGPL-2.1 and certifi is MPL-2.0; review their terms before distributing a bundled application.

## Revisit when

Installation size becomes a measured problem, or a required CRS operation is not supported.
