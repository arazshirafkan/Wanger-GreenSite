"""Boundary geometry and coordinate reference value objects.

Positions are always stored as (x, y): longitude/latitude or easting/northing.
This is the GeoJSON order, whatever axis order the CRS authority defines.
"""

import math
import re
from dataclasses import dataclass
from enum import StrEnum

from wanger_greensite.domain.errors import CrsError, GeometryError
from wanger_greensite.domain.quality import QualityFlag
from wanger_greensite.domain.quantities import Quantity

type Position = tuple[float, float]
type Ring = tuple[Position, ...]
type PolygonRings = tuple[Ring, ...]

MAX_VERTICES = 10_000

_CRS_PATTERN = re.compile(r"^(?:urn:ogc:def:crs:)?([A-Za-z]+):(?:[0-9.]*:)?([A-Za-z0-9]+)$")


@dataclass(frozen=True, slots=True)
class CoordinateReference:
    """An authority and code, such as EPSG:25832 or OGC:CRS84."""

    authority: str
    code: str

    @classmethod
    def parse(cls, text: str) -> "CoordinateReference":
        match = _CRS_PATTERN.match(text.strip())
        if match is None:
            raise CrsError(
                "The CRS identifier is not in a supported form.",
                hint="Use an authority and code, for example EPSG:4326 or EPSG:25832.",
            )
        return cls(match[1].upper(), match[2].upper())

    def __str__(self) -> str:
        return f"{self.authority}:{self.code}"


@dataclass(frozen=True, slots=True)
class BoundaryGeometry:
    """One or more polygons. In each polygon the first ring is the exterior."""

    polygons: tuple[PolygonRings, ...]

    def __post_init__(self) -> None:
        if not self.polygons or any(not rings for rings in self.polygons):
            raise GeometryError("The boundary is empty.", code="empty_geometry")
        if self.vertex_count > MAX_VERTICES:
            raise GeometryError(
                f"The boundary has more than {MAX_VERTICES} vertices.",
                code="geometry_too_large",
                hint="Simplify the boundary before importing it.",
            )
        for rings in self.polygons:
            for ring in rings:
                _check_ring(ring)

    @property
    def vertex_count(self) -> int:
        return sum(len(ring) for rings in self.polygons for ring in rings)

    @property
    def positions(self) -> tuple[Position, ...]:
        return tuple(p for rings in self.polygons for ring in rings for p in ring)


def _check_ring(ring: Ring) -> None:
    if any(not (math.isfinite(x) and math.isfinite(y)) for x, y in ring):
        raise GeometryError("A boundary coordinate is not a finite number.")
    if len(ring) < 4:
        raise GeometryError(
            "A boundary ring needs at least four positions, including the closing one."
        )
    if ring[0] != ring[-1]:
        raise GeometryError(
            "A boundary ring is not closed.", hint="Repeat the first position at the end."
        )
    if len(set(ring)) < 3:
        raise GeometryError("A boundary ring needs at least three distinct positions.")


@dataclass(frozen=True, slots=True)
class GeographicPoint:
    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.latitude) and -90 <= self.latitude <= 90):
            raise GeometryError("Latitude must be between -90 and 90 degrees.")
        if not (math.isfinite(self.longitude) and -180 <= self.longitude <= 180):
            raise GeometryError("Longitude must be between -180 and 180 degrees.")


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    CRS_UNKNOWN = "crs_unknown"


@dataclass(frozen=True, slots=True)
class SoftwareVersion:
    name: str
    version: str


@dataclass(frozen=True, slots=True)
class PositionSensitivity:
    """How independent errors of the vertex coordinates change the measures.

    Multiply a factor by the standard uncertainty of each coordinate, in metres.
    """

    area_factor: Quantity
    perimeter_factor: float
    shortest_edge: Quantity


@dataclass(frozen=True, slots=True)
class BoundaryMeasures:
    """Geodesic measures on the ellipsoid of the boundary's own datum."""

    area: Quantity
    perimeter: Quantity
    centroid: GeographicPoint
    west: float
    south: float
    east: float
    north: float
    # Bearing of the long axis of the minimum rotated rectangle, 0 <= b < 180.
    long_axis_bearing: float
    # Long side divided by short side of that rectangle.
    elongation: float
    # Exterior boundary length whose outward normal faces N, E, S, W.
    facing_lengths: tuple[float, float, float, float]
    # None in records of earlier versions.
    sensitivity: PositionSensitivity | None = None


@dataclass(frozen=True, slots=True)
class BoundaryVerification:
    status: VerificationStatus
    crs_name: str | None
    measures: BoundaryMeasures | None
    flags: tuple[QualityFlag, ...]
    software: tuple[SoftwareVersion, ...]


@dataclass(frozen=True, slots=True)
class Transformation:
    """Describes how coordinates were converted, so that an export can be traced."""

    source: str
    target: str
    operation: str
    # None when the EPSG dataset states no accuracy.
    accuracy_m: float | None
    best_available: bool


@dataclass(frozen=True, slots=True)
class TransformedBoundary:
    geometry: BoundaryGeometry
    transformation: Transformation
