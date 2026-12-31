"""Port for geometry and coordinate reference operations."""

from typing import Protocol

from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
    GeographicPoint,
    SoftwareVersion,
)


class GeospatialProcessor(Protocol):
    def verify(
        self,
        geometry: BoundaryGeometry,
        crs: CoordinateReference | None,
        site_location: GeographicPoint | None = None,
    ) -> BoundaryVerification:
        """Check and measure a boundary, or raise a GeometryError or CrsError."""
        ...

    def transform(
        self,
        geometry: BoundaryGeometry,
        source: CoordinateReference,
        target: CoordinateReference,
    ) -> BoundaryGeometry: ...

    def software(self) -> tuple[SoftwareVersion, ...]: ...
