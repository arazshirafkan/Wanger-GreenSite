"""Regression tests for defects confirmed in the V1 audit. All data is SYNTHETIC."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import UTM32, rectangle
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import AnalysisParameters, InputKind
from wanger_greensite.domain.comparison import Comparability, InputState
from wanger_greensite.domain.entities import (
    ClimateVariable,
    Evidence,
    ObservedProperty,
    Project,
    SampleStatistic,
    ScenarioParameter,
    ScenarioParameterName,
    Site,
)
from wanger_greensite.domain.errors import DomainError, InvalidValueError, UnitError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    Quantity,
    StandardUncertainty,
    Unit,
)
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.reporting.markdown import render_markdown

NOON = datetime(2026, 6, 21, 11, tzinfo=UTC)
METRES = Unit.METRE


def boundary(services: Services, site: Site, classification: Classification, *ids: str) -> None:
    services.sites.set_boundary(
        site.id, rectangle(500_000, 5_600_000, 80, 50), UTM32, classification, ids
    )


def scenario(services: Services, site: Site, name: str, length: float) -> str:
    n = ScenarioParameterName
    values = {
        n.BUILDING_LENGTH: Quantity(length, METRES),
        n.BUILDING_WIDTH: Quantity(10, METRES),
        n.FLOOR_COUNT: Quantity(2, Unit.COUNT),
        n.FLOOR_TO_FLOOR_HEIGHT: Quantity(3, METRES),
    }
    parameters = tuple(ScenarioParameter(k, v, "synthetic") for k, v in values.items())
    created = services.sites.create_scenario(site.id, {"name": name, "parameters": parameters})
    return created.id


@pytest.mark.parametrize(
    "changes",
    [{"start": datetime(9999, 12, 30, tzinfo=UTC)}, {"interval_minutes": 10**15}],
)
def test_series_beyond_the_calendar_is_rejected(
    services: Services, site: Site, evidence: Evidence, changes: dict[str, Any]
) -> None:
    # It was stored, and then every report of the site failed.
    fields: dict[str, Any] = {
        "name": "Synthetic",
        "variable": ClimateVariable.AIR_TEMPERATURE,
        "statistic": SampleStatistic.MEAN,
        "unit": Unit.CELSIUS,
        "start": datetime(2025, 1, 1, tzinfo=UTC),
        "interval_minutes": 1440,
        "values": (1.0, 2.0),
        "classification": Classification.ESTIMATED,
        "synthetic": True,
        "evidence_ids": (evidence.id,),
        "measurement_location": "Synthetic station",
    }
    with pytest.raises(InvalidValueError):
        services.sites.register_climate_series(site.id, fields | changes)
    services.reports.site_report(site.id)


@pytest.mark.parametrize(
    ("value", "uncertainty", "error"),
    [
        (Quantity(10, METRES), StandardUncertainty(Quantity(1, Unit.KELVIN)), UnitError),
        (Quantity(10, METRES), ExpandedUncertainty(Quantity(1, Unit.PERCENT), 2), UnitError),
        (Quantity(1e308, Unit.KILOMETRE), None, DomainError),
    ],
)
def test_unusable_observation_is_rejected(
    services: Services,
    site: Site,
    value: Quantity,
    uncertainty: Any,
    error: type[Exception],
) -> None:
    # It was stored, and then decision support and reports of the site failed.
    fields = {
        "observed_property": ObservedProperty.ELEVATION,
        "value": value,
        "classification": Classification.ESTIMATED,
        "evidence_ids": (),
    }
    if uncertainty is not None:
        fields["uncertainty"] = uncertainty
    with pytest.raises(error):
        services.sites.register_observation(site.id, fields)


def test_simultaneous_updates_of_different_fields_are_both_kept(tmp_path: Path) -> None:
    services = build_services(Settings(database_url=f"sqlite:///{tmp_path}/test.db"))
    project = services.projects.create({"name": "Synthetic"})
    with ThreadPoolExecutor(2) as pool:
        for i in range(40):
            changes = [{"region": f"v{i}"}, {"intended_use": f"v{i}"}]
            version = services.projects.get(project.id).version
            both = [(project.id, change, version) for change in changes]
            list(pool.map(lambda c: services.projects.update(*c), both))
            stored = services.projects.get(project.id)
            assert (stored.region, stored.intended_use) == (f"v{i}", f"v{i}")
    services.engine.dispose()


def test_synthetic_inputs_are_labelled_in_comparison_and_support(
    services: Services, site: Site, evidence: Evidence
) -> None:
    boundary(services, site, Classification.MEASURED, evidence.id)
    ids = [scenario(services, site, name, length) for name, length in (("A", 10), ("B", 20))]
    for scenario_id in ids:
        services.analysis.run(site.id, scenario_id=scenario_id)
    comparison = services.comparison.compare(site.id, ids)
    assert comparison.contains_synthetic_data
    rows = {row.indicator: row for row in comparison.rows}
    assert all(c.synthetic for c in rows["site_coverage"].cells)
    assert not any(c.synthetic for c in rows["footprint_area"].cells)
    assert {c.classification for c in rows["footprint_area"].cells} == {Classification.ESTIMATED}
    assert services.decisions.advise(site.id).contains_synthetic_data
    assessment = services.decisions.assess(site.id)
    assert assessment.items[0].state is InputState.WEAK
    assert assessment.required_present == 1  # only the time zone
    text = render_markdown(services.reports.site_report(site.id))
    assert "**synthetic**" in text.split("## 10. Scenario")[1].split("## 11.")[0]


def test_banner_covers_results_from_a_replaced_synthetic_boundary(
    services: Services, site: Site, evidence: Evidence
) -> None:
    boundary(services, site, Classification.ESTIMATED, evidence.id)
    services.analysis.run(site.id, method_ids=["site-geometry"])
    boundary(services, site, Classification.ESTIMATED)
    assert services.reports.site_report(site.id).contains_synthetic_data


def test_a_newer_run_of_other_methods_hides_nothing(services: Services, site: Site) -> None:
    boundary(services, site, Classification.ESTIMATED)
    ids = [scenario(services, site, name, length) for name, length in (("A", 10), ("B", 20))]
    for scenario_id in ids:
        services.analysis.run(site.id, scenario_id=scenario_id)
    services.analysis.run(site.id, scenario_id=ids[1], method_ids=["scenario-massing"])
    rows = {row.indicator: row for row in services.comparison.compare(site.id, ids).rows}
    assert rows["site_coverage"].comparability is Comparability.COMPARABLE
    assert rows["footprint_area"].comparability is Comparability.COMPARABLE


@pytest.mark.parametrize(
    "change", [{"location": GeographicPoint(-33, 151)}, {"time_zone": "Europe/Berlin"}]
)
def test_changed_location_or_time_zone_makes_results_stale(
    services: Services, site: Site, change: dict[str, Any]
) -> None:
    services.sites.update(site.id, {"location": GeographicPoint(51, 9)}, 1)
    services.analysis.run(
        site.id, method_ids=["solar-day"], parameters=AnalysisParameters(day=date(2026, 6, 21))
    )

    def is_stale() -> bool:
        findings = services.decisions.advise(site.id).findings
        return any("has changed." in f.statement for f in findings)

    assert not is_stale()
    services.sites.update(site.id, change, 2)
    assert is_stale()


def test_solar_day_names_only_the_inputs_it_used(
    services: Services, project: Project, site: Site
) -> None:
    services.sites.update(site.id, {"location": GeographicPoint(51, 9)}, 1)
    boundary(services, site, Classification.ESTIMATED)
    run = services.analysis.run(
        site.id, method_ids=["solar-day"], parameters=AnalysisParameters(day=date(2026, 6, 21))
    )
    kinds = {i.kind for r in run.results for i in r.inputs}
    assert kinds == {InputKind.BOUNDARY, InputKind.PARAMETER}


def test_day_length_is_elapsed_time_across_a_clock_change(services: Services, site: Site) -> None:
    # The site is in Japan, and the clocks of the stated zone change during its day.
    services.sites.update(
        site.id, {"location": GeographicPoint(35.7, 139.7), "time_zone": "America/New_York"}, 1
    )
    day = AnalysisParameters(day=date(2026, 3, 7))
    run = services.analysis.run(site.id, method_ids=["solar-day"], parameters=day)
    values = {r.indicator: r.value for r in run.results}
    sunrise, sunset, length = values["sunrise"], values["sunset"], values["day_length"]
    assert isinstance(sunrise, datetime) and isinstance(sunset, datetime)
    assert isinstance(length, Quantity)
    assert sunrise.utcoffset() != sunset.utcoffset()
    assert length.magnitude == pytest.approx((sunset.timestamp() - sunrise.timestamp()) / 3600)
    assert length.magnitude == pytest.approx(11.70, abs=0.05)


def test_observed_boundary_needs_evidence(services: Services, site: Site) -> None:
    with pytest.raises(InvalidValueError):
        boundary(services, site, Classification.OBSERVED)
