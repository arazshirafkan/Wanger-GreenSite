"""Geospatial processing with pyproj (PROJ) and Shapely (GEOS)."""

import math
from functools import lru_cache
from importlib.metadata import version
from typing import Any

import pyproj
import shapely
from pyproj import CRS, Geod, Transformer
from pyproj.database import get_database_metadata
from pyproj.exceptions import CRSError, ProjError
from pyproj.transformer import AreaOfInterest, TransformerGroup
from shapely import MultiPoint, MultiPolygon, Polygon

from wanger_greensite.analysis.contracts import Block, InsideSetback
from wanger_greensite.domain.errors import CrsError, GeometryError
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryMeasures,
    BoundaryVerification,
    CoordinateReference,
    GeographicPoint,
    PolygonRings,
    Position,
    PositionSensitivity,
    SoftwareVersion,
    Transformation,
    TransformedBoundary,
    VerificationStatus,
)
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import Quantity, Unit

WGS84 = CoordinateReference("OGC", "CRS84")

# Screening thresholds that only raise flags. They are product choices.
VERY_SMALL_AREA_M2 = 10.0
LARGE_AREA_M2 = 100e6
LOCATION_MISMATCH_M = 10_000.0
AMBIGUOUS_ELONGATION = 1.05
# A boundary this far outside the CRS area of use is treated as a wrong CRS.
AREA_OF_USE_MARGIN_DEG = 3.0


class PyprojGeospatialProcessor:
    def software(self) -> tuple[SoftwareVersion, ...]:
        return (
            SoftwareVersion("pyproj", version("pyproj")),
            SoftwareVersion("PROJ", pyproj.proj_version_str),
            SoftwareVersion("EPSG dataset", get_database_metadata("EPSG.VERSION") or "unknown"),
            SoftwareVersion("shapely", version("shapely")),
            SoftwareVersion("GEOS", shapely.geos_version_string),
        )

    def verify(
        self,
        geometry: BoundaryGeometry,
        crs: CoordinateReference | None,
        site_location: GeographicPoint | None = None,
    ) -> BoundaryVerification:
        _require_valid_shape(geometry)
        if crs is None:
            flag = QualityFlag(
                FlagCode.CRS_UNKNOWN,
                "The coordinate reference system is unknown, so the boundary cannot be located "
                "or measured.",
            )
            return BoundaryVerification(
                VerificationStatus.CRS_UNKNOWN, None, None, (flag,), self.software()
            )
        source = _load_crs(crs)
        _check_coordinate_ranges(geometry, source)
        geographic = _to_own_geographic(geometry, source)
        flags = _area_of_use_flags(geographic, source)
        measures = _measure(geographic, source.get_geod() or Geod(ellps="WGS84"))
        flags += _extent_flags(measures) + _location_flags(measures, site_location)
        return BoundaryVerification(
            VerificationStatus.VERIFIED, source.name, measures, tuple(flags), self.software()
        )

    def transform(
        self,
        geometry: BoundaryGeometry,
        source: CoordinateReference,
        target: CoordinateReference,
        accept_accuracy_m: float | None = None,
    ) -> TransformedBoundary:
        source_crs, target_crs = _load_crs(source), _load_crs(target)
        _check_coordinate_ranges(geometry, source_crs)
        transformer = _transformer(source_crs, target_crs)
        best = True
        try:
            converted = _apply(geometry, transformer)
            transformer = _used_operation(transformer)
        except CrsError:
            fallback = _less_accurate(geometry, source_crs, target_crs, accept_accuracy_m)
            if fallback is None:
                raise
            transformer, best = fallback, False
            converted = _apply(geometry, transformer)
        accuracy = transformer.accuracy
        return TransformedBoundary(
            converted,
            Transformation(
                str(source),
                str(target),
                transformer.description,
                float(accuracy) if accuracy is not None and accuracy >= 0 else None,
                best,
            ),
        )

    def inside_setback(
        self,
        geometry: BoundaryGeometry,
        crs: CoordinateReference,
        setback_m: float,
        block: Block | None = None,
    ) -> InsideSetback:
        source = _load_crs(crs)
        geographic = _to_own_geographic(geometry, source)
        geod = source.get_geod() or Geod(ellps="WGS84")
        xs, ys = _split(geographic.positions)
        middle = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        local, _ = _local_projection(geographic, geod, *middle)
        # The union matters where parts touch each other in one corner.
        site = shapely.union_all([Polygon(r[0], r[1:]) for r in local.polygons])
        left = site.buffer(-setback_m, quad_segs=ARC_SEGMENTS)
        return InsideSetback(
            float(left.area), None if block is None else _block_positions(left, block)
        )


# Chords per quarter circle at an inner corner of the boundary.
ARC_SEGMENTS = 64
# The block may touch the setback line. It is made this much smaller on every side.
CONTACT_M = 0.001


def _block_positions(free: Any, block: Block) -> float:
    """Return the area of all centres for which the turned rectangle stays inside ``free``.

    A centre is lost if the rectangle around it would cross an edge. The lost centres of one
    edge are the convex hull of the rectangle placed at both ends of that edge.
    """
    along, across = block.length / 2 - CONTACT_M, block.width / 2 - CONTACT_M
    # Unit vectors of the facade normal and of the facade itself, as east and north.
    turn = math.radians(block.azimuth)
    nx, ny = math.sin(turn), math.cos(turn)
    corners = [
        (s * along * ny + t * across * nx, -s * along * nx + t * across * ny)
        for s, t in ((1, 1), (1, -1), (-1, -1), (-1, 1))
    ]
    lost = []
    for part in shapely.get_parts(free):
        for ring in (part.exterior, *part.interiors):
            points = list(ring.coords)
            for a, b in zip(points, points[1:], strict=False):
                placed = [(x + dx, y + dy) for x, y in (a, b) for dx, dy in corners]
                lost.append(MultiPoint(placed).convex_hull)
    return float(free.difference(shapely.union_all(lost)).area) if lost else 0.0


def _load_crs(reference: CoordinateReference) -> CRS:
    try:
        crs = CRS.from_authority(reference.authority, reference.code)
    except CRSError as error:
        raise CrsError(f"The CRS {reference} is not known to the PROJ database.") from error
    if crs.is_compound or len(crs.axis_info) != 2 or not (crs.is_projected or crs.is_geographic):
        raise CrsError(
            f"{reference} is not a two-dimensional geographic or projected CRS.",
            hint="Use the horizontal CRS of the boundary.",
        )
    if any(axis.direction == "west" for axis in crs.axis_info):
        raise CrsError(
            f"{reference} has a west axis, which is not supported.",
            hint="Use a CRS with easting and northing for the same area.",
        )
    base = crs.geodetic_crs
    if (
        base is None
        or base.prime_meridian is None
        or base.prime_meridian.longitude != 0
        or any(axis.unit_name != "degree" for axis in base.axis_info)
    ):
        raise CrsError(f"{reference} does not use degrees from the Greenwich meridian.")
    return crs


def _check_coordinate_ranges(geometry: BoundaryGeometry, crs: CRS) -> None:
    fits_degrees = all(abs(x) <= 180 and abs(y) <= 90 for x, y in geometry.positions)
    if crs.is_geographic and not fits_degrees:
        swapped = all(abs(y) <= 180 and abs(x) <= 90 for x, y in geometry.positions)
        raise CrsError(
            f"The coordinates are outside the range of {crs.name}.",
            code="coordinate_range",
            hint="The coordinate order looks swapped. Use longitude, then latitude."
            if swapped
            else "The coordinates look projected. Declare the projected CRS they use.",
        )
    if crs.is_projected and fits_degrees:
        raise CrsError(
            f"The coordinates look like degrees, but {crs.name} is a projected CRS.",
            code="crs_mismatch",
            hint="Declare a geographic CRS such as EPSG:4326 if these are longitude and latitude.",
        )


@lru_cache(maxsize=64)
def _transformer(source: CRS, target: CRS) -> Transformer:
    # only_best rejects a silent fallback to a less accurate datum operation.
    return Transformer.from_crs(source, target, always_xy=True, only_best=True)


def _used_operation(transformer: Transformer) -> Transformer:
    try:
        return transformer.get_last_used_operation()
    except ProjError:
        # PROJ chose nothing because there was only one possible operation.
        return transformer


def _less_accurate(
    geometry: BoundaryGeometry, source: CRS, target: CRS, accept_accuracy_m: float | None
) -> Transformer | None:
    """Find the most accurate installed operation within the accuracy the caller accepts."""
    if accept_accuracy_m is None:
        return None
    positions = _to_own_geographic(geometry, source).positions
    xs, ys = _split(positions)
    group = TransformerGroup(
        source,
        target,
        always_xy=True,
        area_of_interest=AreaOfInterest(min(xs), min(ys), max(xs), max(ys)),
    )
    usable = [t for t in group.transformers if 0 <= (t.accuracy or -1) <= accept_accuracy_m]
    return min(usable, key=lambda t: t.accuracy, default=None)


def _split(positions: tuple[Position, ...]) -> tuple[list[float], list[float]]:
    return [x for x, _ in positions], [y for _, y in positions]


def _apply(geometry: BoundaryGeometry, transformer: Transformer) -> BoundaryGeometry:
    def ring(positions: tuple[Position, ...]) -> tuple[Position, ...]:
        # errcheck is needed as well: without it PROJ failures return infinity.
        xs, ys = transformer.transform(*_split(positions), errcheck=True)
        return tuple((float(x), float(y)) for x, y in zip(xs, ys, strict=True))

    try:
        return BoundaryGeometry(tuple(tuple(map(ring, rings)) for rings in geometry.polygons))
    except (ProjError, GeometryError) as error:
        raise CrsError(
            "The coordinates could not be transformed at the best available accuracy.",
            code="transformation_failed",
            hint="Some datums need grid files that are not installed. An export can state the "
            "accuracy it accepts instead.",
        ) from error


def _to_own_geographic(geometry: BoundaryGeometry, crs: CRS) -> BoundaryGeometry:
    """Convert to the CRS's own latitude and longitude, which needs no datum shift."""
    if crs.is_geographic:
        return geometry
    assert crs.geodetic_crs is not None  # checked in _load_crs
    return _apply(geometry, _transformer(crs, crs.geodetic_crs))


def _as_shape(geometry: BoundaryGeometry) -> MultiPolygon:
    return MultiPolygon([Polygon(rings[0], rings[1:]) for rings in geometry.polygons])


def _require_valid_shape(geometry: BoundaryGeometry) -> None:
    # Validity does not depend on the origin; shifting it preserves precision.
    ox, oy = geometry.positions[0]
    shifted = BoundaryGeometry(
        tuple(
            tuple(tuple((x - ox, y - oy) for x, y in ring) for ring in rings)
            for rings in geometry.polygons
        )
    )
    shape = _as_shape(shifted)
    if not shape.is_valid:
        reason = shapely.is_valid_reason(shape).split("[")[0].strip()
        raise GeometryError(
            f"The boundary is not a valid polygon: {reason}.",
            hint="Correct the source geometry. GreenSite does not repair boundaries.",
        )
    if shape.area == 0:
        raise GeometryError("The boundary encloses no area.")


def _area_of_use_flags(geographic: BoundaryGeometry, crs: CRS) -> list[QualityFlag]:
    area = crs.area_of_use
    if area is None or area.west > area.east:
        return []
    excess = max(
        max(area.west - x, x - area.east, area.south - y, y - area.north)
        for x, y in geographic.positions
    )
    if excess > AREA_OF_USE_MARGIN_DEG:
        raise CrsError(
            f"The boundary is far outside the area where {crs.name} is used ({area.name}).",
            code="crs_mismatch",
            hint="Check the CRS and the coordinate order (easting, then northing).",
        )
    if excess > 0:
        return [
            QualityFlag(
                FlagCode.OUTSIDE_CRS_AREA_OF_USE,
                f"Part of the boundary is outside the area of use of {crs.name}.",
            )
        ]
    return []


def _measure(geographic: BoundaryGeometry, geod: Geod) -> BoundaryMeasures:
    xs = [x for x, _ in geographic.positions]
    ys = [y for _, y in geographic.positions]
    west, east, south, north = min(xs), max(xs), min(ys), max(ys)
    if east - west > 180:
        raise GeometryError(
            "The boundary appears to cross the 180 degree meridian or surround a pole, which "
            "is not supported."
        )
    area = perimeter = 0.0
    for rings in geographic.polygons:
        for index, ring in enumerate(rings):
            ring_area, ring_length = geod.polygon_area_perimeter(*_split(ring))
            area += abs(ring_area) if index == 0 else -abs(ring_area)
            perimeter += ring_length

    local, to_geographic = _local_projection(
        geographic, geod, (west + east) / 2, (south + north) / 2
    )
    shape = _as_shape(local)
    lon, lat = to_geographic.transform(shape.centroid.x, shape.centroid.y, errcheck=True)
    bearing, elongation = _long_axis(shape)
    return BoundaryMeasures(
        area=Quantity(area, Unit.SQUARE_METRE),
        perimeter=Quantity(perimeter, Unit.METRE),
        centroid=GeographicPoint(latitude=lat, longitude=lon),
        west=west,
        south=south,
        east=east,
        north=north,
        long_axis_bearing=bearing,
        elongation=elongation,
        facing_lengths=_facing_lengths(local.polygons),
        sensitivity=_sensitivity(local),
    )


def _sensitivity(local: BoundaryGeometry) -> PositionSensitivity:
    """Combine the derivatives of area and perimeter for every vertex coordinate."""
    area = perimeter = 0.0
    shortest = math.inf
    for ring in (ring for rings in local.polygons for ring in rings):
        # A repeated position is one physical point.
        points = [p for p, following in zip(ring, ring[1:], strict=False) if p != following]
        for index, (x, y) in enumerate(points):
            before, after = points[index - 1], points[(index + 1) % len(points)]
            area += math.dist(before, after) ** 2 / 4
            back, ahead = math.dist(before, (x, y)), math.dist(after, (x, y))
            perimeter += (
                math.hypot(
                    (x - before[0]) / back + (x - after[0]) / ahead,
                    (y - before[1]) / back + (y - after[1]) / ahead,
                )
                ** 2
            )
            shortest = min(shortest, ahead)
    return PositionSensitivity(
        Quantity(math.sqrt(area), Unit.METRE),
        math.sqrt(perimeter),
        Quantity(shortest, Unit.METRE),
    )


def _local_projection(
    geographic: BoundaryGeometry, geod: Geod, lon: float, lat: float
) -> tuple[BoundaryGeometry, Transformer]:
    """Project around the site centre, so that bearings are relative to true north there."""
    projection = CRS.from_dict(
        {"proj": "laea", "lon_0": lon, "lat_0": lat, "a": geod.a, "b": geod.b, "units": "m"}
    )
    degrees = CRS.from_dict({"proj": "longlat", "a": geod.a, "b": geod.b})
    forward = Transformer.from_crs(degrees, projection, always_xy=True)
    backward = Transformer.from_crs(projection, degrees, always_xy=True)
    return _apply(geographic, forward), backward


def _bearing(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dx, dy)) % 360


def _long_axis(shape: MultiPolygon) -> tuple[float, float]:
    rectangle = list(shape.minimum_rotated_rectangle.exterior.coords)
    sides = [
        (math.dist(a, b), _bearing(b[0] - a[0], b[1] - a[1]) % 180)
        for a, b in zip(rectangle[:2], rectangle[1:3], strict=True)
    ]
    (short, _), (long, bearing) = sorted(sides)
    return bearing, long / short


def _facing_lengths(polygons: tuple[PolygonRings, ...]) -> tuple[float, float, float, float]:
    totals = [0.0, 0.0, 0.0, 0.0]
    for exterior, *_ in polygons:
        ox, oy = exterior[0]
        ring = [(x - ox, y - oy) for x, y in exterior]
        edges = list(zip(ring, ring[1:], strict=False))
        doubled_area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
        # The interior is left of a counter-clockwise edge, so its outside is right.
        turn = 90 if doubled_area > 0 else -90
        for a, b in edges:
            length = math.dist(a, b)
            if length > 0:
                normal = (_bearing(b[0] - a[0], b[1] - a[1]) + turn) % 360
                totals[int(((normal + 45) % 360) // 90)] += length
    return totals[0], totals[1], totals[2], totals[3]


def _extent_flags(measures: BoundaryMeasures) -> list[QualityFlag]:
    flags = []
    area = measures.area.magnitude
    if area < VERY_SMALL_AREA_M2:
        flags.append(
            QualityFlag(
                FlagCode.VERY_SMALL_EXTENT,
                f"The site is smaller than {VERY_SMALL_AREA_M2:g} m2. Check the coordinates.",
            )
        )
    if area > LARGE_AREA_M2:
        flags.append(
            QualityFlag(
                FlagCode.LARGE_EXTENT,
                "The site is larger than 100 km2. Straight edges differ between projections at "
                "this size, and one location cannot represent the whole site.",
            )
        )
    if measures.elongation < AMBIGUOUS_ELONGATION:
        flags.append(
            QualityFlag(
                FlagCode.AMBIGUOUS_ORIENTATION,
                "The boundary has no clearly longer side, so its axis bearing is not meaningful.",
            )
        )
    return flags


def _location_flags(
    measures: BoundaryMeasures, location: GeographicPoint | None
) -> list[QualityFlag]:
    if location is None:
        return []
    geod = Geod(ellps="WGS84")
    centre = measures.centroid

    def distance(longitude: float, latitude: float) -> float:
        return float(geod.inv(longitude, latitude, location.longitude, location.latitude)[2])

    actual = distance(centre.longitude, centre.latitude)
    if actual <= LOCATION_MISMATCH_M:
        return []
    flags = [
        QualityFlag(
            FlagCode.LOCATION_MISMATCH,
            f"The boundary is about {actual / 1000:.0f} km from the stated site location.",
        )
    ]
    if abs(centre.longitude) <= 90:
        if distance(centre.latitude, centre.longitude) <= LOCATION_MISMATCH_M:
            flags.append(
                QualityFlag(
                    FlagCode.POSSIBLE_AXIS_SWAP,
                    "Swapping latitude and longitude would match the stated location.",
                )
            )
    return flags
