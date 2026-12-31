"""The area inside a setback against closed formulas and random points."""

import math
import random
from typing import Any

import pytest
from shapely import Point, Polygon, affinity

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor, _block_positions
from wanger_greensite.analysis.contracts import Block
from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.analysis import AnalysisResult
from wanger_greensite.domain.entities import (
    Classification,
    ScenarioParameter,
    Site,
)
from wanger_greensite.domain.entities import (
    ScenarioParameterName as P,
)
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import BoundaryGeometry
from wanger_greensite.domain.quality import FlagCode
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown

GEO = PyprojGeospatialProcessor()
# Ground metres per grid metre on the central meridian of a UTM zone.
GROUND = 1 / 0.9996


def shape(*points: tuple[float, float]) -> BoundaryGeometry:
    """Place points given in ground metres at the central meridian of UTM zone 32."""
    ring = tuple((500_000 + x / GROUND, 5_700_000 + y / GROUND) for x, y in points)
    return BoundaryGeometry((((*ring, ring[0]),),))


def inside(geometry: BoundaryGeometry, setback: float, block: Block | None = None) -> Any:
    return GEO.inside_setback(geometry, UTM32, setback, block)


@pytest.mark.parametrize("setback", [0.5, 3.0, 10.0, 24.9])
def test_rectangle(setback: float) -> None:
    left = inside(shape((0, 0), (80, 0), (80, 50), (0, 50)), setback)
    assert left.area_m2 == pytest.approx((80 - 2 * setback) * (50 - 2 * setback), rel=1e-4)
    assert left.positions_m2 is None


def test_triangle() -> None:
    """The inset of a triangle is similar to it, by the ratio of the inscribed radii."""
    a, b, c = 60.0, 80.0, 100.0
    radius = a * b / (a + b + c)
    left = inside(shape((0, 0), (80, 0), (0, 60)), 5)
    assert left.area_m2 == pytest.approx(a * b / 2 * (1 - 5 / radius) ** 2, rel=1e-4)


def test_inner_corner_is_rounded() -> None:
    a, s = 60.0, 6.0
    left = inside(shape((0, 0), (a, 0), (a, 30), (30, 30), (30, a), (0, a)), s)
    expected = (a - 2 * s) ** 2 - 30**2 + s**2 * (1 - math.pi / 4)
    assert left.area_m2 == pytest.approx(expected, rel=1e-4)


def test_hole_keeps_its_distance_too() -> None:
    outer = rectangle(500_000, 5_700_000, 60 / GROUND, 60 / GROUND).polygons[0][0]
    hole = rectangle(500_000 + 25 / GROUND, 5_700_000 + 25 / GROUND, 10 / GROUND, 10 / GROUND)
    left = inside(BoundaryGeometry(((outer, hole.polygons[0][0]),)), 5)
    around_hole = 10**2 + 4 * 10 * 5 + math.pi * 5**2
    assert left.area_m2 == pytest.approx(50**2 - around_hole, rel=1e-4)


@pytest.mark.parametrize("setback", [25.0, 25.1, 1000.0])
def test_setback_that_uses_up_the_site(setback: float) -> None:
    left = inside(shape((0, 0), (80, 0), (80, 50), (0, 50)), setback, Block(1, 1, 0))
    assert left.area_m2 == pytest.approx(0, abs=0.01)
    assert left.positions_m2 == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize(("azimuth", "along_x"), [(0, True), (90, False), (180, True)])
def test_block_positions_in_a_rectangle(azimuth: float, along_x: bool) -> None:
    """A south facade of the stated length runs from west to east."""
    left = inside(shape((0, 0), (80, 0), (80, 50), (0, 50)), 5, Block(20, 10, azimuth))
    x, y = (20, 10) if along_x else (10, 20)
    assert left.positions_m2 == pytest.approx((70 - x) * (40 - y), rel=1e-3)


def test_turned_block_in_a_square() -> None:
    """At 45 degrees, a rectangle needs (length + width) / sqrt(2) in both directions."""
    left = inside(shape((0, 0), (50, 0), (50, 50), (0, 50)), 5, Block(20, 10, 45))
    assert left.positions_m2 == pytest.approx((40 - 30 / math.sqrt(2)) ** 2, rel=1e-3)


def test_block_that_just_fits_and_just_does_not() -> None:
    site = shape((0, 0), (80, 0), (80, 50), (0, 50))
    assert inside(site, 5, Block(69.9, 39.9, 0)).positions_m2 > 0
    assert inside(site, 5, Block(70.1, 39.9, 0)).positions_m2 == 0


@pytest.mark.parametrize("seed", range(12))
def test_positions_against_direct_placement(seed: int) -> None:
    """Place the block at random points. Only points in the reported area may work."""
    rng = random.Random(seed)
    turns = sorted(rng.uniform(0, 2 * math.pi) for _ in range(9))
    corners = [(r * math.cos(t), r * math.sin(t)) for t in turns for r in [rng.uniform(12, 60)]]
    free = Polygon(corners)
    if not free.is_valid:
        free = free.buffer(0)
    block = Block(rng.uniform(4, 25), rng.uniform(3, 12), rng.uniform(0, 360))
    west, south, east, north = free.bounds
    # The stated length runs at a right angle to the direction that the facade faces.
    half_x, half_y = block.length / 2, block.width / 2
    upright = Polygon([(-half_x, -half_y), (half_x, -half_y), (half_x, half_y), (-half_x, half_y)])
    turned = affinity.rotate(upright, -block.azimuth, origin=(0, 0))
    tries, fits = 6000, 0
    for _ in range(tries):
        x, y = rng.uniform(west, east), rng.uniform(south, north)
        fits += free.contains(Point(x, y)) and free.contains(affinity.translate(turned, x, y))
    box = (east - west) * (north - south)
    share = _block_positions(free, block) / box
    spread = math.sqrt(max(share * (1 - share), 1 / tries) / tries)
    assert fits / tries == pytest.approx(share, abs=4.5 * spread)


def run(
    services: Services, site: Site, boundary: BoundaryGeometry, **values: float
) -> dict[str, AnalysisResult]:
    services.sites.set_boundary(site.id, boundary, UTM32, Classification.ASSUMED, ())
    degree = {P.MAIN_FACADE_AZIMUTH: Unit.DEGREE}
    parameters = [
        ScenarioParameter(P(k), Quantity(v, degree.get(P(k), Unit.METRE)), "Synthetic")
        for k, v in values.items()
    ]
    scenario = services.sites.create_scenario(
        site.id, {"name": "Synthetic", "parameters": tuple(parameters)}
    )
    done = services.analysis.run(site.id, scenario_id=scenario.id, method_ids=["setback-area"])
    return {r.indicator: r for r in done.executions[0].results}


def test_whole_workflow(services: Services, site: Site) -> None:
    square = shape((0, 0), (50, 0), (50, 50), (0, 50))
    results = run(
        services,
        site,
        square,
        setback=5,
        building_length=45,
        building_width=10,
        main_facade_azimuth=180,
    )
    share = results["setback_area_share"].value
    assert isinstance(share, Quantity) and share.magnitude == pytest.approx(0.64, rel=1e-4)
    assert results["block_position_area"].value == Quantity(0, Unit.SQUARE_METRE)
    assert FlagCode.BLOCK_DOES_NOT_FIT in {f.code for f in results["block_position_area"].flags}


def test_without_a_block_only_the_area_is_known(services: Services, site: Site) -> None:
    results = run(services, site, shape((0, 0), (50, 0), (50, 50), (0, 50)), setback=5)
    assert isinstance(results["setback_area"].value, Quantity)
    assert isinstance(results["block_position_area"].value, Unknown)


def test_a_setback_must_be_a_length_above_zero() -> None:
    with pytest.raises(InvalidValueError):
        ScenarioParameter(P.SETBACK, Quantity(0, Unit.METRE), "Synthetic")
