"""Geometry against closed-form ellipsoid formulas that do not use PROJ."""

import math

import pytest

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geospatial import WGS84, PyprojGeospatialProcessor
from wanger_greensite.domain.geometry import BoundaryGeometry

GEO = PyprojGeospatialProcessor()

# WGS 84 defining parameters.
A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)
E = math.sqrt(E2)


def cell_area(south: float, north: float, width: float) -> float:
    """Exact ellipsoidal area between two parallels and two meridians."""

    def q(latitude: float) -> float:
        s = math.sin(math.radians(latitude))
        return s / (1 - E2 * s * s) + math.atanh(E * s) / E

    return A * A * (1 - E2) / 2 * math.radians(width) * (q(north) - q(south))


def arc_lengths(latitude: float, angle: float) -> tuple[float, float]:
    """East-west and north-south length of a small angle."""
    w = math.sqrt(1 - E2 * math.sin(math.radians(latitude)) ** 2)
    east = A / w * math.cos(math.radians(latitude)) * math.radians(angle)
    return east, A * (1 - E2) / w**3 * math.radians(angle)


@pytest.mark.parametrize("latitude", [0.0, 35.0, 51.45, -33.9, 70.0])
def test_area_and_perimeter(latitude: float) -> None:
    size = 0.001
    measures = GEO.verify(rectangle(9.0, latitude, size, size), WGS84).measures
    assert measures is not None
    assert measures.area.magnitude == pytest.approx(
        cell_area(latitude, latitude + size, size), rel=1e-5
    )
    south, height = arc_lengths(latitude, size)
    north, _ = arc_lengths(latitude + size, size)
    assert measures.perimeter.magnitude == pytest.approx(south + north + 2 * height, rel=1e-6)
    assert measures.centroid.latitude == pytest.approx(latitude + size / 2, abs=1e-7)
    assert measures.centroid.longitude == pytest.approx(9.0 + size / 2, abs=1e-9)


def test_grid_scale_is_removed_on_the_utm_central_meridian() -> None:
    """UTM scales lengths by 0.9996 there, so true area is grid area / 0.9996**2."""
    measures = GEO.verify(rectangle(499950, 5700000, 100, 100), UTM32).measures
    assert measures is not None
    assert measures.area.magnitude == pytest.approx(10_000 / 0.9996**2, rel=1e-7)


@pytest.mark.parametrize("bearing", [0.0, 30.0, 90.0, 135.0, 179.0])
def test_orientation_of_a_constructed_rectangle(bearing: float) -> None:
    """Build a 100 m by 40 m rectangle at a known true bearing, using small arcs."""
    latitude, longitude = 51.45, 9.0
    east_per_degree, north_per_degree = (v / 1e-6 for v in arc_lengths(latitude, 1e-6))
    b = math.radians(bearing)
    long_side = (100 * math.sin(b), 100 * math.cos(b))
    short_side = (40 * math.cos(b), -40 * math.sin(b))
    corners = [
        (0.0, 0.0),
        long_side,
        (long_side[0] + short_side[0], long_side[1] + short_side[1]),
        short_side,
        (0.0, 0.0),
    ]
    ring = tuple(
        (longitude + x / east_per_degree, latitude + y / north_per_degree) for x, y in corners
    )
    measures = GEO.verify(BoundaryGeometry(((ring,),)), WGS84).measures
    assert measures is not None
    difference = (measures.long_axis_bearing - bearing + 90) % 180 - 90
    assert difference == pytest.approx(0, abs=0.01)
    assert measures.elongation == pytest.approx(2.5, rel=1e-4)
    assert sum(measures.facing_lengths) == pytest.approx(280, rel=1e-4)
    if bearing == 30.0:
        # Long sides face 120 and 300 degrees; short sides face 30 and 210.
        assert measures.facing_lengths == pytest.approx((40, 100, 40, 100), rel=1e-3)


@pytest.mark.parametrize("reverse", [False, True])
def test_facing_does_not_depend_on_ring_direction(reverse: bool) -> None:
    ring = ((9.0, 51.0), (9.002, 51.0), (9.001, 51.0003), (9.0, 51.0))
    measures = GEO.verify(BoundaryGeometry(((ring[::-1] if reverse else ring,),)), WGS84).measures
    assert measures is not None
    north, east, south, west = measures.facing_lengths
    # The base faces south. Both sloping sides are nearer north than east or west.
    assert south == pytest.approx(arc_lengths(51.0, 0.002)[0], rel=1e-5)
    assert north == pytest.approx(measures.perimeter.magnitude - south, rel=1e-5)
