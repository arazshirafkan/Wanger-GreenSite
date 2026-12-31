"""Port for geometry and coordinate reference operations."""

from typing import Protocol

from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
    GeographicPoint,
    SoftwareVersion,
    TransformedBoundary,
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
        accept_accuracy_m: float | None = None,
    ) -> TransformedBoundary:
        """Convert with the best operation, or raise a CrsError.

        If the best one is not installed, another is used only when its stated
        accuracy is within ``accept_accuracy_m``.
        """
        ...

    def software(self) -> tuple[SoftwareVersion, ...]: ...
