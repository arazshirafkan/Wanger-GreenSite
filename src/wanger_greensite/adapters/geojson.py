"""GeoJSON (RFC 7946) import and export of boundary geometry."""

from typing import Any

from wanger_greensite.domain.entities import SiteBoundary
from wanger_greensite.domain.errors import CrsError, GeometryError
from wanger_greensite.domain.geometry import (
    MAX_VERTICES,
    BoundaryGeometry,
    CoordinateReference,
    Position,
    Ring,
    TransformedBoundary,
)
from wanger_greensite.domain.quality import Classification


def parse_geojson(document: object) -> tuple[BoundaryGeometry, CoordinateReference | None]:
    """Read a Polygon or MultiPolygon, bare or in one Feature.

    Returns the CRS only if the document declares one in the legacy ``crs`` member.
    """
    if not isinstance(document, dict):
        raise GeometryError("GeoJSON must be an object.", code="invalid_geojson")
    crs = _declared_crs(document)
    kind = document.get("type")
    if kind == "FeatureCollection":
        features = document.get("features")
        if not isinstance(features, list) or len(features) != 1:
            raise GeometryError(
                "A FeatureCollection must hold exactly one feature.", code="unsupported_geometry"
            )
        if not isinstance(features[0], dict) or features[0].get("type") != "Feature":
            raise GeometryError("A FeatureCollection must hold a feature.", code="invalid_geojson")
        geometry, inner = parse_geojson(features[0])
        return geometry, _merge(crs, inner)
    if kind == "Feature":
        if document.get("geometry") is None:
            raise GeometryError("The feature has no geometry.", code="empty_geometry")
        if isinstance(document["geometry"], dict) and "geometry" in document["geometry"]:
            raise GeometryError("A feature cannot contain a feature.", code="invalid_geojson")
        geometry, inner = parse_geojson(document["geometry"])
        return geometry, _merge(crs, inner)
    coordinates = document.get("coordinates")
    if kind == "Polygon":
        polygons = [coordinates]
    elif kind == "MultiPolygon" and isinstance(coordinates, list):
        polygons = coordinates
    else:
        raise GeometryError(
            "Only Polygon and MultiPolygon boundaries are supported.", code="unsupported_geometry"
        )
    budget = [MAX_VERTICES]
    return BoundaryGeometry(tuple(_rings(p, budget) for p in polygons)), crs


def _merge(
    outer: CoordinateReference | None, inner: CoordinateReference | None
) -> CoordinateReference | None:
    if outer and inner and outer != inner:
        raise CrsError("The GeoJSON document declares two different CRSs.", code="crs_conflict")
    return outer or inner


def _declared_crs(document: dict[str, Any]) -> CoordinateReference | None:
    if document.get("crs") is None:
        return None
    try:
        name = document["crs"]["properties"]["name"]
    except (KeyError, TypeError) as error:
        raise CrsError("The GeoJSON crs member is not a named CRS.") from error
    if not isinstance(name, str):
        raise CrsError("The GeoJSON crs member is not a named CRS.")
    return CoordinateReference.parse(name)


def _rings(value: object, budget: list[int]) -> tuple[Ring, ...]:
    if not isinstance(value, list):
        raise GeometryError("Polygon coordinates must be a list of rings.", code="invalid_geojson")
    rings = []
    for ring in value:
        if not isinstance(ring, list):
            raise GeometryError("A ring must be a list of positions.", code="invalid_geojson")
        budget[0] -= len(ring)
        if budget[0] < 0:
            raise GeometryError(
                f"The boundary has more than {MAX_VERTICES} vertices.", code="geometry_too_large"
            )
        rings.append(tuple(_position(p) for p in ring))
    return tuple(rings)


def _position(value: object) -> Position:
    if (
        not isinstance(value, list)
        or len(value) < 2
        or any(isinstance(n, bool) or not isinstance(n, int | float) for n in value)
    ):
        raise GeometryError("A position must be a list of numbers.", code="invalid_geojson")
    if len(value) > 2:
        raise GeometryError(
            "Boundary heights are not supported.",
            code="unsupported_geometry",
            hint="Remove the third coordinate. Register elevation as an observation.",
        )
    try:
        return float(value[0]), float(value[1])
    except OverflowError as error:
        raise GeometryError("A boundary coordinate is not a finite number.") from error


def to_geojson(geometry: BoundaryGeometry, properties: dict[str, Any]) -> dict[str, Any]:
    """Write a Feature. The caller supplies WGS 84 longitude and latitude."""
    # RFC 7946: exterior rings counter-clockwise, holes clockwise.
    polygons = [
        [_oriented(ring, counter_clockwise=index == 0) for index, ring in enumerate(rings)]
        for rings in geometry.polygons
    ]
    body: dict[str, Any] = (
        {"type": "Polygon", "coordinates": polygons[0]}
        if len(polygons) == 1
        else {"type": "MultiPolygon", "coordinates": polygons}
    )
    return {"type": "Feature", "geometry": body, "properties": properties}


def _oriented(ring: Ring, *, counter_clockwise: bool) -> list[list[float]]:
    ox, oy = ring[0]
    area = sum(
        (a[0] - ox) * (b[1] - oy) - (b[0] - ox) * (a[1] - oy)
        for a, b in zip(ring, ring[1:], strict=False)
    )
    ordered = ring if (area > 0) is counter_clockwise else tuple(reversed(ring))
    return [[x, y] for x, y in ordered]


def boundary_feature(boundary: SiteBoundary, converted: TransformedBoundary) -> dict[str, Any]:
    """Write a boundary with its provenance and the conversion applied to it."""
    applied = converted.transformation
    return to_geojson(
        converted.geometry,
        {
            "boundary_id": boundary.id,
            "revision": boundary.revision,
            "source_crs": str(boundary.crs),
            "classification": boundary.classification.value,
            "synthetic": boundary.classification is Classification.SYNTHETIC,
            "evidence_ids": list(boundary.evidence_ids),
            "transformation": {
                "operation": applied.operation,
                "accuracy_m": applied.accuracy_m,
                "best_available": applied.best_available,
            },
        },
    )
