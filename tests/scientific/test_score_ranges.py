"""The range of a score, from the stated uncertainty of its values."""

import pytest

from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.comparison import Criterion, ScenarioScore
from wanger_greensite.domain.entities import (
    ScenarioParameter,
    Site,
)
from wanger_greensite.domain.entities import (
    ScenarioParameterName as P,
)
from wanger_greensite.domain.quantities import (
    Quantity,
    StandardUncertainty,
    Uncertainty,
    UncertaintyInterval,
    UncertaintyNotStated,
    Unit,
)

M = Unit.METRE
# 4 storeys. A building of 10 m scores 1, and one of 20 m scores 0.
LOW_RISE = Criterion("building_height", 1, Quantity(20, M), Quantity(10, M), "Synthetic")


def interval(low: float, high: float) -> UncertaintyInterval:
    return UncertaintyInterval(Quantity(low, M), Quantity(high, M), "Synthetic")


def scores(
    services: Services, site: Site, *heights: tuple[float, Uncertainty]
) -> tuple[tuple[ScenarioScore, ...], str]:
    ids = []
    for number, (height, uncertainty) in enumerate(heights):
        parameters = (
            ScenarioParameter(P.BUILDING_LENGTH, Quantity(20, M), "Synthetic"),
            ScenarioParameter(P.BUILDING_WIDTH, Quantity(10, M), "Synthetic"),
            ScenarioParameter(P.FLOOR_COUNT, Quantity(4, Unit.COUNT), "Synthetic"),
            ScenarioParameter(P.FLOOR_TO_FLOOR_HEIGHT, Quantity(height, M), "S", uncertainty),
        )
        fields = {"name": f"Synthetic {number}", "parameters": parameters}
        ids.append(services.sites.create_scenario(site.id, fields).id)
        services.analysis.run(site.id, scenario_id=ids[-1], method_ids=["scenario-massing"])
    found = services.comparison.compare(site.id, ids, [LOW_RISE])
    return found.scores, " ".join(found.notes)


def test_interval_gives_the_worst_cases(services: Services, site: Site) -> None:
    """Storeys of 2.75 to 3.25 m give 11 to 13 m, which score 0.9 to 0.7."""
    found, notes = scores(services, site, (3, interval(2.75, 3.25)), (4, interval(3.9, 4.1)))
    assert (found[0].low, found[0].total, found[0].high) == pytest.approx((0.7, 0.8, 0.9))
    assert "overlap" not in notes and "no range" not in notes


def test_standard_uncertainty_is_used_without_expansion(services: Services, site: Site) -> None:
    uncertain = StandardUncertainty(Quantity(0.1, M))
    found, _ = scores(services, site, (3, uncertain), (4, uncertain))
    assert (found[0].low, found[0].high) == pytest.approx((0.76, 0.84))


def test_overlapping_ranges_are_announced(services: Services, site: Site) -> None:
    _, notes = scores(services, site, (3, interval(2.7, 3.3)), (3.2, interval(3.1, 3.4)))
    assert "overlap" in notes


def test_no_range_is_invented(services: Services, site: Site) -> None:
    found, notes = scores(services, site, (3, UncertaintyNotStated()), (4, interval(3.9, 4.1)))
    assert found[0].total == pytest.approx(0.8)
    assert found[0].low is None and found[0].high is None
    assert "no range" in notes


def test_a_range_stays_between_zero_and_one(services: Services, site: Site) -> None:
    found, _ = scores(services, site, (2.5, interval(2, 3)), (5, interval(4.5, 5.5)))
    assert (found[0].low, found[0].high) == pytest.approx((0.8, 1.0))
    assert (found[1].low, found[1].high) == pytest.approx((0.0, 0.2))
