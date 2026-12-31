"""Rules that must hold for any input, checked with generated input."""

import math
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pyproj import Transformer

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.analysis.contracts import Block
from wanger_greensite.analysis.scenario_methods import facade_incidence, shaded_fraction
from wanger_greensite.analysis.solar import sun_position
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryMeasures,
    CoordinateReference,
)
from wanger_greensite.domain.quantities import Quantity, Unit

GEO = PyprojGeospatialProcessor()
WGS84 = CoordinateReference("EPSG", "4326")
FIRST, LAST = datetime(1901, 1, 2), datetime(2099, 12, 30)

east = st.floats(350_000, 650_000)
north = st.floats(4_500_000, 6_500_000)
side = st.floats(5, 2_000)
places = st.tuples(st.floats(-89, 89), st.floats(-180, 180))
instants = st.datetimes(FIRST, LAST, timezones=st.just(UTC))


def measures(geometry: BoundaryGeometry, crs: CoordinateReference = UTM32) -> BoundaryMeasures:
    found = GEO.verify(geometry, crs).measures
    assert found is not None
    return found


@given(east, north, side, side)
def test_area_does_not_depend_on_the_coordinate_system(
    x: float, y: float, width: float, height: float
) -> None:
    """The same corners in degrees and in Web Mercator, whose grid area is far too large.

    Edges are straight in each system, so the shapes differ by the bend of an edge.
    """
    projected = rectangle(x, y, width, height)
    expected = measures(projected).area.magnitude
    for code in ("4326", "3857"):
        change = Transformer.from_crs("EPSG:25832", f"EPSG:{code}", always_xy=True)
        ring = tuple(change.transform(*p) for p in projected.polygons[0][0])
        area = measures(BoundaryGeometry(((ring,),)), CoordinateReference("EPSG", code)).area
        assert area.magnitude == pytest.approx(expected, rel=1e-3, abs=0.01)


@given(east, north, side, side, st.floats(0.1, 0.9))
def test_two_parts_have_the_area_of_the_whole(
    x: float, y: float, width: float, height: float, cut: float
) -> None:
    whole = measures(rectangle(x, y, width, height)).area.magnitude
    left = measures(rectangle(x, y, width * cut, height)).area.magnitude
    right = measures(rectangle(x + width * cut, y, width * (1 - cut), height)).area.magnitude
    assert left + right == pytest.approx(whole, rel=1e-5, abs=1e-3)


@given(east, north, side, side)
def test_ring_direction_and_first_corner_change_nothing(
    x: float, y: float, width: float, height: float
) -> None:
    ring = rectangle(x, y, width, height).polygons[0][0]
    turned = (*ring[2:-1], *ring[:2], ring[2])
    first = measures(BoundaryGeometry(((ring,),)))
    for other in (turned, turned[::-1]):
        again = measures(BoundaryGeometry(((other,),)))
        assert again.area.magnitude == pytest.approx(first.area.magnitude, rel=1e-9)
        assert again.perimeter.magnitude == pytest.approx(first.perimeter.magnitude, rel=1e-9)


@given(st.floats(20, 200), st.floats(20, 200), st.floats(0.1, 60), st.floats(0.1, 20))
def test_a_larger_setback_never_leaves_more(
    width: float, height: float, setback: float, more: float
) -> None:
    site = rectangle(500_000, 5_700_000, width, height)
    block = Block(8, 5, 30)
    small = GEO.inside_setback(site, UTM32, setback, block)
    large = GEO.inside_setback(site, UTM32, setback + more, block)
    assert small.positions_m2 is not None and large.positions_m2 is not None
    assert 0 <= large.area_m2 <= small.area_m2
    assert 0 <= large.positions_m2 <= small.positions_m2 <= small.area_m2


@given(places, instants)
def test_sun_direction_is_always_possible(place: tuple[float, float], when: datetime) -> None:
    sun = sun_position(*place, when)
    assert -90 <= sun.altitude <= 90
    assert sun.azimuth is None or 0 <= sun.azimuth < 360


@given(places, instants, st.integers(-14 * 4, 14 * 4))
def test_sun_does_not_depend_on_the_clock_used(
    place: tuple[float, float], when: datetime, quarters: int
) -> None:
    local = when.astimezone(timezone(timedelta(minutes=15 * quarters)))
    assert sun_position(*place, local) == sun_position(*place, when)


@given(places, instants)
def test_the_sun_is_opposite_on_the_other_side_of_the_earth(
    place: tuple[float, float], when: datetime
) -> None:
    latitude, longitude = place
    opposite = longitude - 180 if longitude > 0 else longitude + 180
    here, there = sun_position(*place, when), sun_position(-latitude, opposite, when)
    assert here.altitude == pytest.approx(-there.altitude, abs=1e-6)


@given(st.floats(0.1, 89.9), st.floats(0, 359.9), st.floats(0, 359.9))
def test_incidence_and_shade_stay_within_their_limits(
    altitude: float, azimuth: float, facade: float
) -> None:
    incidence = facade_incidence(altitude, azimuth, facade)
    # None: the sun is behind the facade.
    if incidence is not None:
        assert 0 <= incidence < 90
        shares = [shaded_fraction(altitude, azimuth, facade, d, 1.5) for d in (0.0, 0.3, 0.9)]
        assert all(0 <= s <= 1 for s in shares) and shares == sorted(shares)


UNITS = [(a, b) for a in Unit for b in Unit if Quantity(1, a).dimension is Quantity(1, b).dimension]


@given(st.sampled_from(UNITS), st.floats(-1e6, 1e6))
def test_unit_changes_can_be_undone(pair: tuple[Unit, Unit], value: float) -> None:
    there = Quantity(value, pair[0]).to(pair[1]).to(pair[0]).magnitude
    assert math.isclose(there, value, rel_tol=1e-9, abs_tol=1e-9)
