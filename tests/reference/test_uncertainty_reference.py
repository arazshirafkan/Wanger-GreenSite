"""Uncertainty propagation against hand calculation and Monte Carlo sampling."""

import math
import random
from statistics import fmean, stdev
from typing import Any

import pytest

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.analysis.uncertainty import propagate
from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.entities import (
    ClimateVariable,
    Evidence,
    SampleStatistic,
    ScenarioParameter,
    Site,
)
from wanger_greensite.domain.entities import ScenarioParameterName as P
from wanger_greensite.domain.errors import DomainError
from wanger_greensite.domain.geometry import BoundaryGeometry
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    Quantity,
    StandardUncertainty,
    Uncertainty,
    UncertaintyInterval,
    UncertaintyNotPropagated,
    UncertaintyNotStated,
    Unit,
)

M, M2 = Unit.METRE, Unit.SQUARE_METRE


def standard(value: float) -> StandardUncertainty:
    return StandardUncertainty(Quantity(value, M))


def interval(low: float, high: float) -> UncertaintyInterval:
    return UncertaintyInterval(Quantity(low, M), Quantity(high, M), "tolerance")


def product(x: float, y: float) -> float:
    return x * y


def test_product_of_independent_inputs() -> None:
    result = propagate(
        product, [("a", Quantity(20, M), standard(0.3)), ("b", Quantity(10, M), standard(0.4))], M2
    )
    assert isinstance(result, StandardUncertainty)
    # u^2 = (10 * 0.3)^2 + (20 * 0.4)^2 = 9 + 64
    assert result.value.magnitude == pytest.approx(math.sqrt(73), rel=1e-9)


def test_expanded_uncertainty_is_reduced_to_a_standard_one() -> None:
    expanded = ExpandedUncertainty(Quantity(60, Unit.CENTIMETRE), 2)
    exact = ("b", Quantity(10, M), standard(0))
    result = propagate(product, [("a", Quantity(20, M), expanded), exact], M2)
    assert isinstance(result, StandardUncertainty)
    assert result.value.magnitude == pytest.approx(3)


def test_intervals_give_the_worst_case() -> None:
    inputs = [("a", Quantity(20, M), interval(19, 21)), ("b", Quantity(10, M), interval(9, 12))]
    result = propagate(product, inputs, M2)
    assert isinstance(result, UncertaintyInterval)
    assert (result.lower.magnitude, result.upper.magnitude) == (171, 252)


@pytest.mark.parametrize(
    ("first", "second", "reason"),
    [
        (standard(0.1), UncertaintyNotStated(), "No uncertainty is stated for: b"),
        (standard(0.1), interval(9, 11), "mix"),
        (standard(5), standard(0.1), "too large"),
        (interval(0, 25), interval(9, 11), "zero"),
    ],
)
def test_unsupported_combinations_say_why(
    first: Uncertainty, second: Uncertainty, reason: str
) -> None:
    inputs = [("a", Quantity(20, M), first), ("b", Quantity(10, M), second)]
    result = propagate(product, inputs, M2)
    assert isinstance(result, UncertaintyNotPropagated) and reason in result.reason


def massing(services: Services, site: Site, uncertainty: dict[P, Uncertainty]) -> dict[str, Any]:
    values = {P.BUILDING_LENGTH: 40.0, P.BUILDING_WIDTH: 12.0, P.FLOOR_TO_FLOOR_HEIGHT: 3.2}
    parameters = [
        ScenarioParameter(n, Quantity(v, M), "synthetic", uncertainty[n]) for n, v in values.items()
    ]
    parameters.append(ScenarioParameter(P.FLOOR_COUNT, Quantity(4, Unit.COUNT), "synthetic"))
    scenario = services.sites.create_scenario(
        site.id, {"name": "Synthetic", "parameters": tuple(parameters)}
    )
    run = services.analysis.run(site.id, scenario_id=scenario.id, method_ids=["scenario-massing"])
    return {r.indicator: r for r in run.results}


def block(x: float, y: float, h: float) -> dict[str, float]:
    height = 4 * h
    surface = 2 * (x + y) * height + x * y
    return {
        "footprint_area": x * y,
        "gross_floor_area": 4 * x * y,
        "building_height": height,
        "enclosed_volume": x * y * height,
        "exposed_surface_area": surface,
        "surface_to_volume": surface / (x * y * height),
    }


def test_massing_against_monte_carlo(services: Services, site: Site) -> None:
    sigmas = {P.BUILDING_LENGTH: 0.8, P.BUILDING_WIDTH: 0.3, P.FLOOR_TO_FLOOR_HEIGHT: 0.05}
    results = massing(services, site, {n: standard(s) for n, s in sigmas.items()})
    rng = random.Random(1)
    samples = [
        block(rng.gauss(40, 0.8), rng.gauss(12, 0.3), rng.gauss(3.2, 0.05)) for _ in range(40_000)
    ]
    for name, result in results.items():
        assert result.uncertainty.kind == "standard", name
        sampled = [s[name] for s in samples]
        assert result.value.magnitude == pytest.approx(fmean(sampled), rel=0.002), name
        # 40,000 samples give the standard deviation to about 0.35 % (1 sigma).
        assert result.uncertainty.value.magnitude == pytest.approx(stdev(sampled), rel=0.02), name


def test_massing_intervals_enclose_every_sample(services: Services, site: Site) -> None:
    limits = {
        P.BUILDING_LENGTH: (38, 41),
        P.BUILDING_WIDTH: (11, 14),
        P.FLOOR_TO_FLOOR_HEIGHT: (3, 3.5),
    }
    results = massing(services, site, {n: interval(*x) for n, x in limits.items()})
    rng = random.Random(2)
    samples = [block(*(rng.uniform(*x) for x in limits.values())) for _ in range(20_000)]
    for name, result in results.items():
        low, high = result.uncertainty.lower.magnitude, result.uncertainty.upper.magnitude
        sampled = [s[name] for s in samples]
        assert low <= min(sampled) and max(sampled) <= high, name
        assert (max(sampled) - min(sampled)) / (high - low) > 0.9, name  # not needlessly wide


@pytest.mark.parametrize(
    ("name", "value", "uncertainty"),
    [
        (P.FLOOR_COUNT, Quantity(3, Unit.COUNT), StandardUncertainty(Quantity(1, Unit.COUNT))),
        (P.WINDOW_HEIGHT, Quantity(1, M), interval(2, 3)),
        (P.WINDOW_HEIGHT, Quantity(1, M), standard(2)),
        (P.WINDOW_HEIGHT, Quantity(1, M), StandardUncertainty(Quantity(1, Unit.KELVIN))),
    ],
)
def test_impossible_parameter_uncertainty_is_refused(
    name: P, value: Quantity, uncertainty: Uncertainty
) -> None:
    with pytest.raises(DomainError):
        ScenarioParameter(name, value, "synthetic", uncertainty)


@pytest.mark.parametrize("correlation", [0.0, 1.0])
def test_climate_mean_limit_holds_for_any_correlation(
    services: Services, site: Site, evidence: Evidence, correlation: float
) -> None:
    values = (50.0, 59.0, 68.0)  # degF
    services.sites.register_climate_series(
        site.id,
        {
            "name": "Synthetic",
            "variable": ClimateVariable.AIR_TEMPERATURE,
            "statistic": SampleStatistic.MEAN,
            "unit": Unit.FAHRENHEIT,
            "start": evidence.created_at,
            "interval_minutes": 1440,
            "values": values,
            "classification": Classification.ESTIMATED,
            "synthetic": True,
            "evidence_ids": (evidence.id,),
            "measurement_location": "Synthetic",
            "uncertainty": StandardUncertainty(Quantity(0.5, Unit.KELVIN)),
        },
    )
    run = services.analysis.run(site.id, method_ids=["climate-summary"])
    results = {r.indicator: r for r in run.results}
    stated = results["series_mean"].uncertainty
    assert isinstance(stated, StandardUncertainty)
    assert stated.value.unit is Unit.KELVIN
    assert stated.value.magnitude == pytest.approx(0.5)
    rng = random.Random(3)
    means = []
    for _ in range(5000):
        shared = rng.gauss(0, 0.5)
        errors = [shared if correlation else rng.gauss(0, 0.5) for _ in values]
        means.append(fmean(errors))
    assert stdev(means) <= stated.value.magnitude * 1.03
    assert isinstance(results["series_maximum"].uncertainty, UncertaintyNotPropagated)


@pytest.mark.parametrize(
    "uncertainty",
    [
        UncertaintyInterval(Quantity(0, Unit.CELSIUS), Quantity(9, Unit.CELSIUS), "tolerance"),
        StandardUncertainty(Quantity(1, M)),
    ],
)
def test_unusable_series_uncertainty_is_refused(
    services: Services, site: Site, evidence: Evidence, uncertainty: Uncertainty
) -> None:
    fields = {
        "name": "Synthetic",
        "variable": ClimateVariable.AIR_TEMPERATURE,
        "statistic": SampleStatistic.MEAN,
        "unit": Unit.CELSIUS,
        "start": evidence.created_at,
        "interval_minutes": 60,
        "values": (1.0,),
        "classification": Classification.ESTIMATED,
        "synthetic": True,
        "evidence_ids": (evidence.id,),
        "measurement_location": "Synthetic",
        "uncertainty": uncertainty,
    }
    with pytest.raises(DomainError):
        services.sites.register_climate_series(site.id, fields)


OUTLINE = ((0, 0), (90, 5), (110, 60), (50, 40), (10, 75))
COURTYARD = ((30, 10), (35, 25), (60, 20))


def site_shape(shift: Any = lambda: 0.0) -> BoundaryGeometry:
    """A concave site with a hole, on a UTM grid. ``shift`` moves each coordinate."""
    rings = []
    for points in (OUTLINE, COURTYARD):
        ring = [(500_000 + x + shift(), 5_600_000 + y + shift()) for x, y in points]
        rings.append((*ring, ring[0]))
    return BoundaryGeometry((tuple(rings),))


def add_boundary(services: Services, site: Site, uncertainty: Uncertainty) -> None:
    services.sites.set_boundary(
        site.id, site_shape(), UTM32, Classification.UNKNOWN, (), uncertainty
    )


def test_area_and_perimeter_of_a_square_by_hand(services: Services, site: Site) -> None:
    square = rectangle(500_000, 5_600_000, 100, 100)
    services.sites.set_boundary(site.id, square, UTM32, Classification.UNKNOWN, (), standard(0.1))
    run = services.analysis.run(site.id, method_ids=["site-geometry"])
    results: dict[str, Any] = {r.indicator: r.uncertainty for r in run.results}
    # Each corner: diagonal 100 * sqrt(2), so u(A) = u * sqrt(4 * 20000 / 4) = 14.142 m2.
    # Each corner moves the perimeter by sqrt(2) per metre, so u(P) = u * sqrt(4 * 2).
    # The UTM scale at the central meridian is 0.9996, which changes the area by 0.08 %.
    assert results["site_area"].value.magnitude == pytest.approx(14.142, rel=1e-3)
    assert results["site_perimeter"].value.magnitude == pytest.approx(0.28284, rel=1e-3)
    assert isinstance(results["compactness"], UncertaintyNotPropagated)


def test_site_area_and_use_against_monte_carlo(services: Services, site: Site) -> None:
    u, plan = 0.15, {P.BUILDING_LENGTH: (30.0, 0.4), P.BUILDING_WIDTH: (12.0, 0.2)}
    add_boundary(services, site, standard(u))
    parameters = [
        ScenarioParameter(n, Quantity(v, M), "synthetic", standard(s)) for n, (v, s) in plan.items()
    ]
    parameters.append(ScenarioParameter(P.FLOOR_COUNT, Quantity(3, Unit.COUNT), "synthetic"))
    scenario = services.sites.create_scenario(
        site.id, {"name": "Synthetic", "parameters": tuple(parameters)}
    )
    runs = (
        services.analysis.run(site.id, method_ids=["site-geometry"]),
        services.analysis.run(site.id, scenario_id=scenario.id, method_ids=["scenario-site-use"]),
    )
    results: dict[str, Any] = {r.indicator: r.uncertainty for run in runs for r in run.results}
    rng = random.Random(4)
    geospatial = PyprojGeospatialProcessor()
    samples: dict[str, list[float]] = {
        n: [] for n in ("site_area", "site_perimeter", "site_coverage", "floor_area_ratio")
    }
    for _ in range(3000):
        moved = geospatial.verify(site_shape(lambda: rng.gauss(0, u)), UTM32).measures
        assert moved is not None
        area = moved.area.magnitude
        footprint = math.prod(rng.gauss(v, s) for v, s in plan.values())
        samples["site_area"].append(area)
        samples["site_perimeter"].append(moved.perimeter.magnitude)
        samples["site_coverage"].append(footprint / area)
        samples["floor_area_ratio"].append(3 * footprint / area)
    for name, values in samples.items():
        # 3,000 samples give the standard deviation to about 1.3 % (1 sigma).
        assert results[name].value.magnitude == pytest.approx(stdev(values), rel=0.06), name


@pytest.mark.parametrize(
    ("uncertainty", "area", "perimeter"),
    [
        (UncertaintyNotStated(), "states no position", "states no position"),
        (standard(5), None, "shortest side"),
        (standard(40), "too large for this shape", "shortest side"),
        (ExpandedUncertainty(Quantity(20, Unit.CENTIMETRE), 2), None, None),
    ],
)
def test_position_uncertainty_is_only_used_where_it_can_be(
    services: Services,
    site: Site,
    uncertainty: Uncertainty,
    area: str | None,
    perimeter: str | None,
) -> None:
    add_boundary(services, site, uncertainty)
    run = services.analysis.run(site.id, method_ids=["site-geometry"])
    results = {r.indicator: r.uncertainty for r in run.results}
    for name, reason in (("site_area", area), ("site_perimeter", perimeter)):
        actual = results[name]
        if reason is None:
            assert isinstance(actual, StandardUncertainty)
        else:
            assert isinstance(actual, UncertaintyNotPropagated) and reason in actual.reason


@pytest.mark.parametrize(
    "uncertainty", [interval(0, 1), StandardUncertainty(Quantity(1, Unit.DEGREE))]
)
def test_unusable_position_uncertainty_is_refused(
    services: Services, site: Site, uncertainty: Uncertainty
) -> None:
    with pytest.raises(DomainError):
        add_boundary(services, site, uncertainty)
    assert services.sites.list_boundaries(site.id, limit=1, offset=0).total == 0
